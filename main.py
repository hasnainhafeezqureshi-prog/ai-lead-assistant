from dotenv import load_dotenv
from google import genai
from google.genai import types, errors
import gspread
import time
import re
import httpx
import os
from email.message import EmailMessage
import smtplib
DEBUG = False
load_dotenv()

gc = gspread.service_account(filename="credentials.json")
sheet = gc.open("lead-assistant-sheet").sheet1

add_lead_declaration = {
    "name": "add_lead",
    "description": "Saves a new customer lead (name, phone, note) as a new row in the Google Sheets.",
    "parameters":{
        "type": "object",
        "properties":{
            "name": {"type":"string", "description": "Full name of the lead"},
            "phone": {"type":"string", "description": "Phone number of the lead"},
            "note": {"type":"string", "description": "What the lead wants, budget, or any other relevant information."}
        },
        "required": ["name", "phone"]
    }
}

#-------------------- FUNCTION DECLARATIONS --------------------#
get_leads_declaration = {
    "name": "get_leads",
    "description": "Reads all saved leads from the Google Sheet. Use when the user asks to see, list, count, or search leads. Also, give a personalized lead if user asks for one. For example, XYZ's phone number or ABC's note.",
}

del_duplicate_declaration = {
    "name": "del_duplicate",
    "description": "Deletes duplicate leads (same phone number), keeping the first one added. First call with confirm=false to preview. Call with confirm=true only after the user clearly says yes.",
    "parameters": {
        "type": "object",
        "properties": {
            "confirm": {"type": "boolean", "description": "Set to true only after the user confirms deletion."}
        }
    }
}

del_lead_declaration = {
    "name": "del_lead",
    "description": "Deletes a specific lead from Google Sheets by searching for the last 4 digits of the phone number given by the user. First call with confirm=false to preview. Call with confirm=true only after the user clearly says yes.",
    "parameters":{
        "type": "object",
        "properties":{
            "last_4": {"type": "string", "description": "Last 4 digits of the phone number, exactly as the user typed them. Never add, remove, or change digits. If the user gives fewer or more than 4 digits, do not call this tool; ask for exactly 4 digits."},
            "confirm": {"type": "boolean", "description": "Set to true only after the user confirms deletion."}
        },
        "required": ["last_4"]
    }
}

del_all_declaration = {
    "name": "del_all_lead",
    "description": "Deletes ALL leads from the sheet (headers are kept). Only use when the user explicitly asks to delete everything."
}

send_email_declaration = {
    "name": "send_email",
    "description": "Sends an email to the lead. Write subject and body yourself from the user's request. Never invent a lead's email; if the user doesn't give one, ask for it instead of guessing. Never send an email without the user's explicit request. Use line breaks: greeting, short paragraphs separated by blank lines, then a sign-off.",
    "parameters":{
        "type": "object",
        "properties":{
            "to": {"type": "string", "description": "Email address of the lead."},
            "subject": {"type": "string", "description": "Subject line of the email."},
            "body": {"type": "string", "description": "Body of the email, which means main content of the email."}
        },
        "required": ["to", "subject", "body"]
    }
}

#-------------------- FUNCTION DEFINITIONS --------------------#

def clean_phone(phone):
    digits = re.sub(r"\D", "", str(phone))      # keep digits only
    if digits.startswith("92") and len(digits) == 12:
        digits = "0" + digits[2:]               # +92 300 1234567 -> 03001234567
    return digits

def add_lead(name, phone, note=""):
    try:
        phone = clean_phone(phone)
        sheet.append_row([name, phone, note], value_input_option='RAW')
        return {"status": "success", "message": f"saved lead: {name}"}
    
    except Exception as e:
        return {"Status": "error", "Message": str(e)}
    

def get_leads():
    try:
        rows = sheet.get_all_records(numericise_ignore=["all"])
        return {"Status": "Success", "Count": len(rows), "Leads": rows}

    except Exception as e:
        return {"Status": "Error", "Message": str(e)}


def del_duplicate(confirm=False):
    try:
        rows = sheet.get_all_values()
        seen_phones, duplicates = set(), []
        for i, row in enumerate(rows[1:], start=2):  # Skip header row
            phone = clean_phone(row[1])  # Assuming phone is in the second column
            if not phone:
                continue  # Skip empty phone numbers
            if phone in seen_phones:
                duplicates.append({"row": i, "name": row[0], "phone": row[1]})
            else:
                seen_phones.add(phone)

        if not duplicates:
            return {"Status": "Success", "Message": "No duplicates found."}
        if not confirm:
            return {"Status": "Preview", "Duplicates": duplicates,
                    "Message": "Nothing deleted yet. Show the user these leads and ask to confirm."}
        
        for d in reversed(duplicates):      # Delete from the end to avoid shifting rows
            sheet.delete_rows(d["row"])
        return {"Status": "Success", "Message": f"Deleted {len(duplicates)} duplicate lead(s)."}
    
    except Exception as e:
        return {"Status": "Error", "Message": str(e)} 


def del_lead(last_4, confirm=False):
    try:
        last_4 = re.sub(r'\D', '', str(last_4))
        if len(last_4) != 4:
            return {"Status": "Error", "Message": "Need exactly 4 digits."}

        rows = sheet.get_all_values()
        matches = []
        for i, row in enumerate(rows[1:], start=2):
            row = row + [""] * 3                                # pad short rows with empty cells so row[0], row[1], row[2] never crash
            if re.sub(r"\D", "", row[1]).endswith(last_4):
                matches.append({"row": i, "name": row[0], "phone": row[1]})

        if not matches:
            return {"Status": "Success", "Message": "No lead found with these digits."}
        if len(matches)>1:
            return {"Status": "Multiple Matches", "Matches": matches, "Message": "Nothing deleted. Ask the user which one"}
        if not(confirm):
            return {"Status": "Preview", "Lead": matches[0], "Message": "Nothing deleted yet. Ask the user to confirm deletion."}

        sheet.delete_rows(matches[0]["row"])
        return {"Status": "Success", "Message": f"Deleted lead: {matches[0]['name']} with phone {matches[0]['phone']}"}
    
    except Exception as e:
        if DEBUG: print(f"[delete_lead ERROR] {type(e).__name__}: {e}")
        return {"Status": "Error", "Message": str(e)}  


def del_all_lead():
    try:
        rows = sheet.get_all_values()
        if len(rows) < 2:
            return {"Status": "Success", "Message": "Sheet already empty"}
        answer = input(f"Type DELETE ALL to remove all {len(rows)-1} leads: ")
        if answer.strip() != "DELETE ALL":
            return {"Status": "Cancelled", "Message": "User Cancelled. Nothing deleted."}
        sheet.delete_rows(2, len(rows))
        return {"Status": "Success", "Message": f"Deleted {len(rows)-1} leads."}
    
    except Exception as e:
        return {"Status": "Error", "Message": str(e)}

def send_email(to, subject, body):
    try:
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", to):
            return {"Status": "Error", "Message": "Invalid email address. Nothing sent."}
        
        msg = EmailMessage()
        msg["From"] = os.getenv("EMAIL_ADDRESS")
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        print(f"Sending email to {to} with subject '{subject}' and body '{body}'")
        
        answer = input("\n--- Review the email above ---\nType SEND to send, anything else to cancel: ")
        if answer.strip() != "SEND":
            return {"Status": "Cancelled", "Message": "User Cancelled. Email not sent."}
        
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(os.getenv("EMAIL_ADDRESS"), os.getenv("EMAIL_APP_PASSWORD"))
            server.send_message(msg)
        return {"Status": "Success", "Message": "Email Sent"}
    
    except Exception as e:
        return {"Status": "Error", "Message": str(e)}

def ask_gemini(content, config, retries=4):
    for i in range(retries):
        try:
            return client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=content,
                config=config
            )
        except (errors.ServerError, httpx.TransportError) as e:
            print(f"Connection problem ({type(e).__name__}). Retrying in {2 ** i}s...")
            time.sleep(2 ** i)
    raise Exception("Gemini is unavailable. Try again later.")


client = genai.Client()
available_functions = {"add_lead": add_lead, "get_leads": get_leads, "del_duplicate": del_duplicate, "del_lead": del_lead, "del_all_lead": del_all_lead, "send_email": send_email}
tools = types.Tool(function_declarations=[add_lead_declaration, get_leads_declaration, del_duplicate_declaration, del_lead_declaration, del_all_declaration, send_email_declaration])

config = types.GenerateContentConfig(
    tools=[tools],
    system_instruction="You are a lead assistant for a property dealer in Karachi. Reply in plain text only. Never use asterisks, bold, or Markdown. Keep replies short. Never invent phone numbers or details; ask if something is missing. Save names with proper capitalization (Ali, not ali). Before deleting anything, tell the user what will be deleted and wait for them to say yes. For delete_lead, first call with confirm=false, show the lead to the user, and only call with confirm=true after they say yes. If several leads match, ask which one and never delete. Save names exactly as typed, including numbers; only fix capitalization. Use a tool only when the user clearly asks for an action; if they are only commenting or correcting you, reply in text. If a tool returns a status other than Success, tell the user exactly what failed and stop; never try another tool to work around it. There is no update or edit tool, so say so if asked to edit a lead. Never alter numbers the user gives you. If a number is incomplete or not exactly what a tool needs, ask the user instead of guessing. Send emails with spacing between paragraphs or where necessary and decent formatting. Sign every email as Qureshi Estate Agency. In emails, use only facts from the lead's saved data. Never promise listings, prices, availability, or dates, and never invent details."
)

def run_agent(contents):
    while True:
        response = ask_gemini(contents, config)
        model_content = response.candidates[0].content
        contents.append(model_content)

        calls = [p.function_call for p in model_content.parts if p.function_call]
        if not calls:
            return response.text

        result_parts = []
        for call in calls:
            func = available_functions.get(call.name)
            if DEBUG: print(f"[TOOL CALL] {call.name} {dict(call.args or {})}")
            if func:
                result = func(**dict(call.args or {}))
            else:
                result = {"Status": "Error", "Message": f"Unknown function: {call.name}"}
            result_parts.append(
                types.Part.from_function_response(name=call.name, response={"result": result})
            )
        contents.append(types.Content(role="user", parts=result_parts))
        if len(calls) == 1 and calls[0].name in ("del_all_lead", "send_email"):
            reply = result["Message"]
            contents.append(types.Content(role="model", parts=[types.Part(text=reply)]))
            return reply


contents = []
print("Lead Assistant ready. Type 'exit' to quit.")
while True:
    user_text = input("You: ")
    if user_text.lower() in ("exit", "quit"):
        break
    contents.append(types.Content(role="user", parts=[types.Part(text=user_text)]))
    print("Assistant:", run_agent(contents))






 