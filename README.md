# Prince Malhotra WhatsApp Control Center

A consent-first dashboard that connects to WhatsApp using Neonize. Start QR
pairing from the dashboard or request a phone pairing code. The dashboard
considers an account connected only when Neonize reports both an active
authenticated `Connected` event and a logged-in account; opening a network
connection alone does not mean WhatsApp has been linked. The linked-device
session is stored in Neonize's database, separate from the MongoDB contact
and consent records.

## What works

- Sign in to a responsive dashboard with `API_TOKEN`.
- Pair and reconnect a WhatsApp account with Neonize using either a QR code or
  the phone-number pairing code.
- Select a calling code (India +91 by default) for contacts, messages, and pairing.
- Load editable text from the three allowlisted GitHub raw files, or enter custom
  text; a send action delivers one message at a time.
- Save a sequential shayari queue from a GitHub raw file. Each non-empty line is
  sent individually to one opted-in contact at a user-selected
  interval; queue progress and running/stopped state are stored in MongoDB.
  A running queue resumes after a Render restart, while a stopped queue stays
  stopped until resumed from the dashboard. Choose **Repeat continuously**
  to loop through the selected lines until you stop the queue.
- Monitor service uptime, successful sends this run, connection state, and a
  privacy-safe live activity console.
- Save and revoke a contact's explicit opt-in in MongoDB.
- Save a recipient name with the contact; the name is prefixed to each direct
  or scheduled message.
- View joined WhatsApp group names and JIDs from the connected account.

Only add contacts after they have clearly agreed to receive messages. Revoke
consent promptly when a person opts out. This application does not implement
automatic replies, group messaging, or recipient broadcasts. Group JIDs are
displayed for reference only. A saved queue sends sequentially only to its
selected, explicitly opted-in contact. Neonize uses WhatsApp's linked-device
protocol; it is not Meta's official Cloud API.

## Run locally

1. Copy `.env.example` to `.env` and set MongoDB plus a strong dashboard token.
   `NEONIZE_DB_PATH` defaults to `neonize.db`; keep that file private because
   it contains the linked-device session.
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
Render's HTTPS endpoint. The signed dashboard cookie is HTTPS-only. Sign in,
then scan the QR code in WhatsApp under **Linked devices**, or enter your
WhatsApp number to request a pairing code and choose **Link with phone number
instead** under **Linked devices**.

## Deploy on Render

Use **New > Blueprint** and select this repository. `render.yaml` configures an
always-on Starter Web Service, a persistent disk for Neonize's session, and a
generated dashboard token. Set these Render environment variables:

- `MONGO_URI` (required): your MongoDB connection string, reachable from Render.
- `API_TOKEN` (Blueprint-generated): dashboard login token; for manual setup,
  use a random value of at least 32 characters.
- `MONGO_DB_NAME` (optional): defaults to `whatsapp_convo`.
- `NEONIZE_DB_PATH` (Blueprint-configured): `/var/data/neonize.db`; retain the
  Blueprint's persistent disk so the linked WhatsApp session survives deploys.

For manual setup, create a persistent disk mounted at `/var/data` and set
`NEONIZE_DB_PATH=/var/data/neonize.db`. Queue settings and progress are stored
in MongoDB, so keep that database available across service restarts.
The queue runner is intended for one Render web-service instance; multiple
instances could send duplicates.

The persistent disk retains any previously linked WhatsApp session across
deploys. A deploy by itself does not link an account. If the dashboard reports
an account is already linked unexpectedly, check that `NEONIZE_DB_PATH` does
not point to a database from an earlier session; changing it to a new filename
on the mounted disk starts with a fresh Neonize session.

For manual service setup, use:

- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Instance: always-on paid instance (free instances may sleep)
- Persistent disk: mount at `/var/data`, and set `NEONIZE_DB_PATH` to
  `/var/data/neonize.db`

The app's `/health` endpoint can be used as the health check. Keep secrets and
the Neonize session database private.
