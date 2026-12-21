# Prince WhatsApp Convo (Python)

A small, consent-first WhatsApp messaging service using Meta's official WhatsApp
Cloud API. It does not automate WhatsApp Web, pair personal accounts by QR, send
to groups, or run message loops/broadcasts.

## What it does

- Verifies Meta webhook challenges and `X-Hub-Signature-256` signatures.
- Persists explicit `START`/`STOP` consent and inbound-message timestamps in
  MongoDB, so consent and the 24-hour service window survive restarts.
- Processes each inbound WhatsApp message once using its message ID.
- Offers an authenticated, one-recipient send endpoint. A recipient must have
  explicitly opted in with `START`, must not have opted out with `STOP`, and
  must have messaged within the previous 24 hours.

No QR or WhatsApp Web session is stored. Configure an official Cloud API phone
number and Meta access token instead.

## Configure

1. Create a Meta WhatsApp Cloud API app and configure its webhook URL as
   `https://YOUR_HOST/webhook`.
2. Subscribe the app to the `messages` webhook field.
3. Copy `.env.example` to `.env` and set each value. Use the Graph API version
   supported by your Meta app. `API_TOKEN` is a separate, strong secret for
   protecting the manual send endpoint.
4. Start the service:

   ```sh
   python -m venv .venv
   . .venv/bin/activate
   pip install -r requirements.txt
   set -a && . ./.env && set +a
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```

The MongoDB user should have access only to the configured database. Keep
`.env` and API credentials out of source control.

## Consent and messaging

Contacts opt in by sending `START` to the configured WhatsApp number and opt
out by sending `STOP`. `HELP` does not change consent. The service does not
automatically reply to ordinary inbound messages.

Send one message to an opted-in contact inside the 24-hour service window:

```sh
curl -X POST http://localhost:8000/messages \
  -H "Authorization: Bearer $API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"to":"+15551234567","text":"Your requested update is ready."}'
```

The recipient must have sent `START` and a recent inbound message. Outside the
24-hour window, use Meta-approved message templates through a separately
implemented, consent-checked workflow.

## Endpoints

- `GET /health` — process health.
- `GET /webhook` — Meta webhook verification.
- `POST /webhook` — signed inbound webhook events.
- `POST /messages` — authenticated single-recipient text send.

## Tests

```sh
python -m unittest discover -s tests -v
```
