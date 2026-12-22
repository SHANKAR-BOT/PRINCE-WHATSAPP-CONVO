# Prince Malhotra WhatsApp Control Center

A consent-first dashboard that connects to WhatsApp using Neonize. Start QR
pairing from the dashboard or request a phone pairing code. The dashboard
considers an account connected only when Neonize reports both an active
authenticated `Connected` event and a logged-in account; opening a network
connection alone does not mean WhatsApp has been linked. The linked-device
session uses Neonize's local database and is backed up per user to MongoDB
GridFS so it can be restored after a restart.

## What works

- Create an account or sign in to the shared dashboard. Usernames, saved
  recipients, message queues, and WhatsApp sessions are isolated per account.
- Connect using a QR code on another phone, or request a phone pairing code
  when linking from the same phone.
- Configure one recipient, their saved name and opt-in confirmation, message
  interval, and send-once or repeat mode from one simple form.
- Load messages from an allowlisted GitHub text file or enter custom messages,
  one per line. Save the configuration and queue progress in MongoDB.
  Each non-empty line is sent individually to the opted-in recipient.
  A running queue resumes after a Render restart, while a stopped queue stays
  stopped until resumed from the dashboard. Choose **Repeat continuously**
  to loop through the selected lines until you stop the queue.
- The saved recipient name is prefixed to each scheduled message.
- The activity console uses color-coded events and 12-hour India Standard Time.

Only send messages to people who have explicitly agreed to receive them. The
queue sends sequentially only to the one saved recipient. Neonize uses
WhatsApp's linked-device protocol; it is not Meta's official Cloud API.

## Run locally

1. Copy `.env.example` to `.env` and set MongoDB plus a strong session secret.
   `NEONIZE_DB_PATH` defaults to `neonize.db`; per-user linked-device sessions
   are stored in the adjacent `neonize-sessions` directory.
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
Render's HTTPS endpoint. The signed dashboard cookie is HTTPS-only. Create a
username and password, then pair WhatsApp and save a message configuration.
Account creation is open and currently has no email verification or password
reset flow, so users should keep their login credentials safe.

## Deploy on Render

Use **New > Blueprint** and select this repository. `render.yaml` configures a
Free Web Service, temporary Neonize session storage, and a generated
cookie-signing secret. Set these Render environment variables:

- `MONGO_URI` (required): your MongoDB connection string, reachable from Render.
- `API_TOKEN` (Blueprint-generated): session-cookie signing secret; for manual
  setup, use a random value of at least 32 characters. Users create their own
  dashboard accounts and do not share this secret.
- `MONGO_DB_NAME` (optional): defaults to `whatsapp_convo`.
- `NEONIZE_DB_PATH` (Blueprint-configured): `/tmp/neonize.db`; the app creates
  one separate local session database per user under `/tmp/neonize-sessions/`.

The Free plan does not support persistent disks and may spin down after
inactivity. WhatsApp login sessions are backed up to MongoDB GridFS and
restored when the app starts, so pairing should survive Render restarts,
spin-downs, and deploys. The app keeps a temporary local copy for Neonize and
syncs it to MongoDB after pairing, periodically, and at shutdown. Keep the
MongoDB database available and grant it read/write access, including GridFS
collections. Session files contain linked-device credentials; protect access
to the MongoDB database and its connection string.

Queue settings and progress are also stored in MongoDB. The app falls back to
temporary local storage when the configured session directory is not writable.

Keep one Render web service instance: WhatsApp clients are held by the app
process, and multiple instances can cause session conflicts or duplicate queue
sending.

For manual service setup, use:

- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Instance: Free (may sleep after inactivity)
- `NEONIZE_DB_PATH`: `/tmp/neonize.db`

The app's `/health` endpoint can be used as the health check. Keep secrets and
MongoDB access private.
