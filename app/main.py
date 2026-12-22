from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import httpx
import inspect
import io
import logging
import os
import re
import secrets
import shutil
import sqlite3
import tempfile
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from gridfs import GridFSBucket
from neonize.exc import NeonizeError
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from starlette.middleware.sessions import SessionMiddleware

PHONE_PATTERN = re.compile(r"^\+?[1-9]\d{7,14}$")
MAX_MESSAGE_LENGTH = 4096
MAX_MESSAGE_BANK_BYTES = 16 * 1024
MAX_SCHEDULED_MESSAGES = 100
MAX_SCHEDULE_INTERVAL_SECONDS = 24 * 60 * 60
USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")
LOGGER = logging.getLogger(__name__)
MESSAGE_BANK_URLS = {
    "capital": "https://raw.githubusercontent.com/SHANKAR-BOT/WHATSAPP-TXT-FILE/refs/heads/main/CAPITAL.txt",
    "math": "https://raw.githubusercontent.com/SHANKAR-BOT/WHATSAPP-TXT-FILE/refs/heads/main/MATH.txt",
    "small": "https://raw.githubusercontent.com/SHANKAR-BOT/WHATSAPP-TXT-FILE/refs/heads/main/SMALL.txt",
}

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#07130f"><title>Prince Malhotra | WhatsApp Control Center</title>
<style>
:root{color-scheme:dark;--bg:#07130f;--panel:#101d18;--line:#24372f;--muted:#9bb2a6;--green:#42df91;--text:#effaf3;--red:#ff7777}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 75% -20%,#15432e 0,transparent 45%),var(--bg);color:var(--text);font:15px/1.5 Inter,ui-sans-serif,system-ui,-apple-system,Segoe UI,sans-serif;min-height:100vh}
button,input,textarea{font:inherit}button{border:0;border-radius:11px;padding:11px 15px;background:var(--green);color:#082116;font-weight:750;cursor:pointer}button.secondary{background:#1b2b24;color:var(--text);border:1px solid var(--line)}button.danger{color:#ffdada;background:#382022;border:1px solid #63383a}button:disabled{opacity:.55;cursor:wait}
.shell{width:min(1080px,calc(100% - 32px));margin:0 auto;padding:36px 0 64px}.top{display:flex;align-items:center;justify-content:space-between;margin-bottom:28px}.brand{display:flex;align-items:center;gap:12px}.logo{width:44px;height:44px;border-radius:15px;display:grid;place-items:center;background:linear-gradient(145deg,#53f2a0,#12a961);color:#082116;font-size:23px;font-weight:900}.brand small,.muted{color:var(--muted)}h1,h2,p{margin:0}h1{font-size:clamp(24px,4vw,36px);letter-spacing:-.04em}.tag{border:1px solid #2e5742;background:#12271c;color:#a6f5c5;border-radius:999px;padding:7px 11px;font-size:12px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}.card{background:linear-gradient(150deg,#12211a,#0d1813);border:1px solid var(--line);border-radius:20px;padding:22px;box-shadow:0 12px 40px #0002}.card.wide{grid-column:1/-1}.card h2{font-size:18px;margin-bottom:4px}.card>p{color:var(--muted);font-size:13px;margin-bottom:18px}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-bottom:18px}.stat{padding:18px 20px;background:linear-gradient(145deg,#14251d,#0c1712);border:1px solid var(--line);border-radius:18px;box-shadow:0 12px 35px #0002}.stat-label{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.08em}.stat-value{display:block;margin-top:7px;font-size:clamp(20px,3vw,28px);font-weight:800;letter-spacing:-.04em}.stat-sub{font-size:12px;color:var(--muted)}.live-dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--red);margin-right:8px}.live-dot.on{background:var(--green);box-shadow:0 0 12px var(--green)}
label{display:block;color:#b9cbbf;font-size:12px;font-weight:650;margin:12px 0 6px}input,textarea,select{width:100%;background:#08120e;border:1px solid #2a3c33;color:var(--text);border-radius:11px;padding:12px;outline:none}input:focus,textarea:focus,select:focus{border-color:var(--green);box-shadow:0 0 0 3px #42df9120}.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}.phone-row{display:grid;grid-template-columns:minmax(145px,.45fr) 1fr;gap:10px}.phone-action{display:grid;grid-template-columns:minmax(145px,.45fr) 1fr auto;gap:10px}.check{display:flex;gap:10px;align-items:flex-start;color:var(--muted);font-size:12px;margin:14px 0}.check input{width:auto;margin-top:3px;accent-color:var(--green)}.full{width:100%;margin-top:14px}.notice{min-height:22px;margin-top:10px;font-size:13px;color:var(--muted)}.notice.error{color:var(--red)}.notice.good{color:var(--green)}
.console{height:220px;overflow:auto;background:#050b08;border:1px solid #20352a;border-radius:13px;padding:14px;font:12px/1.7 ui-monospace,SFMono-Regular,Consolas,monospace}.console-line{display:grid;grid-template-columns:100px 1fr;gap:10px}.console-time{color:#94a3ff}.console-event{color:#a9bac1}.console-event.success{color:#42df91}.console-event.warning{color:#ffd166}.console-event.error{color:#ff7777}.console-empty{color:var(--muted)}.queue-preview{max-height:180px;overflow:auto;padding-left:28px;white-space:pre-wrap;color:var(--muted);font-size:12px}.queue-preview li{padding:5px 0}
.contact{display:flex;justify-content:space-between;align-items:center;gap:18px;border-top:1px solid var(--line);padding:16px 0}.contact:first-of-type{margin-top:14px}.contact strong{display:block}.contact small{color:var(--muted)}.contact-actions{display:flex;gap:8px;align-items:center}.empty{padding:25px 0;color:var(--muted);text-align:center}.hidden{display:none!important}.login{max-width:430px;margin:10vh auto}.login .card{padding:30px}
@media(max-width:720px){.grid{grid-template-columns:1fr}.card.wide{grid-column:auto}.shell{padding-top:22px}.contact{align-items:flex-start;flex-direction:column}.contact-actions{width:100%}.contact-actions button{flex:1}.row,.stats{grid-template-columns:1fr}.phone-action{grid-template-columns:1fr}.phone-row{grid-template-columns:135px 1fr}.console-line{grid-template-columns:72px 1fr}}
</style></head>
<body><main class="shell">
<header class="top"><div class="brand"><div class="logo">P</div><div><h1>PRINCE MALHOTRA</h1><small>WhatsApp Control Center · Neonize</small></div></div><div><span class="tag">SECURE CONSOLE</span> <button id="logout" class="secondary hidden">Sign out</button></div></header>
<section id="login-view" class="login"><div class="card"><h2>Your WhatsApp workspace</h2><p>Create your own account or sign in. Every account has a separate WhatsApp session and message queue.</p><form id="login-form"><label for="username">Username</label><input id="username" name="username" minlength="3" maxlength="32" autocomplete="username" required><label for="password">Password</label><input id="password" name="password" type="password" minlength="12" autocomplete="current-password" required><button class="full">Sign in</button></form><button id="show-signup" class="secondary full" type="button">Create account</button><form id="signup-form" class="hidden"><label for="new-username">Choose a username</label><input id="new-username" name="username" minlength="3" maxlength="32" autocomplete="username" required><label for="new-password">Create a password (12+ characters)</label><input id="new-password" name="password" type="password" minlength="12" autocomplete="new-password" required><button class="full">Create my account</button></form><div class="notice" id="login-notice"></div></div></section>
<section id="app-view" class="hidden">
<div class="grid">
<article class="card wide" id="connection-card"><h2>1. Connect WhatsApp</h2><p id="connection-help">Scan the QR with another phone, or generate a pairing code for this phone.</p><div id="connection-status" class="notice">Checking connection…</div><button id="start-qr" class="secondary" type="button">Generate QR code</button><img id="pairing-qr" class="hidden" alt="WhatsApp device pairing QR code" width="240" height="240"><form id="pair-code-form"><label for="pair-phone">Pair using this phone number</label><div class="phone-action"><select name="country_code" data-country-code aria-label="Country calling code" required></select><input id="pair-phone" name="phone" type="tel" inputmode="numeric" placeholder="9876543210" required><button>Generate pairing code</button></div><p class="muted">WhatsApp → Linked devices → Link a device → Link with phone number instead.</p></form><div id="pairing-code" class="tag hidden"></div><div class="notice" id="pair-code-notice"></div></article>
<article class="card wide hidden" id="queue-card"><h2>2. Configure messages</h2><p>One message per line. A saved contact name is added before every message. Only message people who agreed to receive them.</p><form id="schedule-form"><label for="schedule-country">Recipient phone number</label><div class="phone-row"><select id="schedule-country" name="country_code" data-country-code aria-label="Country calling code" required></select><input id="schedule-phone" name="to" type="tel" inputmode="numeric" placeholder="9876543210" required></div><label for="schedule-name">Recipient name</label><input id="schedule-name" name="name" maxlength="80" placeholder="Name added to each message" required><label class="check"><input id="schedule-confirmed" name="confirmed" type="checkbox" required><span>I confirm this recipient explicitly agreed to receive WhatsApp messages.</span></label><label for="schedule-bank">Message source</label><select id="schedule-bank"><option value="custom">Write my own messages</option><option value="capital">CAPITAL.txt</option><option value="math">MATH.txt</option><option value="small">SMALL.txt</option></select><label for="schedule-text">Messages (one per line)</label><textarea id="schedule-text" rows="7" placeholder="Write each message on a separate line"></textarea><div class="notice" id="schedule-notice"></div><label for="schedule-interval">Seconds between messages</label><input id="schedule-interval" type="number" min="1" max="86400" value="60" required><label for="schedule-loop">Sending mode</label><select id="schedule-loop"><option value="once">Send each message once</option><option value="loop">Repeat until I stop</option></select><button class="full">Save configuration</button></form><div class="notice" id="schedule-progress"></div><button id="schedule-start" class="secondary" type="button" disabled>Start</button> <button id="schedule-stop" class="danger" type="button" disabled>Stop</button></article>
<article class="card wide hidden" id="console-card"><h2>Activity console</h2><p>Recent activity · India Standard Time</p><div class="console" id="console-log" aria-live="polite"><div class="console-empty">Waiting for activity…</div></div></article>
</div></section>
</main>
<script>
const $=s=>document.querySelector(s), notice=(el,msg,error=false)=>{el.textContent=msg;el.className='notice'+(msg?(error?' error':' good'):'')};
async function api(url,body){const r=await fetch(url,{method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-CSRF-Token':document.body.dataset.csrf||''},body:body?JSON.stringify(body):undefined});let d={};try{d=await r.json()}catch{}if(!r.ok)throw Error(d.detail||'Request failed');return d}
const callingCodes=[['91','India'],['1','United States / Canada'],['44','United Kingdom'],['61','Australia'],['64','New Zealand'],['92','Pakistan'],['880','Bangladesh'],['977','Nepal'],['94','Sri Lanka'],['971','United Arab Emirates'],['966','Saudi Arabia'],['974','Qatar'],['965','Kuwait'],['973','Bahrain'],['968','Oman'],['65','Singapore'],['60','Malaysia'],['62','Indonesia'],['63','Philippines'],['81','Japan'],['82','South Korea'],['86','China'],['49','Germany'],['33','France'],['39','Italy'],['34','Spain'],['31','Netherlands'],['32','Belgium'],['41','Switzerland'],['43','Austria'],['46','Sweden'],['47','Norway'],['45','Denmark'],['353','Ireland'],['7','Russia / Kazakhstan'],['55','Brazil'],['52','Mexico'],['27','South Africa'],['234','Nigeria'],['254','Kenya'],['20','Egypt'],['90','Türkiye'],['972','Israel'],['351','Portugal'],['48','Poland'],['30','Greece']];
document.querySelectorAll('[data-country-code]').forEach(select=>{for(const [code,country] of callingCodes){const option=document.createElement('option');option.value=code;option.textContent=`${country} (+${code})`;option.selected=code==='91';select.append(option)}});
function internationalNumber(number,countryCode){const value=String(number||'').trim(),digits=value.replace(/\D/g,'');if(!digits)throw Error('Enter a phone number');return value.startsWith('+')?`+${digits}`:`+${countryCode}${digits}`}
let scheduledMessages=[];
function renderScheduledMessages(messages){scheduledMessages=messages;$('#schedule-text').value=messages.join('\n');notice($('#schedule-notice'),messages.length+' message(s) ready.')}
async function loadScheduledBank(bank){if(bank==='custom'){scheduledMessages=[];$('#schedule-text').value='';notice($('#schedule-notice'),'Write one message per line.');return}notice($('#schedule-notice'),'Loading text file…');try{const d=await api('/ui/message-bank/'+encodeURIComponent(bank)+'/messages');renderScheduledMessages(d.messages)}catch(e){scheduledMessages=[];$('#schedule-text').value='';notice($('#schedule-notice'),e.message,true)}}
async function loadScheduleConfiguration(){try{const d=await api('/ui/message-configuration');if(d.configured){$('#schedule-bank').value=d.bank;$('#schedule-phone').value='+'+d.recipient;$('#schedule-name').value=d.name;$('#schedule-confirmed').checked=true;$('#schedule-interval').value=d.interval_seconds;$('#schedule-loop').value=d.loop?'loop':'once';renderScheduledMessages(d.messages);notice($('#schedule-notice'),'Saved configuration loaded.')}else{await loadScheduledBank($('#schedule-bank').value)}}catch(e){notice($('#schedule-notice'),e.message,true)}}
function updateScheduleStatus(schedule){const configured=schedule.configured,total=schedule.total||0,position=schedule.position||0,looping=schedule.loop&&configured;const progress=looping?`Cycle ${(schedule.cycles_completed||0)+1} · ${position}/${total} sent`:`${position}/${total} messages sent`;$('#schedule-progress').textContent=configured?`${schedule.enabled?'Running':'Stopped'} · ${progress}${schedule.last_error?' · '+schedule.last_error:''}`:'Save your configuration before starting.';$('#schedule-progress').className='notice'+(schedule.last_error?' error':'');$('#schedule-start').disabled=!configured||schedule.enabled||(!looping&&position>=total);$('#schedule-stop').disabled=!schedule.enabled}
function show(logged,csrf){document.body.dataset.csrf=csrf||'';$('#login-view').classList.toggle('hidden',logged);$('#app-view').classList.toggle('hidden',!logged);$('#logout').classList.toggle('hidden',!logged);if(logged){loadStatus();loadScheduleConfiguration()}}
function renderConsole(events){const log=$('#console-log');log.replaceChildren();if(!events||!events.length){const empty=document.createElement('div');empty.className='console-empty';empty.textContent='Waiting for activity…';log.append(empty);return}const formatter=new Intl.DateTimeFormat('en-IN',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:true});for(const event of events){const row=document.createElement('div');row.className='console-line';const stamp=document.createElement('span');stamp.className='console-time';const parsed=new Date(event.at);stamp.textContent=Number.isNaN(parsed.getTime())?'--:--:--':formatter.format(parsed);const message=document.createElement('span');message.className='console-event';message.textContent=event.message||'';if(/fail|error|could not|unable/i.test(message.textContent))message.classList.add('error');else if(/connected|sent|saved|ready|started|restored|backed up/i.test(message.textContent))message.classList.add('success');else if(/disconnect|stop|retry|temporary/i.test(message.textContent))message.classList.add('warning');row.append(stamp,message);log.append(row)}log.scrollTop=log.scrollHeight}
async function loadStatus(){
try{
const d=await api('/ui/status'),connected=d.connected,linked=d.linked,pairing=d.pairing;
$('#connection-status').textContent=d.error||(connected?'WhatsApp connected':linked?'Saved WhatsApp session found · reconnecting automatically':d.qr_code?'Scan this QR code with WhatsApp':d.pairing_code?'Enter this pairing code in WhatsApp':pairing?'Starting pairing…':'Not connected yet. Generate a QR code or pairing code.');
$('#connection-status').className='notice '+(connected?'good':d.error?'error':'');
const help=d.error?'Check the Render logs for the connection error.':connected?'WhatsApp is ready. Configure and save your message queue below.':linked?'A saved WhatsApp session belongs to this account. Wait for it to reconnect; contact the administrator if it is not yours.':pairing?'Waiting for WhatsApp pairing details. The QR will appear here when ready.':'Use the QR with another phone, or enter the WhatsApp number for phone pairing.';
$('#connection-help').textContent=d.storage_warning?`${help} ${d.storage_warning}`:help;
$('#console-card').classList.toggle('hidden',!d.connected);
renderConsole(d.console_events);
$('#pairing-qr').src=d.qr_code||'';
$('#pairing-qr').classList.toggle('hidden',!d.qr_code);
$('#pairing-code').textContent=d.pairing_code||'';
$('#pairing-code').classList.toggle('hidden',!d.pairing_code);
$('#pair-code-form').classList.toggle('hidden',linked);
$('#start-qr').classList.toggle('hidden',linked);
$('#start-qr').disabled=pairing;
$('#pair-code-form').querySelector('button').disabled=pairing;
$('#queue-card').classList.toggle('hidden',!connected);
updateScheduleStatus(d.schedule)
}catch(e){notice($('#connection-status'),e.message,true)}
}
$('#login-form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);try{const d=await api('/ui/login',{username:f.get('username'),password:f.get('password')});e.target.reset();show(true,d.csrf)}catch(x){notice($('#login-notice'),x.message,true)}};
$('#show-signup').onclick=()=>{$('#signup-form').classList.toggle('hidden');notice($('#login-notice'),'')};
$('#signup-form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);try{const d=await api('/ui/signup',{username:f.get('username'),password:f.get('password')});e.target.reset();show(true,d.csrf)}catch(x){notice($('#login-notice'),x.message,true)}};
$('#logout').onclick=async()=>{try{const d=await api('/ui/logout',{});show(false,d.csrf)}catch(e){notice($('#login-notice'),e.message,true)}};
$('#schedule-bank').onchange=e=>loadScheduledBank(e.target.value);
$('#schedule-text').oninput=()=>{scheduledMessages=$('#schedule-text').value.split(/\r?\n/).map(line=>line.trim()).filter(Boolean);notice($('#schedule-notice'),scheduledMessages.length+' message(s) entered.')};
$('#schedule-form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),phone=internationalNumber(f.get('to'),f.get('country_code')),name=String(f.get('name')||'').trim();scheduledMessages=$('#schedule-text').value.split(/\r?\n/).map(line=>line.trim()).filter(Boolean);if(!scheduledMessages.length){notice($('#schedule-notice'),'Enter at least one message, one per line.',true);return}try{await api('/ui/contacts',{to:phone,name,confirmed:f.get('confirmed')==='on'});const d=await api('/ui/message-configuration',{bank:$('#schedule-bank').value,to:phone,name,interval_seconds:Number($('#schedule-interval').value),loop:$('#schedule-loop').value==='loop',messages:scheduledMessages});notice($('#schedule-notice'),'Configuration saved · '+d.total+' messages.');await loadStatus()}catch(x){notice($('#schedule-notice'),x.message,true)}};
$('#schedule-start').onclick=async()=>{try{await api('/ui/message-configuration/start',{});await loadStatus()}catch(e){notice($('#schedule-progress'),e.message,true)}};
$('#schedule-stop').onclick=async()=>{try{await api('/ui/message-configuration/stop',{});await loadStatus()}catch(e){notice($('#schedule-progress'),e.message,true)}};
$('#pair-code-form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),button=e.submitter;button.disabled=true;try{const d=await api('/ui/pair-code',{phone:internationalNumber(f.get('phone'),f.get('country_code'))});$('#pairing-code').textContent=d.pairing_code;$('#pairing-code').classList.remove('hidden');notice($('#pair-code-notice'),'Enter this code in WhatsApp on the phone you are linking.');await loadStatus()}catch(x){notice($('#pair-code-notice'),x.message,true)}finally{button.disabled=false}};
$('#start-qr').onclick=async()=>{const button=$('#start-qr');button.disabled=true;try{await api('/ui/pair-qr',{});await loadStatus()}catch(e){notice($('#connection-status'),e.message,true)}finally{button.disabled=false}};
(async()=>{try{const d=await api('/ui/state');show(true,d.csrf)}catch{show(false,'')}})();
setInterval(()=>{if(!$('#app-view').classList.contains('hidden'))loadStatus()},5000);
</script></body></html>"""


@dataclass(frozen=True)
class Settings:
    mongo_uri: str
    mongo_db_name: str
    neonize_db_path: str
    api_token: str

    @classmethod
    def from_env(cls) -> Settings:
        names = {
            "MONGO_URI": os.getenv("MONGO_URI", "mongodb://localhost:27017"),
            "MONGO_DB_NAME": os.getenv("MONGO_DB_NAME", "whatsapp_convo"),
            "NEONIZE_DB_PATH": os.getenv("NEONIZE_DB_PATH", "neonize.db"),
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
            neonize_db_path=names["NEONIZE_DB_PATH"],
            api_token=names["API_TOKEN"],
        )


@dataclass
class WhatsAppRuntime:
    user_id: str
    client: Any
    session_path: str | None = None
    storage_warning: str | None = None
    session_backup_error: str | None = None
    qr_code: str | None = None
    pairing_code: str | None = None
    connect_task: Any | None = None
    last_connect_attempt: float = 0
    connected: bool = False
    connection_error: str | None = None
    started_monotonic: float = 0
    messages_sent: int = 0
    console_events: list[dict[str, str]] = field(default_factory=list)
    scheduler_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    session_lock: asyncio.Lock = field(default_factory=asyncio.Lock)


def normalize_phone(value: str) -> str:
    if not PHONE_PATTERN.fullmatch(value):
        raise ValueError("Phone number must be in international format")
    return value.lstrip("+")


def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    password_salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=password_salt,
        n=2**14,
        r=8,
        p=1,
        dklen=32,
    )
    return password_salt.hex(), digest.hex()


def verify_password(password: str, salt_hex: str, expected_hex: str) -> bool:
    salt = bytes.fromhex(salt_hex)
    _, actual_hex = hash_password(password, salt)
    return hmac.compare_digest(actual_hex, expected_hex)


async def is_whatsapp_logged_in(client: Any) -> bool:
    result = client.is_logged_in
    if inspect.isawaitable(result):
        result = await result
    return bool(result)


def parse_message_bank(message_bank: str) -> list[str]:
    messages = [
        re.sub(r"^\d{1,3}(?:\s*[.)\]:-]|\s+)\s*", "", line.strip()).strip()
        for line in message_bank.replace("\r\n", "\n").splitlines()
        if line.strip()
    ]
    messages = [message for message in messages if message]
    if not messages:
        raise ValueError("Selected message bank is empty")
    if len(messages) > MAX_SCHEDULED_MESSAGES:
        raise ValueError(
            f"Message bank cannot contain more than {MAX_SCHEDULED_MESSAGES} messages"
        )
    if any(len(message) > MAX_MESSAGE_LENGTH for message in messages):
        raise ValueError("Each message must be 4096 characters or fewer")
    return messages


def create_app(
    *,
    settings: Settings | None = None,
    database: Any | None = None,
    neonize_client: Any | None = None,
    neonize_client_factory: Callable[[str], Any] | None = None,
    message_bank_loader: Callable[[str], Awaitable[str]] | None = None,
    session_store: Any | None = None,
) -> FastAPI:
    def record_runtime_event(runtime: WhatsAppRuntime, message: str) -> None:
        runtime.console_events.append(
            {
                "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "message": message,
            }
        )
        del runtime.console_events[:-50]

    def restore_session_from_mongo(user_id: str, session_path: Path) -> bool:
        bucket = application.state.session_bucket
        if bucket is None:
            return False
        filename = f"{user_id}.db"
        latest = list(
            bucket.find({"filename": filename})
            .sort("uploadDate", -1)
            .limit(1)
        )
        if not latest:
            return False
        temporary_path = session_path.with_name(
            f"{session_path.name}.{uuid.uuid4().hex}.restore"
        )
        try:
            with bucket.open_download_stream(latest[0]._id) as download:
                with temporary_path.open("wb") as target:
                    shutil.copyfileobj(download, target)
            if temporary_path.stat().st_size == 0:
                raise OSError("MongoDB session backup is empty")
            temporary_path.chmod(0o600)
            os.replace(temporary_path, session_path)
        finally:
            temporary_path.unlink(missing_ok=True)
        LOGGER.info("Restored WhatsApp session for user %s from MongoDB", user_id)
        return True

    def backup_session_to_mongo(runtime: WhatsAppRuntime) -> None:
        bucket = application.state.session_bucket
        if bucket is None or runtime.session_path is None:
            return
        session_path = Path(runtime.session_path)
        if not session_path.is_file() or session_path.stat().st_size == 0:
            return
        with tempfile.TemporaryDirectory(prefix="neonize-backup-") as directory:
            snapshot_path = Path(directory) / "session.db"
            source = sqlite3.connect(str(session_path), timeout=10)
            snapshot = sqlite3.connect(str(snapshot_path), timeout=10)
            try:
                source.backup(snapshot)
            finally:
                snapshot.close()
                source.close()
            filename = f"{runtime.user_id}.db"
            with snapshot_path.open("rb") as snapshot_file:
                with bucket.open_upload_stream(
                    filename, metadata={"user_id": runtime.user_id}
                ) as upload:
                    shutil.copyfileobj(snapshot_file, upload)
                    uploaded_id = upload._id
        for previous in bucket.find({"filename": filename}):
            if previous._id != uploaded_id:
                bucket.delete(previous._id)
        LOGGER.info("Backed up WhatsApp session for user %s to MongoDB", runtime.user_id)

    async def persist_runtime_session(runtime: WhatsAppRuntime) -> None:
        if application.state.session_bucket is None or runtime.session_path is None:
            return
        async with runtime.session_lock:
            backup_task = asyncio.create_task(
                asyncio.to_thread(backup_session_to_mongo, runtime)
            )
            try:
                await asyncio.shield(backup_task)
                runtime.session_backup_error = None
            except asyncio.CancelledError:
                await backup_task
                raise
            except Exception:
                runtime.session_backup_error = (
                    "MongoDB could not back up this WhatsApp session. Check the "
                    "Render logs; pairing may be needed again after a restart."
                )
                LOGGER.exception(
                    "Could not back up WhatsApp session for user %s",
                    runtime.user_id,
                )

    async def session_backup_worker(application: FastAPI) -> None:
        while True:
            for runtime in list(application.state.runtimes.values()):
                await persist_runtime_session(runtime)
            await asyncio.sleep(60)

    async def runtime_for(user_id: str) -> WhatsAppRuntime:
        async with application.state.runtime_lock:
            existing = application.state.runtimes.get(user_id)
            if existing is not None:
                return existing
            if neonize_client is not None and not application.state.runtimes:
                client = neonize_client
                storage_warning = None
            else:
                configured_path = Path(application.state.settings.neonize_db_path)
                session_directory = configured_path.parent / (
                    f"{configured_path.stem}-sessions"
                )
                storage_warning = None
                try:
                    session_directory.mkdir(parents=True, exist_ok=True)
                    session_directory.chmod(0o700)
                except OSError:
                    session_directory = (
                        Path(tempfile.gettempdir()) / "prince-neonize-sessions"
                    )
                    try:
                        session_directory.mkdir(parents=True, exist_ok=True)
                        session_directory.chmod(0o700)
                    except OSError:
                        LOGGER.exception(
                            "Cannot prepare temporary Neonize session storage at %s",
                            session_directory,
                        )
                        raise HTTPException(
                            status_code=503,
                            detail="WhatsApp session storage is unavailable.",
                        ) from None
                    storage_warning = (
                        "Temporary session storage is being used because the "
                        "configured path is not writable. WhatsApp may need to be "
                        "paired again after a restart, spin-down, or redeploy."
                    )
                    LOGGER.warning(
                        "Using temporary Neonize session storage at %s because %s is not writable",
                        session_directory,
                        configured_path.parent,
                    )
                else:
                    temporary_root = Path(tempfile.gettempdir()).resolve()
                    try:
                        session_directory.resolve().relative_to(temporary_root)
                    except ValueError:
                        pass
                    else:
                        storage_warning = (
                            "Temporary local session storage is in use."
                        )
                session_path = str(session_directory / f"{user_id}.db")
                session_file = Path(session_path)
                try:
                    if not session_file.is_file() or session_file.stat().st_size == 0:
                        await asyncio.to_thread(
                            restore_session_from_mongo, user_id, session_file
                        )
                except Exception as error:
                    LOGGER.exception(
                        "Could not restore WhatsApp session for user %s",
                        user_id,
                    )
                    raise HTTPException(
                        status_code=503,
                        detail="Could not restore your WhatsApp session from MongoDB.",
                    ) from error
                if neonize_client_factory is not None:
                    client = neonize_client_factory(session_path)
                else:
                    from neonize.aioze.client import NewAClient

                    client = NewAClient(session_path)
            runtime = WhatsAppRuntime(
                user_id=user_id,
                client=client,
                session_path=session_path if neonize_client is None else None,
                storage_warning=storage_warning,
                started_monotonic=time.monotonic(),
            )
            if storage_warning and application.state.session_bucket is not None:
                runtime.storage_warning = (
                    "Render is using temporary local storage; linked WhatsApp "
                    "sessions are backed up in MongoDB."
                )
            from neonize.aioze.events import (
                ConnectedEv,
                DisconnectedEv,
                LoggedOutEv,
                StreamReplacedEv,
            )

            async def save_qr(_client: Any, qr_data: bytes) -> None:
                import segno

                image = io.BytesIO()
                segno.make_qr(qr_data).save(image, kind="png", scale=5)
                encoded = base64.b64encode(image.getvalue()).decode("ascii")
                runtime.qr_code = f"data:image/png;base64,{encoded}"
                runtime.pairing_code = None
                record_runtime_event(runtime, "Pairing QR code is ready")

            async def update_pairing_code(
                _client: Any, _code: str, connected: bool
            ) -> None:
                if connected:
                    runtime.pairing_code = None

            async def on_connected(_client: Any, _event: Any) -> None:
                runtime.connected = True
                runtime.connection_error = None
                record_runtime_event(runtime, "WhatsApp connected")
                asyncio.create_task(persist_runtime_session(runtime))

            async def on_disconnected(_client: Any, _event: Any) -> None:
                runtime.connected = False
                record_runtime_event(runtime, "WhatsApp disconnected")

            client.qr(save_qr)
            client.paircode(update_pairing_code)
            client.event(ConnectedEv)(on_connected)
            client.event(DisconnectedEv)(on_disconnected)
            client.event(StreamReplacedEv)(on_disconnected)
            client.event(LoggedOutEv)(on_disconnected)
            application.state.runtimes[user_id] = runtime
            if await is_whatsapp_logged_in(client):
                await connect_whatsapp(runtime)
            return runtime

    async def connect_whatsapp(runtime: WhatsAppRuntime) -> None:
        task = runtime.connect_task
        if task is None or task.done():
            now = time.monotonic()
            if now - runtime.last_connect_attempt < 15:
                return
            runtime.connection_error = None
            runtime.last_connect_attempt = now
            try:
                record_runtime_event(runtime, "Connecting to WhatsApp")
                runtime.connect_task = await runtime.client.connect()
            except NeonizeError:
                LOGGER.exception(
                    "Could not start WhatsApp connection for user %s",
                    runtime.user_id,
                )
                runtime.connection_error = "WhatsApp connection failed"
                record_runtime_event(runtime, "WhatsApp connection failed")

    async def deliver_message(
        application: FastAPI, runtime: WhatsAppRuntime, recipient: str, message: str
    ) -> Any:
        contact_id = f"{runtime.user_id}:{recipient}"
        contact = application.state.database["contacts"].find_one(
            {"_id": contact_id, "user_id": runtime.user_id, "opted_in": True}
        )
        if not contact:
            raise HTTPException(status_code=403, detail="Recipient has not opted in")
        name = contact.get("name", "").strip()
        personalized_message = (
            f"{name},\n\n{message.strip()}" if name else message.strip()
        )
        if len(personalized_message) > MAX_MESSAGE_LENGTH:
            raise HTTPException(
                status_code=422,
                detail="Personalized message must be 4096 characters or fewer",
            )
        client = runtime.client
        if (
            not runtime.connected
            or not await is_whatsapp_logged_in(client)
        ):
            raise HTTPException(status_code=503, detail="WhatsApp is not connected")
        try:
            result = await client.send_message(recipient, personalized_message)
        except NeonizeError:
            raise HTTPException(
                status_code=502, detail="Neonize could not send the message"
            ) from None
        runtime.messages_sent += 1
        record_runtime_event(runtime, "Message sent successfully")
        return result

    async def scheduled_sender(application: FastAPI) -> None:
        configurations = application.state.database["message_configurations"]
        while True:
            async with application.state.scheduler_lock:
                configs = list(configurations.find({"enabled": True}))
                for config in configs:
                    user_id = config.get("user_id")
                    if not isinstance(user_id, str):
                        continue
                    try:
                        runtime = await runtime_for(user_id)
                    except HTTPException as error:
                        record_runtime_event(
                            runtime, f"Queue paused: {error.detail}"
                        )
                        configurations.update_one(
                            {"_id": config["_id"], "user_id": user_id},
                            {
                                "$set": {
                                    "enabled": False,
                                    "last_error": error.detail,
                                }
                            },
                        )
                        continue
                    async with runtime.scheduler_lock:
                        if (
                            not runtime.connected
                            or not await is_whatsapp_logged_in(runtime.client)
                            or config.get("next_index", 0)
                            >= len(config.get("messages", []))
                        ):
                            continue
                        now = datetime.now(timezone.utc)
                        next_send_at = config.get("next_send_at") or now
                        if next_send_at.tzinfo is None:
                            next_send_at = next_send_at.replace(tzinfo=timezone.utc)
                        if next_send_at > now:
                            continue
                        try:
                            await deliver_message(
                                application,
                                runtime,
                                config["recipient"],
                                config["messages"][config["next_index"]],
                            )
                        except HTTPException as error:
                            configurations.update_one(
                                {"_id": config["_id"], "user_id": user_id},
                                {
                                    "$set": {
                                        "enabled": False,
                                        "last_error": error.detail,
                                    }
                                },
                            )
                        else:
                            next_index = config["next_index"] + 1
                            completed = next_index >= len(config["messages"])
                            looping = bool(config.get("loop"))
                            cycles_completed = config.get("cycles_completed", 0)
                            if completed and looping:
                                next_index = 0
                                cycles_completed += 1
                            finished = completed and not looping
                            configurations.update_one(
                                {"_id": config["_id"], "user_id": user_id},
                                {
                                    "$set": {
                                        "next_index": next_index,
                                        "cycles_completed": cycles_completed,
                                        "enabled": not finished,
                                        "next_send_at": (
                                            None
                                            if finished
                                            else now
                                            + timedelta(
                                                seconds=config["interval_seconds"]
                                            )
                                        ),
                                    },
                                    "$unset": {"last_error": ""},
                                },
                            )
            await asyncio.sleep(1)

    def schedule_status(user_id: str) -> dict[str, Any]:
        config = application.state.database["message_configurations"].find_one(
            {"_id": f"active:{user_id}", "user_id": user_id}
        )
        if not config:
            return {"configured": False, "enabled": False, "position": 0, "total": 0}
        return {
            "configured": True,
            "enabled": bool(config.get("enabled")),
            "loop": bool(config.get("loop")),
            "cycles_completed": config.get("cycles_completed", 0),
            "position": min(config.get("next_index", 0), len(config.get("messages", []))),
            "total": len(config.get("messages", [])),
            "interval_seconds": config.get("interval_seconds"),
            "last_error": config.get("last_error"),
        }

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.settings = settings or Settings.from_env()
        application.state.database = database
        application.state.mongo_client = None
        if application.state.database is None:
            client = MongoClient(application.state.settings.mongo_uri, tz_aware=True)
            client.admin.command("ping")
            application.state.mongo_client = client
            application.state.database = client[application.state.settings.mongo_db_name]
        if session_store is not None:
            application.state.session_bucket = session_store
        elif hasattr(application.state.database, "client"):
            application.state.session_bucket = GridFSBucket(
                application.state.database, bucket_name="neonize_sessions"
            )
        else:
            application.state.session_bucket = None
        application.state.database["users"].create_index("username", unique=True)
        application.state.database["contacts"].create_index(
            [("user_id", 1), ("phone", 1)]
        )
        application.state.database["message_configurations"].create_index(
            [("user_id", 1), ("enabled", 1)]
        )
        application.state.runtimes = {}
        application.state.runtime_lock = asyncio.Lock()
        application.state.scheduler_lock = asyncio.Lock()
        application.state.scheduler_task = None
        application.state.session_backup_task = None
        try:
            application.state.scheduler_task = asyncio.create_task(
                scheduled_sender(application)
            )
            application.state.session_backup_task = asyncio.create_task(
                session_backup_worker(application)
            )
            yield
        finally:
            backup_task = application.state.session_backup_task
            if backup_task is not None:
                backup_task.cancel()
                try:
                    await backup_task
                except asyncio.CancelledError:
                    pass
            scheduler_task = application.state.scheduler_task
            if scheduler_task is not None:
                scheduler_task.cancel()
                try:
                    await scheduler_task
                except asyncio.CancelledError:
                    pass
            for runtime in application.state.runtimes.values():
                try:
                    if runtime.connect_task is not None:
                        await runtime.client.disconnect()
                        await runtime.connect_task
                except NeonizeError:
                    LOGGER.exception("Neonize connection stopped with an error")
                finally:
                    await persist_runtime_session(runtime)
            if application.state.mongo_client is not None:
                application.state.mongo_client.close()

    application = FastAPI(
        title="Prince Malhotra WhatsApp Control Center",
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
        user_id = request.session.get("user_id")
        if not isinstance(user_id, str):
            raise HTTPException(status_code=401, detail="Sign in required")
        token = request.session.get("csrf")
        if not isinstance(token, str):
            raise HTTPException(status_code=401, detail="Sign in required")
        return token

    def current_user_id(request: Request) -> str:
        require_dashboard_session(request)
        user_id = request.session.get("user_id")
        if not isinstance(user_id, str):
            raise HTTPException(status_code=401, detail="Sign in required")
        return user_id

    def establish_session(request: Request, user_id: str) -> str:
        csrf = secrets.token_urlsafe(32)
        request.session.clear()
        request.session.update({"user_id": user_id, "csrf": csrf})
        return csrf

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

    @application.post("/ui/signup")
    async def signup(request: Request) -> dict[str, str]:
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON") from None
        username = payload.get("username") if isinstance(payload, dict) else None
        password = payload.get("password") if isinstance(payload, dict) else None
        if not isinstance(username, str) or not USERNAME_PATTERN.fullmatch(username):
            raise HTTPException(
                status_code=422,
                detail="Username must be 3–32 letters, numbers, dots, dashes, or underscores",
            )
        if not isinstance(password, str) or not 12 <= len(password) <= 256:
            raise HTTPException(
                status_code=422, detail="Password must contain 12–256 characters"
            )
        salt, password_hash = hash_password(password)
        user_id = uuid.uuid4().hex
        try:
            application.state.database["users"].insert_one(
                {
                    "_id": user_id,
                    "username": username.lower(),
                    "password_salt": salt,
                    "password_hash": password_hash,
                    "created_at": datetime.now(timezone.utc),
                }
            )
        except DuplicateKeyError:
            raise HTTPException(
                status_code=409, detail="That username is already in use"
            ) from None
        return {"csrf": establish_session(request, user_id)}

    @application.post("/ui/login")
    async def login(request: Request) -> dict[str, str]:
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON") from None
        username = payload.get("username") if isinstance(payload, dict) else None
        password = payload.get("password") if isinstance(payload, dict) else None
        user = (
            application.state.database["users"].find_one(
                {"username": username.strip().lower()}
            )
            if isinstance(username, str)
            else None
        )
        if (
            not user
            or not isinstance(password, str)
            or not verify_password(
                password, user["password_salt"], user["password_hash"]
            )
        ):
            raise HTTPException(status_code=401, detail="Invalid username or password")
        return {"csrf": establish_session(request, user["_id"])}

    @application.post("/ui/logout")
    async def logout(request: Request) -> dict[str, str]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        request.session.clear()
        return {"csrf": ""}

    @application.get("/ui/state")
    def dashboard_state(request: Request) -> dict[str, Any]:
        csrf = require_dashboard_session(request)
        user = application.state.database["users"].find_one(
            {"_id": current_user_id(request)}
        )
        return {"csrf": csrf, "username": user["username"]}

    @application.get("/ui/groups")
    async def joined_groups(request: Request) -> dict[str, Any]:
        runtime = await runtime_for(current_user_id(request))
        client = runtime.client
        if not runtime.connected or not await is_whatsapp_logged_in(client):
            raise HTTPException(status_code=503, detail="WhatsApp is not connected")
        try:
            joined = await client.get_joined_groups()
        except NeonizeError:
            LOGGER.exception("Neonize could not list joined groups")
            raise HTTPException(
                status_code=502, detail="Could not load WhatsApp groups"
            ) from None
        return {
            "groups": [
                {
                    "name": group.GroupName,
                    "jid": f"{group.JID.User}@{group.JID.Server}",
                }
                for group in joined
                if group.JID.Server == "g.us"
            ]
        }

    @application.get("/ui/message-bank/{bank_name}")
    async def get_message_bank(bank_name: str, request: Request) -> dict[str, str]:
        require_dashboard_session(request)
        url = MESSAGE_BANK_URLS.get(bank_name)
        if url is None:
            raise HTTPException(status_code=404, detail="Message bank not found")
        try:
            if message_bank_loader is not None:
                message = await message_bank_loader(bank_name)
            else:
                async with httpx.AsyncClient(timeout=8.0, follow_redirects=False) as client:
                    response = await client.get(url)
                response.raise_for_status()
                if len(response.content) > MAX_MESSAGE_BANK_BYTES:
                    raise HTTPException(status_code=502, detail="Message bank is too large")
                message = response.text
        except httpx.HTTPError:
            LOGGER.exception("Could not fetch message bank %s", bank_name)
            raise HTTPException(status_code=502, detail="Could not load selected message bank") from None
        if not isinstance(message, str) or not message.strip():
            raise HTTPException(status_code=502, detail="Selected message bank is empty")
        if len(message) > MAX_MESSAGE_LENGTH:
            raise HTTPException(status_code=502, detail="Selected message is too long")
        return {"bank": bank_name, "message": message.strip()}

    @application.get("/ui/message-bank/{bank_name}/messages")
    async def get_message_bank_messages(
        bank_name: str, request: Request
    ) -> dict[str, Any]:
        require_dashboard_session(request)
        url = MESSAGE_BANK_URLS.get(bank_name)
        if url is None:
            raise HTTPException(status_code=404, detail="Message bank not found")
        try:
            if message_bank_loader is not None:
                message_bank = await message_bank_loader(bank_name)
            else:
                async with httpx.AsyncClient(
                    timeout=8.0, follow_redirects=False
                ) as client:
                    response = await client.get(url)
                response.raise_for_status()
                if len(response.content) > MAX_MESSAGE_BANK_BYTES:
                    raise HTTPException(
                        status_code=502, detail="Message bank is too large"
                    )
                message_bank = response.text
        except httpx.HTTPError:
            LOGGER.exception("Could not fetch message bank %s", bank_name)
            raise HTTPException(
                status_code=502, detail="Could not load selected message bank"
            ) from None
        if not isinstance(message_bank, str):
            raise HTTPException(status_code=502, detail="Invalid message bank")
        if len(message_bank.encode("utf-8")) > MAX_MESSAGE_BANK_BYTES:
            raise HTTPException(status_code=502, detail="Message bank is too large")
        try:
            messages = parse_message_bank(message_bank)
        except ValueError as error:
            raise HTTPException(status_code=502, detail=str(error)) from None
        return {"bank": bank_name, "messages": messages}

    @application.get("/ui/message-configuration")
    def get_message_configuration(request: Request) -> dict[str, Any]:
        user_id = current_user_id(request)
        config = application.state.database["message_configurations"].find_one(
            {"_id": f"active:{user_id}", "user_id": user_id}
        )
        if config is None:
            return {"configured": False}
        return {
            "configured": True,
            "bank": config["bank"],
            "recipient": config["recipient"],
            "name": config.get("recipient_name", ""),
            "interval_seconds": config["interval_seconds"],
            "messages": config["messages"],
            "next_index": config["next_index"],
            "enabled": config["enabled"],
            "loop": bool(config.get("loop")),
            "cycles_completed": config.get("cycles_completed", 0),
            "last_error": config.get("last_error"),
        }

    @application.post("/ui/message-configuration")
    async def save_message_configuration(request: Request) -> dict[str, Any]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        user_id = current_user_id(request)
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON") from None
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="Invalid configuration")
        bank = payload.get("bank")
        if not isinstance(bank, str) or (
            bank not in MESSAGE_BANK_URLS and bank != "custom"
        ):
            raise HTTPException(status_code=422, detail="Select a valid message bank")
        try:
            recipient = normalize_phone(payload.get("to", ""))
        except (ValueError, TypeError) as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        raw_messages = payload.get("messages")
        if (
            not isinstance(raw_messages, list)
            or not raw_messages
            or len(raw_messages) > MAX_SCHEDULED_MESSAGES
            or any(
                not isinstance(message, str)
                or not message.strip()
                or len(message.strip()) > MAX_MESSAGE_LENGTH
                for message in raw_messages
            )
        ):
            raise HTTPException(status_code=422, detail="Invalid scheduled messages")
        interval = payload.get("interval_seconds")
        if (
            isinstance(interval, bool)
            or not isinstance(interval, int)
            or not 1 <= interval <= MAX_SCHEDULE_INTERVAL_SECONDS
        ):
            raise HTTPException(
                status_code=422,
                detail="Interval must be between 1 and 86400 seconds",
            )
        loop = payload.get("loop", False)
        if not isinstance(loop, bool):
            raise HTTPException(status_code=422, detail="Loop must be true or false")
        name = payload.get("name")
        if (
            not isinstance(name, str)
            or not name.strip()
            or len(name.strip()) > 80
            or any(ord(character) < 32 or ord(character) == 127 for character in name)
        ):
            raise HTTPException(status_code=422, detail="Enter a valid recipient name")
        contact_id = f"{user_id}:{recipient}"
        contact = application.state.database["contacts"].find_one(
            {"_id": contact_id, "user_id": user_id, "opted_in": True}
        )
        if not contact:
            raise HTTPException(status_code=403, detail="Recipient has not opted in")
        async with application.state.scheduler_lock:
            application.state.database["message_configurations"].update_one(
                {"_id": f"active:{user_id}", "user_id": user_id},
                {
                    "$set": {
                        "user_id": user_id,
                        "bank": bank,
                        "recipient": recipient,
                        "recipient_name": name.strip(),
                        "messages": [message.strip() for message in raw_messages],
                        "interval_seconds": interval,
                        "loop": loop,
                        "next_index": 0,
                        "cycles_completed": 0,
                        "enabled": False,
                        "next_send_at": None,
                    },
                    "$unset": {"last_error": ""},
                },
                upsert=True,
            )
        return {"status": "saved", "total": len(raw_messages), "loop": loop}

    @application.post("/ui/message-configuration/start")
    async def start_scheduled_messages(request: Request) -> dict[str, Any]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        user_id = current_user_id(request)
        runtime = await runtime_for(user_id)
        if not runtime.connected or not await is_whatsapp_logged_in(runtime.client):
            raise HTTPException(status_code=503, detail="Connect WhatsApp before starting")
        async with application.state.scheduler_lock:
            configurations = application.state.database["message_configurations"]
            config = configurations.find_one(
                {"_id": f"active:{user_id}", "user_id": user_id}
            )
            if config is None:
                raise HTTPException(
                    status_code=409, detail="Save a message configuration first"
                )
            if config["next_index"] >= len(config["messages"]) and not config.get("loop"):
                raise HTTPException(
                    status_code=409,
                    detail="Message queue is complete; save the configuration again",
                )
            if config.get("enabled"):
                return {"status": "started"}
            if not application.state.database["contacts"].find_one(
                {
                    "_id": f"{user_id}:{config['recipient']}",
                    "user_id": user_id,
                    "opted_in": True,
                }
            ):
                raise HTTPException(status_code=403, detail="Recipient has not opted in")
            configurations.update_one(
                {"_id": f"active:{user_id}", "user_id": user_id},
                {
                    "$set": {
                        "enabled": True,
                        "next_send_at": datetime.now(timezone.utc),
                    },
                    "$unset": {"last_error": ""},
                },
            )
        return {"status": "started"}

    @application.post("/ui/message-configuration/stop")
    async def stop_scheduled_messages(request: Request) -> dict[str, str]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        async with application.state.scheduler_lock:
            result = application.state.database["message_configurations"].update_one(
                {
                    "_id": f"active:{current_user_id(request)}",
                    "user_id": current_user_id(request),
                },
                {"$set": {"enabled": False}},
            )
            if not result.matched_count:
                raise HTTPException(
                    status_code=404, detail="No message configuration is saved"
                )
        return {"status": "stopped"}

    @application.get("/ui/status")
    async def whatsapp_status(request: Request) -> dict[str, Any]:
        user_id = current_user_id(request)
        runtime = await runtime_for(user_id)
        client = runtime.client
        linked = await is_whatsapp_logged_in(client)
        connect_task = runtime.connect_task
        if connect_task is not None and connect_task.done():
            try:
                connect_task.result()
            except NeonizeError:
                LOGGER.exception("Neonize connection failed for user %s", user_id)
                runtime.connection_error = "WhatsApp connection failed"
            runtime.connect_task = None
        if linked and not runtime.connected:
            await connect_whatsapp(runtime)
        connected = linked and runtime.connected
        connect_task = runtime.connect_task
        pairing = not linked and (
            runtime.qr_code is not None
            or runtime.pairing_code is not None
            or connect_task is not None and not connect_task.done()
        )
        return {
            "connected": connected,
            "linked": linked,
            "pairing": pairing,
            "qr_code": None if linked else runtime.qr_code,
            "pairing_code": None if linked else runtime.pairing_code,
            "error": runtime.connection_error,
            "storage_warning": (
                runtime.session_backup_error or runtime.storage_warning
            ),
            "uptime_seconds": int(
                time.monotonic() - runtime.started_monotonic
            ),
            "messages_sent": runtime.messages_sent,
            "console_events": runtime.console_events,
            "schedule": schedule_status(user_id),
        }

    @application.post("/ui/pair-qr")
    async def start_qr_pairing(request: Request) -> dict[str, str]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        runtime = await runtime_for(current_user_id(request))
        if await is_whatsapp_logged_in(runtime.client):
            raise HTTPException(status_code=409, detail="Your account already has a saved WhatsApp session")
        connect_task = runtime.connect_task
        if connect_task is not None and not connect_task.done():
            raise HTTPException(status_code=409, detail="A pairing session is already in progress")
        await connect_whatsapp(runtime)
        return {"status": "started"}

    @application.post("/ui/pair-code")
    async def request_pairing_code(request: Request) -> dict[str, str]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON") from None
        phone_value = payload.get("phone") if isinstance(payload, dict) else None
        if not isinstance(phone_value, str):
            raise HTTPException(status_code=422, detail="Phone number is required")
        try:
            phone = normalize_phone(phone_value)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        runtime = await runtime_for(current_user_id(request))
        client = runtime.client
        connect_task = runtime.connect_task
        if await is_whatsapp_logged_in(client):
            raise HTTPException(
                status_code=409, detail="Your account already has a saved WhatsApp session"
            )
        if connect_task is not None and not connect_task.done():
            raise HTTPException(status_code=409, detail="A pairing session is already in progress")
        try:
            code = await client.PairPhone(phone, True)
        except NeonizeError:
            LOGGER.exception("Neonize could not create a phone pairing code")
            raise HTTPException(
                status_code=502, detail="Neonize could not create a pairing code"
            ) from None
        runtime.pairing_code = code
        await connect_whatsapp(runtime)
        return {"pairing_code": code}

    @application.post("/ui/contacts")
    async def save_contact(request: Request) -> dict[str, str]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        user_id = current_user_id(request)
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON") from None
        if not isinstance(payload, dict) or payload.get("confirmed") is not True:
            raise HTTPException(status_code=422, detail="Confirm the contact's explicit opt-in")
        recipient_value = payload.get("to")
        name = payload.get("name", "")
        if not isinstance(recipient_value, str):
            raise HTTPException(status_code=422, detail="Phone number is required")
        if (
            not isinstance(name, str)
            or bool(name) and not name.strip()
            or len(name.strip()) > 80
            or any(ord(character) < 32 or ord(character) == 127 for character in name)
        ):
            raise HTTPException(
                status_code=422,
                detail="Name must contain 1 to 80 printable characters",
            )
        try:
            recipient = normalize_phone(recipient_value)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        now = datetime.now(timezone.utc)
        contact_id = f"{user_id}:{recipient}"
        application.state.database["contacts"].update_one(
            {"_id": contact_id, "user_id": user_id},
            {
                "$set": {
                    "user_id": user_id,
                    "phone": recipient,
                    "opted_in": True,
                    "name": name.strip(),
                    "consent_note": "Explicit opt-in confirmed in dashboard",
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
        user_id = current_user_id(request)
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
            {
                "_id": f"{user_id}:{recipient}",
                "user_id": user_id,
                "opted_in": True,
            },
            {"$set": {"opted_in": False, "opted_out_at": now, "updated_at": now}},
        )
        if not result.matched_count:
            raise HTTPException(status_code=404, detail="Opted-in contact not found")
        return {"status": "opted_out"}

    @application.post("/ui/messages/send")
    async def send_message(request: Request) -> dict[str, Any]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        user_id = current_user_id(request)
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
        message = payload.get("message")
        if not isinstance(message, str) or not message.strip():
            raise HTTPException(status_code=422, detail="Message text is required")
        if len(message) > MAX_MESSAGE_LENGTH:
            raise HTTPException(status_code=422, detail="Message must be 4096 characters or fewer")
        runtime = await runtime_for(user_id)
        result = await deliver_message(application, runtime, recipient, message)
        message_id = getattr(result, "ID", None)
        return {"status": "sent", "message_id": message_id}

    return application


app = create_app()
