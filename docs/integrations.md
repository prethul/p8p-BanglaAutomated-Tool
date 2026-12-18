# Forms and Gmail

Open Templates, choose Task request form, then Use template. Select Form Trigger to edit fields or preview. Listen for test event enables a temporary test link. Activate the workflow to enable the production link. Inspect results in Executions or Database → Tasks. The template records one task per accepted submission.

Public clients read GET /api/v1/forms/{endpoint} and submit POST to the same URL with values, a UUIDv4 submissionId and an empty website honeypot. Reuse the ID when retrying a submission. Editors manage listeners through POST /api/v1/workflows/{id}/listen and /stop-listening. Test URLs expire after the configured minutes. Password values are redacted before storage and downstream execution. Wait-for-completion mode waits up to 15 seconds.

Enable Gmail API for the existing Google OAuth web client. Configure GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and GOOGLE_REDIRECT_URI as described below and grant gmail.metadata via Credentials → Connect Gmail. Select the mailbox on Gmail Trigger in the Gmail to tasks template. Activation records the current history ID and starts polling every minute. Optional filters match sender address and subject. Republish after reconnecting an expired mailbox history cursor. See the [Gmail history API](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.history/list).

# Live verification runbook

Optional probes from backend use `uv run python -m checks.live telegram sheets openai`. Pass only the services you intend to contact. Export CHECK_BOT_TOKEN for getMe, CHECK_SHEETS_REFRESH and CHECK_SHEET_ID for a read of A1, and OPENAI_API_KEY for a small billable generation. Optionally set CHECK_TAB. The Google client variables must also be configured. Use temporary test credentials in a private terminal. Probes print status only.

Use a dedicated test workspace and non-production destinations. Complete configuration in README.md. Record provider response IDs privately. Never include tokens or authorization codes in reports.

1. Register an email account in Supabase, confirm the email, sign out and back in. Exercise Google login and password reset. Try accessing a second workspace without membership.
2. Configure an OpenAI key and ask for a daily sales summary from Sheets to Telegram. Repeat in Bangla or Banglish. Check that missing IDs remain blank, review the graph, apply it and test the AI node on a sample. Check model usage. Test a valid strict schema and verify json in the result.
3. Create a private Telegram bot with BotFather. Connect and verify it. Set the test chat ID, use plain text and explicitly test one message. Match the returned message_id to the delivered message.
4. Grant the Sheets OAuth client access to a disposable account. Enter a spreadsheet ID, tab and A1 range. Read rows, append one row using values such as `["{{input.name}}","{{input.email}}"]`, search for that name, update its specific row and re-read. Verify token refresh and disconnect.
5. Send two identical webhook requests with the same Idempotency-Key. Expect the same ID. Publish an every-minute schedule, stop the scheduler for two minutes, restart it, and verify the coalesced run. Deactivate when finished.
