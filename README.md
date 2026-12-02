# Lead Assistant: AI Agent for Managing Leads in Google Sheets

A command-line AI assistant for small businesses, built with a Karachi property dealer in mind. You type what you want in plain language, even messy text, and the assistant saves, searches, cleans and emails your leads. The leads live in a Google Sheet that the business owner can open and read like any other sheet.

Example: type `ali 0300-1234567 2 bed 1.5cr` and it becomes a clean row in the sheet. Type `Write a follow-up email for Kamran's lead` and it drafts an email from the lead's saved note, shows you the full email, and sends it only after you type `SEND`.

**Status:** working and tested in the terminal. A web interface is planned as the next version.

## Why not just use a Google Form?

A form is the better tool when staff type clean, separate fields. This assistant is for the cases a form cannot handle:

- Leads arrive as messy text from WhatsApp or calls, and nobody wants to retype them into fields.
- You want to ask questions in plain language, such as "what is Ali's number?" or "how many leads do I have?"
- You want one request to trigger several steps, such as reading a lead's note and writing a follow-up email from it.

Capturing clean data is a job for a form. Understanding messy data and acting on it is what this assistant adds.

## What it can do

1. **Save a lead** from messy text. The phone number is cleaned to digits only (for example `03001234567`). A number written as `+92 300 1234567` becomes `03001234567`. Names keep the capitalisation fix only, and notes are saved as typed, including hyphens.
2. **Show, count and look up leads** by asking in plain language, such as "show all leads" or "what is Bilal's number?"
3. **Remove duplicates.** Two leads with the same phone number count as duplicates, even if one was typed with hyphens. The first lead is kept. It shows you the list and deletes only after you confirm.
4. **Delete one lead** by the last 4 digits of the phone number. It shows the lead first. If two leads share the same last 4 digits, it deletes nothing and asks which one you mean.
5. **Delete all leads.** You must type `DELETE ALL` exactly. The header row is kept. If the sheet is already empty, it says so and does not ask.
6. **Write and send follow-up emails.** The AI drafts the email from the lead's saved note. The full email is shown first, and it is sent only if you type `SEND`. An invalid email address is rejected before anything is shown.

## How it works

There are two parts.

- **The AI (Google Gemini)** understands what you typed and decides which tool to use. It only requests an action. It never runs anything itself.
- **The Python code** runs the real tool (Google Sheets or email) and reports the result.

This pattern is called function calling. Every tool has two parts: a declaration, which is the description the AI reads, and a definition, which is the real Python function. An agent loop keeps running until the AI stops requesting tools and gives a plain reply, so one message can trigger several tool calls in a row. The whole conversation is kept in memory during a session, so follow-up questions work.

## The tools

| Tool | What it does | Protection |
| --- | --- | --- |
| `add_lead` | Saves name, phone and note as a new row | Phone cleaned to digits in code |
| `get_leads` | Reads every lead so the AI can answer questions | Read only |
| `del_duplicate` | Removes leads with the same phone, keeping the first | Preview, then confirm flag |
| `del_lead` | Deletes one lead by last 4 digits of the phone | Preview, confirm flag, refuses if several match |
| `del_all_lead` | Deletes every lead, keeps the headers | You type `DELETE ALL` in the terminal |
| `send_email` | Sends a drafted email through Gmail | Address check, full review, you type `SEND` |

## Safety design

An AI can misreport what happened or quietly change what you typed. During testing, both happened:

- It said "All leads have been deleted" when the delete had been cancelled and nothing was deleted.
- It changed `45` into `0045` before calling the delete tool.
- It once took a comment as a request and called tools nobody asked for.

So the risky actions are protected in code, not only in the AI's instructions.

- **Delete all and send email:** the confirmation is an `input()` prompt inside the Python function. The AI cannot type for you, so it cannot skip it. The final message ("Email Sent", "User Cancelled. Nothing deleted.") comes from the code and not from the AI, so it cannot be reworded wrongly.
- **Delete one lead and remove duplicates:** these use a preview step and a `confirm` flag that the AI sets. This is weaker, because the AI decides when to set it. See the known limits.
- **Phone numbers** are cleaned in code with a helper function, so `0300-1234567`, `03001234567` and `+92 300 1234567` are treated as the same number. Hyphens in names and notes are never touched.
- **Rows are deleted from the bottom up.** Deleting a row moves every row below it up by one, so deleting from the top would remove the wrong rows.
- **Emails** may use only facts saved in the lead. The system instruction forbids invented promises, prices, listings or dates, and requires a fixed sign-off. The AI is told never to guess an email address.
- **Secrets** (Gemini key, email password, Google credentials) live in `.env` and `credentials.json`. Both are listed in `.gitignore` and are never uploaded.
- **Retries:** if Gemini is busy or the connection drops, the program waits 1, 2, 4 and then 8 seconds and tries again instead of crashing.
- **Empty or short rows** are padded in code, so a lead saved without a note cannot crash the delete tool.

## Requirements

- Python 3 with these libraries: `google-genai`, `gspread`, `python-dotenv`, `httpx`
- A Gemini API key from Google AI Studio
- A Google Cloud project with the Google Sheets API enabled, and a service account
- A Gmail account with 2-Step Verification turned on and an App Password, for sending email

No paid plan is needed for the Sheets part. Creating a Google Cloud project and enabling the Sheets API did not require a billing account in the author's setup, but Google may ask for a card if you sign up for its free trial, so check the sign-up page for your region.

## Setup

1. Download the project and install the libraries: `pip install -r requirements.txt`
2. **Google Sheets access.** In Google Cloud Console, create a project and enable the Google Sheets API. Create a service account, add a JSON key, and save the downloaded file in the project folder as `credentials.json`.
3. **Prepare the sheet.** Create a Google Sheet and type the headers `NAME`, `PHONE`, `NOTE` in row 1. Share the sheet with the service account's email address (it is inside `credentials.json` as `client_email`) and give it Editor access. Put the sheet's exact name in the code where it says `gc.open(...)`.
4. **Create a `.env` file** in the project folder with three values: `GEMINI_API_KEY` (your Gemini key), `EMAIL_ADDRESS` (the Gmail address that sends mail), and `EMAIL_APP_PASSWORD` (the 16-character App Password, typed without spaces).
5. **Check `.gitignore`.** It must list `.env`, `credentials.json` and `__pycache__/` before you ever push to GitHub.
6. **Set the sender name.** In the system instruction, change `Qureshi Estate Agency` to the business that is sending the emails.
7. **Run it:** `python main.py`. Type `exit` to quit.

## Example session

- `Save Sara, 0321-7654321, wants a shop in Clifton`: saves the lead with the phone as `03217654321`.
- `Show all leads`: lists every lead.
- `Delete duplicates`: shows the duplicates and asks before deleting.
- `Delete the lead ending in 4567`: shows the lead and asks before deleting.
- `Write a follow-up email for Kamran's lead and send it to name@example.com`: shows the full draft, then waits. Type `SEND` to send it, or anything else to cancel.
- `Delete everything`: the terminal asks you to type `DELETE ALL`.

## Known limits

These are real, found during testing, and listed openly so nobody is surprised.

- **Terminal only.** The `DELETE ALL` and `SEND` confirmations use a keyboard prompt, so they need a terminal. A web version with Confirm and Cancel buttons is the planned next step.
- **Two tools have a weaker confirmation.** `del_lead` and `del_duplicate` rely on a `confirm` flag that the AI sets. The preview still shows exactly what will be deleted, and a delete is refused when several leads match, but it is not as strong as typing a phrase. The AI can also change digits it is given (for example, `45` became `0045`), which the exact 4-digit check and the preview catch.
- **Duplicates are matched by phone number only.** Two different people who share one number are treated as duplicates.
- **Your data goes to Google.** Lead details (names, phones, notes) are sent to the Gemini API so it can understand them. Tell clients this before using real data.
- **Built for small use.** It sends email through one Gmail account, which suits a few emails at a time, not bulk sending. It also works with one sheet and one user.
- **Occasional AI quirks.** The AI sometimes requests the same tool twice, or words a result itself when it requests two tools at once. The `SEND` and `DELETE ALL` prompts still protect the action.

## What I learned building this

- How function calling works, and why the AI only requests an action while the code runs it.
- Why an AI cannot be trusted to report results. The code must write the final message for dangerous actions.
- Why anything destructive needs a confirmation the AI cannot answer, such as `input()` in the code.
- How to handle real failures: a busy server (503), a dropped connection, and a slow DNS setting.
- How small things break real systems: a trailing comma, a plural key name, a wrong dictionary key, and rows that shift when one is deleted.
- When a no-code tool such as a Google Form or n8n is the better answer, and when custom code is worth it.

## Roadmap

1. A web interface with Confirm and Cancel buttons, so the confirmations no longer need a terminal.
2. Move the confirmation of `del_lead` and `del_duplicate` into code, the same way `DELETE ALL` works.
3. An email column in the sheet, so emails can go only to saved addresses.
4. A search tool that returns only matching leads, so large sheets do not slow every reply.
5. An update tool for editing a lead.
6. A version built with n8n, to compare the two approaches.

## Author

Built by Hasnain Qureshi, Karachi, as a practice project toward an AI automation business.

- [Fiverr gig](https://www.fiverr.com/s/wbAgZpq)
- [Upwork profile](https://www.upwork.com/freelancers/~01751f28c6877bb1dc?mp_source=share)
- [GitHub](https://github.com/hasnainhafeezqureshi-prog)
