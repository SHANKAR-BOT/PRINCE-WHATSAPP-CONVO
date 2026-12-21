from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from pymongo import MongoClient
from starlette.middleware.sessions import SessionMiddleware

PHONE_PATTERN = re.compile(r"^\+?[1-9]\d{7,14}$")
TEMPLATE_PATTERN = re.compile(r"^[a-z0-9_]{1,512}$")
LANGUAGE_PATTERN = re.compile(r"^[a-z]{2,3}(?:_[A-Z]{2})?$")
MAX_PARAMETER_LENGTH = 1024

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#07130f"><title>Prince WhatsApp Convo</title>
<style>
:root{color-scheme:dark;--bg:#07130f;--panel:#101d18;--line:#24372f;--muted:#9bb2a6;--green:#42df91;--text:#effaf3;--red:#ff7777}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 75% -20%,#15432e 0,transparent 45%),var(--bg);color:var(--text);font:15px/1.5 Inter,ui-sans-serif,system-ui,-apple-system,Segoe UI,sans-serif;min-height:100vh}
button,input{font:inherit}button{border:0;border-radius:11px;padding:11px 15px;background:var(--green);color:#082116;font-weight:750;cursor:pointer}button.secondary{background:#1b2b24;color:var(--text);border:1px solid var(--line)}button.danger{color:#ffdada;background:#382022;border:1px solid #63383a}button:disabled{opacity:.55;cursor:wait}
.shell{width:min(1080px,calc(100% - 32px));margin:0 auto;padding:36px 0 64px}.top{display:flex;align-items:center;justify-content:space-between;margin-bottom:28px}.brand{display:flex;align-items:center;gap:12px}.logo{width:44px;height:44px;border-radius:15px;display:grid;place-items:center;background:linear-gradient(145deg,#53f2a0,#12a961);color:#082116;font-size:23px;font-weight:900}.brand small,.muted{color:var(--muted)}h1,h2,p{margin:0}h1{font-size:clamp(24px,4vw,36px);letter-spacing:-.04em}.tag{border:1px solid #2e5742;background:#12271c;color:#a6f5c5;border-radius:999px;padding:7px 11px;font-size:12px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}.card{background:linear-gradient(150deg,#12211a,#0d1813);border:1px solid var(--line);border-radius:20px;padding:22px;box-shadow:0 12px 40px #0002}.card.wide{grid-column:1/-1}.card h2{font-size:18px;margin-bottom:4px}.card>p{color:var(--muted);font-size:13px;margin-bottom:18px}
label{display:block;color:#b9cbbf;font-size:12px;font-weight:650;margin:12px 0 6px}input{width:100%;background:#08120e;border:1px solid #2a3c33;color:var(--text);border-radius:11px;padding:12px;outline:none}input:focus{border-color:var(--green);box-shadow:0 0 0 3px #42df9120}.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}.check{display:flex;gap:10px;align-items:flex-start;color:var(--muted);font-size:12px;margin:14px 0}.check input{width:auto;margin-top:3px;accent-color:var(--green)}.full{width:100%;margin-top:14px}.notice{min-height:22px;margin-top:10px;font-size:13px;color:var(--muted)}.notice.error{color:var(--red)}.notice.good{color:var(--green)}
.contact{display:flex;justify-content:space-between;align-items:center;gap:18px;border-top:1px solid var(--line);padding:16px 0}.contact:first-of-type{margin-top:14px}.contact strong{display:block}.contact small{color:var(--muted)}.contact-actions{display:flex;gap:8px;align-items:center}.empty{padding:25px 0;color:var(--muted);text-align:center}.hidden{display:none!important}.login{max-width:430px;margin:10vh auto}.login .card{padding:30px}
@media(max-width:720px){.grid{grid-template-columns:1fr}.card.wide{grid-column:auto}.shell{padding-top:22px}.contact{align-items:flex-start;flex-direction:column}.contact-actions{width:100%}.contact-actions button{flex:1}.row{grid-template-columns:1fr}}
</style></head>
<body><main class="shell">
<header class="top"><div class="brand"><div class="logo">P</div><div><h1>WhatsApp Convo</h1><small>Cloud API · consent-first messaging</small></div></div><div><span class="tag">Official API</span> <button id="logout" class="secondary hidden">Sign out</button></div></header>
<section id="login-view" class="login"><div class="card"><h2>Welcome back</h2><p>Sign in with the dashboard API token configured on your server.</p><form id="login-form"><label for="token">Dashboard token</label><input id="token" type="password" autocomplete="current-password" required><button class="full">Sign in</button></form><div class="notice" id="login-notice"></div></div></section>
<section id="app-view" class="hidden"><div class="grid">
<article class="card"><h2>Add opted-in contact</h2><p>Only add someone after they have clearly agreed to receive your WhatsApp messages.</p><form id="contact-form"><label>Phone number</label><input name="to" placeholder="+15551234567" required><label>Consent record / source</label><input name="consent_note" placeholder="How and when they opted in" maxlength="300" required><label class="check"><input name="confirmed" type="checkbox" required><span>I confirm this person explicitly opted in to WhatsApp messages.</span></label><button class="full">Save consent</button></form><div class="notice" id="contact-notice"></div></article>
<article class="card"><h2>Send approved template</h2><p>Use a template already approved in Meta. Template messages work without an inbound webhook.</p><form id="send-form"><label>Opted-in recipient</label><input name="to" placeholder="+15551234567" required><div class="row"><div><label>Approved template name</label><input name="template_name" placeholder="order_update" pattern="[a-z0-9_]+" required></div><div><label>Language code</label><input name="language" value="en_US" pattern="[a-z]{2,3}(_[A-Z]{2})?" required></div></div><label>Body parameters (one per line, optional)</label><input name="parameters" placeholder="Order 1042"><button class="full">Send one template message</button></form><div class="notice" id="send-notice"></div></article>
<article class="card wide"><h2>Consent list</h2><p>Stored in MongoDB. Revoking consent immediately blocks further sends from this dashboard.</p><div id="contacts"><div class="empty">Loading contacts…</div></div><div class="notice" id="list-notice"></div></article>
</div></section>
</main>
<script>
const $=s=>document.querySelector(s), notice=(el,msg,error=false)=>{el.textContent=msg;el.className='notice'+(msg?(error?' error':' good'):'')};
async function api(url,body){const r=await fetch(url,{method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-CSRF-Token':document.body.dataset.csrf||''},body:body?JSON.stringify(body):undefined});let d={};try{d=await r.json()}catch{}if(!r.ok)throw Error(d.detail||'Request failed');return d}
function show(logged,csrf){document.body.dataset.csrf=csrf||'';$('#login-view').classList.toggle('hidden',logged);$('#app-view').classList.toggle('hidden',!logged);$('#logout').classList.toggle('hidden',!logged);if(logged)loadContacts()}
async function loadContacts(){const box=$('#contacts');try{const d=await api('/ui/state');box.replaceChildren();if(!d.contacts.length){box.innerHTML='<div class="empty">No contacts saved yet. Add an opted-in contact above.</div>';return}for(const c of d.contacts){const item=document.createElement('div');item.className='contact';const info=document.createElement('div'),name=document.createElement('strong'),meta=document.createElement('small');name.textContent='+'+c.phone;meta.textContent=(c.opted_in?'Opted in':'Opted out')+' · '+(c.consent_note||'No note');info.append(name,meta);item.append(info);if(c.opted_in){const b=document.createElement('button');b.className='danger';b.textContent='Revoke consent';b.onclick=async()=>{if(!confirm('Revoke consent for this number?'))return;try{await api('/ui/contacts/opt-out',{to:'+'+c.phone});await loadContacts()}catch(e){notice($('#list-notice'),e.message,true)}};item.append(b)}box.append(item)}}catch(e){notice($('#list-notice'),e.message,true)}}
$('#login-form').onsubmit=async e=>{e.preventDefault();try{const d=await api('/ui/login',{token:$('#token').value});$('#token').value='';show(true,d.csrf)}catch(x){notice($('#login-notice'),x.message,true)}};
$('#logout').onclick=async()=>{try{const d=await api('/ui/logout',{});show(false,d.csrf)}catch(e){notice($('#login-notice'),e.message,true)}};
$('#contact-form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);try{await api('/ui/contacts',{to:f.get('to'),consent_note:f.get('consent_note'),confirmed:f.get('confirmed')==='on'});e.target.reset();notice($('#contact-notice'),'Consent record saved.');await loadContacts()}catch(x){notice($('#contact-notice'),x.message,true)}};
$('#send-form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),params=String(f.get('parameters')||'').split('\n').map(x=>x.trim()).filter(Boolean);try{const d=await api('/ui/messages/template',{to:f.get('to'),template_name:f.get('template_name'),language:f.get('language'),parameters:params});notice($('#send-notice'),'Sent successfully · '+(d.message_id||'accepted'));}catch(x){notice($('#send-notice'),x.message,true)}};
(async()=>{try{const d=await api('/ui/state');show(true,d.csrf)}catch{show(false,'')}})();
</script></body></html>"""


@dataclass(frozen=True)
class Settings:
    mongo_uri: str
    mongo_db_name: str
    access_token: str
    phone_number_id: str
    graph_api_version: str
    api_token: str

    @classmethod
    def from_env(cls) -> Settings:
        names = {
            "MONGO_URI": os.getenv("MONGO_URI", "mongodb://localhost:27017"),
            "MONGO_DB_NAME": os.getenv("MONGO_DB_NAME", "whatsapp_convo"),
            "META_ACCESS_TOKEN": os.getenv("META_ACCESS_TOKEN", ""),
            "WHATSAPP_PHONE_NUMBER_ID": os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""),
            "WHATSAPP_GRAPH_API_VERSION": os.getenv("WHATSAPP_GRAPH_API_VERSION", ""),
            "API_TOKEN": os.getenv("API_TOKEN", ""),
        }
        missing = [key for key, value in names.items() if not value]
        if missing:
            raise RuntimeError(f"Missing required environment values: {', '.join(missing)}")
        if len(names["API_TOKEN"]) < 32:
            raise RuntimeError("API_TOKEN must be at least 32 characters")
        return cls(
            mongo_uri=names["MONGO_URI"],
            mongo_db_name=names["MONGO_DB_NAME"],
            access_token=names["META_ACCESS_TOKEN"],
            phone_number_id=names["WHATSAPP_PHONE_NUMBER_ID"],
            graph_api_version=names["WHATSAPP_GRAPH_API_VERSION"],
            api_token=names["API_TOKEN"],
        )


def normalize_phone(value: str) -> str:
    if not PHONE_PATTERN.fullmatch(value):
        raise ValueError("Phone number must be in international format")
    return value.lstrip("+")


def create_app(
    *,
    settings: Settings | None = None,
    database: Any | None = None,
    http_client: httpx.Client | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.settings = settings or Settings.from_env()
        application.state.database = database
        application.state.mongo_client = None
        application.state.http_client = http_client
        owns_http_client = http_client is None
        if application.state.database is None:
            client = MongoClient(application.state.settings.mongo_uri, tz_aware=True)
            client.admin.command("ping")
            application.state.mongo_client = client
            application.state.database = client[application.state.settings.mongo_db_name]
        application.state.database["contacts"].create_index("opted_in")
        if application.state.http_client is None:
            application.state.http_client = httpx.Client(timeout=15.0)
        try:
            yield
        finally:
            if application.state.mongo_client is not None:
                application.state.mongo_client.close()
            if owns_http_client and application.state.http_client is not None:
                application.state.http_client.close()

    application = FastAPI(
        title="Prince WhatsApp Convo",
        version="1.0.0",
        lifespan=lifespan,
    )
    session_key = (
        settings.api_token
        if settings is not None
        else os.getenv("API_TOKEN") or secrets.token_urlsafe(32)
    )
    application.add_middleware(
        SessionMiddleware,
        secret_key=session_key,
        session_cookie="prince_convo_session",
        max_age=60 * 60 * 12,
        same_site="strict",
        https_only=True,
    )

    def require_dashboard_session(request: Request) -> str:
        if request.session.get("authenticated") is not True:
            raise HTTPException(status_code=401, detail="Sign in required")
        token = request.session.get("csrf")
        if not isinstance(token, str):
            raise HTTPException(status_code=401, detail="Sign in required")
        return token

    def check_csrf(request: Request, csrf_token: str) -> None:
        supplied = request.headers.get("X-CSRF-Token", "")
        if not supplied or not hmac.compare_digest(supplied, csrf_token):
            raise HTTPException(status_code=403, detail="Invalid request token")

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/", response_class=HTMLResponse)
    def dashboard() -> HTMLResponse:
        return HTMLResponse(PAGE)

    @application.post("/ui/login")
    async def login(request: Request) -> dict[str, str]:
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON") from None
        token = payload.get("token") if isinstance(payload, dict) else None
        if not isinstance(token, str) or not hmac.compare_digest(
            token.encode(), application.state.settings.api_token.encode()
        ):
            raise HTTPException(status_code=401, detail="Invalid dashboard token")
        csrf = secrets.token_urlsafe(32)
        request.session.clear()
        request.session.update({"authenticated": True, "csrf": csrf})
        return {"csrf": csrf}

    @application.post("/ui/logout")
    async def logout(request: Request) -> dict[str, str]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        request.session.clear()
        return {"csrf": ""}

    @application.get("/ui/state")
    def dashboard_state(request: Request) -> dict[str, Any]:
        csrf = require_dashboard_session(request)
        rows = application.state.database["contacts"].find({}).sort("updated_at", -1).limit(200)
        contacts = [
            {
                "phone": row["_id"],
                "opted_in": bool(row.get("opted_in")),
                "consent_note": row.get("consent_note", ""),
            }
            for row in rows
        ]
        return {"csrf": csrf, "contacts": contacts}

    @application.post("/ui/contacts")
    async def save_contact(request: Request) -> dict[str, str]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON") from None
        if not isinstance(payload, dict) or payload.get("confirmed") is not True:
            raise HTTPException(status_code=422, detail="Confirm the contact's explicit opt-in")
        recipient_value = payload.get("to")
        note = payload.get("consent_note")
        if not isinstance(recipient_value, str) or not isinstance(note, str) or not note.strip():
            raise HTTPException(status_code=422, detail="Phone and consent record are required")
        if len(note.strip()) > 300:
            raise HTTPException(status_code=422, detail="Consent record must be 300 characters or fewer")
        try:
            recipient = normalize_phone(recipient_value)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        now = datetime.now(timezone.utc)
        application.state.database["contacts"].update_one(
            {"_id": recipient},
            {
                "$set": {
                    "opted_in": True,
                    "consent_note": note.strip(),
                    "consent_at": now,
                    "updated_at": now,
                },
                "$unset": {"opted_out_at": ""},
            },
            upsert=True,
        )
        return {"status": "saved"}

    @application.post("/ui/contacts/opt-out")
    async def opt_out_contact(request: Request) -> dict[str, str]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON") from None
        phone_value = payload.get("to") if isinstance(payload, dict) else None
        if not isinstance(phone_value, str):
            raise HTTPException(status_code=422, detail="Phone number is required")
        try:
            recipient = normalize_phone(phone_value)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        now = datetime.now(timezone.utc)
        result = application.state.database["contacts"].update_one(
            {"_id": recipient, "opted_in": True},
            {"$set": {"opted_in": False, "opted_out_at": now, "updated_at": now}},
        )
        if not result.matched_count:
            raise HTTPException(status_code=404, detail="Opted-in contact not found")
        return {"status": "opted_out"}

    @application.post("/ui/messages/template")
    async def send_template(request: Request) -> dict[str, Any]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON") from None
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="Invalid message")
        try:
            recipient = normalize_phone(payload.get("to", ""))
        except (ValueError, TypeError) as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        template_name = payload.get("template_name")
        language = payload.get("language")
        parameters = payload.get("parameters", [])
        if not isinstance(template_name, str) or not TEMPLATE_PATTERN.fullmatch(template_name):
            raise HTTPException(status_code=422, detail="Invalid approved template name")
        if not isinstance(language, str) or not LANGUAGE_PATTERN.fullmatch(language):
            raise HTTPException(status_code=422, detail="Invalid template language code")
        if not isinstance(parameters, list) or len(parameters) > 20:
            raise HTTPException(status_code=422, detail="Template supports up to 20 text parameters")
        if any(
            not isinstance(value, str) or not value.strip() or len(value) > MAX_PARAMETER_LENGTH
            for value in parameters
        ):
            raise HTTPException(status_code=422, detail="Template parameters must be non-empty text")
        contact = application.state.database["contacts"].find_one(
            {"_id": recipient, "opted_in": True}
        )
        if not contact:
            raise HTTPException(status_code=403, detail="Recipient has not opted in")
        template: dict[str, Any] = {
            "name": template_name,
            "language": {"code": language},
        }
        if parameters:
            template["components"] = [
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": value.strip()} for value in parameters],
                }
            ]
        config: Settings = application.state.settings
        url = (
            f"https://graph.facebook.com/{config.graph_api_version}/"
            f"{config.phone_number_id}/messages"
        )
        try:
            response = application.state.http_client.post(
                url,
                headers={"Authorization": f"Bearer {config.access_token}"},
                json={
                    "messaging_product": "whatsapp",
                    "recipient_type": "individual",
                    "to": recipient,
                    "type": "template",
                    "template": template,
                },
            )
        except httpx.HTTPError:
            raise HTTPException(status_code=502, detail="WhatsApp Cloud API request failed") from None
        if response.is_error:
            raise HTTPException(status_code=502, detail="WhatsApp Cloud API rejected the message")
        try:
            result = response.json()
        except ValueError:
            raise HTTPException(status_code=502, detail="Invalid response from Cloud API") from None
        if not isinstance(result, dict):
            raise HTTPException(status_code=502, detail="Invalid response from Cloud API")
        messages = result.get("messages")
        message_id = messages[0].get("id") if isinstance(messages, list) and messages else None
        return {"status": "sent", "message_id": message_id}

    return application


app = create_app()
