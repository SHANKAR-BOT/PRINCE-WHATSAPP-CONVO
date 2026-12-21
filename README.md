# Prince WhatsApp Convo (Python)

A consent-first dashboard for Meta's official WhatsApp Cloud API. It does not
use WhatsApp Web, QR pairing, an inbound webhook, automatic replies, groups, or
message loops.

## What works without a webhook

- Sign in to a responsive dashboard with `API_TOKEN`.
- Save and revoke a contact's explicit opt-in in MongoDB.
- Send a single Meta-approved WhatsApp template to a contact who has opted in.
- Keep consent records through application restarts.

Without a webhook, incoming messages and recipients' `STOP` replies cannot be
received automatically. Record consent only after the person has opted in, and
revoke it promptly if they opt out through another channel. Free-form messages
and inbound auto-replies are not available in this no-webhook mode. Template
names and languages must already be approved/configured in Meta.

## Run locally

1. Copy `.env.example` to `.env` and set MongoDB Atlas/local MongoDB plus the
   Meta Cloud API credentials.
2. Generate `API_TOKEN` with
   `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
3. Install and start:

   ```sh
   python -m venv .venv
   . .venv/bin/activate
   pip install -r requirements.txt
   set -a && . ./.env && set +a
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```

Open `https://localhost:8000` through a local HTTPS proxy, or deploy behind
Render's HTTPS endpoint. The signed dashboard cookie is HTTPS-only.

## Deploy on Render

Use **New > Blueprint** and select this repository. `render.yaml` configures an
always-on Starter Web Service and generates a strong dashboard token. Add
`MONGO_URI`, `META_ACCESS_TOKEN`, and `WHATSAPP_PHONE_NUMBER_ID` in the Render
service environment. The MongoDB database must be reachable from Render.

For manual setup, use:

- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Instance: always-on paid instance (free instances may sleep)

The app's `/health` endpoint can be used as the health check. Keep secrets in
Render environment variables, never in the repository.

## Tests

```sh
python -m unittest discover -s tests -v
```
