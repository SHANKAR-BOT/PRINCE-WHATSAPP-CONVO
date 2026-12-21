from __future__ import annotations

import asyncio
import base64
import hmac
import httpx
import io
import logging
import os
import re
import secrets
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from neonize.exc import NeonizeError
from pymongo import MongoClient
from starlette.middleware.sessions import SessionMiddleware

PHONE_PATTERN = re.compile(r"^\+?[1-9]\d{7,14}$")
MAX_MESSAGE_LENGTH = 4096
MAX_MESSAGE_BANK_BYTES = 16 * 1024
MAX_SCHEDULED_MESSAGES = 100
MAX_SCHEDULE_INTERVAL_SECONDS = 24 * 60 * 60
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
.console{height:250px;overflow:auto;background:#050b08;border:1px solid #20352a;border-radius:13px;padding:14px;font:12px/1.7 ui-monospace,SFMono-Regular,Consolas,monospace}.console-line{display:grid;grid-template-columns:90px 1fr;gap:10px;color:#b5c8bb}.console-time{color:#648b73}.console-empty{color:var(--muted)}.queue-preview{max-height:180px;overflow:auto;padding-left:28px;white-space:pre-wrap;color:var(--muted);font-size:12px}.queue-preview li{padding:5px 0}
.contact{display:flex;justify-content:space-between;align-items:center;gap:18px;border-top:1px solid var(--line);padding:16px 0}.contact:first-of-type{margin-top:14px}.contact strong{display:block}.contact small{color:var(--muted)}.contact-actions{display:flex;gap:8px;align-items:center}.empty{padding:25px 0;color:var(--muted);text-align:center}.hidden{display:none!important}.login{max-width:430px;margin:10vh auto}.login .card{padding:30px}
@media(max-width:720px){.grid{grid-template-columns:1fr}.card.wide{grid-column:auto}.shell{padding-top:22px}.contact{align-items:flex-start;flex-direction:column}.contact-actions{width:100%}.contact-actions button{flex:1}.row,.stats{grid-template-columns:1fr}.phone-action{grid-template-columns:1fr}.phone-row{grid-template-columns:135px 1fr}.console-line{grid-template-columns:72px 1fr}}
</style></head>
<body><main class="shell">
<header class="top"><div class="brand"><div class="logo">P</div><div><h1>PRINCE MALHOTRA</h1><small>WhatsApp Control Center · Neonize</small></div></div><div><span class="tag">SECURE CONSOLE</span> <button id="logout" class="secondary hidden">Sign out</button></div></header>
<section id="login-view" class="login"><div class="card"><h2>Welcome back</h2><p>Sign in with the dashboard API token configured on your server.</p><form id="login-form"><label for="token">Dashboard token</label><input id="token" type="password" autocomplete="current-password" required><button class="full">Sign in</button></form><div class="notice" id="login-notice"></div></div></section>
<section id="app-view" class="hidden">
<div class="stats"><article class="stat"><span class="stat-label">Service uptime</span><strong id="uptime" class="stat-value">—</strong><span id="uptime-detail" class="stat-sub">Since latest restart</span></article><article class="stat"><span class="stat-label">Messages sent</span><strong id="sent-count" class="stat-value">0</strong><span class="stat-sub">Successful sends this run</span></article><article class="stat"><span class="stat-label">WhatsApp status</span><strong class="stat-value"><span id="connection-dot" class="live-dot"></span><span id="connection-label">Offline</span></strong><span class="stat-sub">Neonize linked-device session</span></article></div>
<div class="grid">
<article class="card wide"><h2>WhatsApp connection</h2><p id="connection-help">Choose QR pairing or request a code using your WhatsApp phone number.</p><div id="connection-status" class="notice">Checking connection…</div><button id="start-qr" class="secondary">Start QR pairing</button><img id="pairing-qr" class="hidden" alt="WhatsApp device pairing QR code" width="220" height="220"><div id="pairing-code" class="tag hidden"></div><form id="pair-code-form"><label for="pair-phone">Phone number</label><div class="phone-action"><select name="country_code" data-country-code aria-label="Country calling code" required></select><input id="pair-phone" name="phone" type="tel" inputmode="numeric" placeholder="9876543210" required><button>Generate pairing code</button></div><p class="muted">In WhatsApp, open Linked devices → Link a device → Link with phone number instead, then enter the code.</p></form><div class="notice" id="pair-code-notice"></div></article>
<article class="card"><h2>Add opted-in contact</h2><p>Only add someone after they have clearly agreed to receive your WhatsApp messages.</p><form id="contact-form"><label>Phone number</label><div class="phone-row"><select name="country_code" data-country-code aria-label="Country calling code" required></select><input name="to" type="tel" inputmode="numeric" placeholder="9876543210" required></div><label>Name (added to every message)</label><input name="name" maxlength="80" placeholder="Recipient name" required><label>Consent record / source</label><input name="consent_note" placeholder="How and when they opted in" maxlength="300" required><label class="check"><input name="confirmed" type="checkbox" required><span>I confirm this person explicitly opted in to WhatsApp messages.</span></label><button class="full">Save consent</button></form><div class="notice" id="contact-notice"></div></article>
<article class="card"><h2>Send a message</h2><p>Messages go only to a saved contact with recorded opt-in.</p><form id="send-form"><label>Opted-in recipient</label><div class="phone-row"><select name="country_code" data-country-code aria-label="Country calling code" required></select><input name="to" type="tel" inputmode="numeric" placeholder="9876543210" required></div><label for="message-bank">Message bank</label><select id="message-bank"><option value="custom">Custom text</option><option value="capital">CAPITAL.txt</option><option value="math">MATH.txt</option><option value="small">SMALL.txt</option></select><div id="bank-notice" class="notice"></div><label for="message-text">Message text</label><textarea id="message-text" name="message" maxlength="4096" rows="5" required></textarea><button class="full">Send one message</button></form><div class="notice" id="send-notice"></div></article>
<article class="card"><h2>Shayari queue</h2><p>Send each non-empty line from a GitHub raw file, in order, to one opted-in contact with your chosen gap. Their saved name is added to every message.</p><form id="schedule-form"><label for="schedule-bank">GitHub raw message bank</label><select id="schedule-bank"><option value="capital">CAPITAL.txt</option><option value="math">MATH.txt</option><option value="small">SMALL.txt</option></select><div class="phone-row"><div><label for="schedule-phone">Opted-in recipient</label><select name="country_code" data-country-code aria-label="Country calling code" required></select></div><input id="schedule-phone" name="to" type="tel" inputmode="numeric" placeholder="9876543210" required></div><label for="schedule-interval">Gap between messages (seconds)</label><input id="schedule-interval" type="number" min="1" max="86400" value="60" required><label for="schedule-loop">Queue mode</label><select id="schedule-loop"><option value="once">Send once</option><option value="loop">Repeat continuously until stopped</option></select><label>Messages to send (<span id="schedule-count">0</span>)</label><ol id="schedule-preview" class="queue-preview"></ol><button class="full">Save configuration</button></form><div class="notice" id="schedule-notice"></div><div class="notice" id="schedule-progress"></div><button id="schedule-start" class="secondary" type="button" disabled>Start</button> <button id="schedule-stop" class="danger" type="button" disabled>Stop</button></article>
<article class="card wide"><h2>Live console</h2><p>Connection activity and successful sends. Recipient numbers and message contents are never logged here.</p><div id="console-lines" class="console" role="log" aria-live="polite"><div class="console-empty">Waiting for activity…</div></div></article>
<article class="card wide"><h2>Consent list</h2><p>Stored in MongoDB. Revoking consent immediately blocks further sends from this dashboard.</p><div id="contacts"><div class="empty">Loading contacts…</div></div><div class="notice" id="list-notice"></div></article>
<article class="card wide"><h2>WhatsApp groups</h2><p>View group names and IDs for reference. This dashboard does not send messages to groups.</p><button id="refresh-groups" class="secondary" type="button">Refresh group list</button><div id="groups"><div class="empty">Refresh to load groups while WhatsApp is connected.</div></div><div class="notice" id="groups-notice"></div></article>
</div></section>
</main>
<script>
const $=s=>document.querySelector(s), notice=(el,msg,error=false)=>{el.textContent=msg;el.className='notice'+(msg?(error?' error':' good'):'')};
async function api(url,body){const r=await fetch(url,{method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-CSRF-Token':document.body.dataset.csrf||''},body:body?JSON.stringify(body):undefined});let d={};try{d=await r.json()}catch{}if(!r.ok)throw Error(d.detail||'Request failed');return d}
const callingCodes=[['91','India'],['1','United States / Canada'],['44','United Kingdom'],['61','Australia'],['64','New Zealand'],['92','Pakistan'],['880','Bangladesh'],['977','Nepal'],['94','Sri Lanka'],['971','United Arab Emirates'],['966','Saudi Arabia'],['974','Qatar'],['965','Kuwait'],['973','Bahrain'],['968','Oman'],['65','Singapore'],['60','Malaysia'],['62','Indonesia'],['63','Philippines'],['81','Japan'],['82','South Korea'],['86','China'],['49','Germany'],['33','France'],['39','Italy'],['34','Spain'],['31','Netherlands'],['32','Belgium'],['41','Switzerland'],['43','Austria'],['46','Sweden'],['47','Norway'],['45','Denmark'],['353','Ireland'],['7','Russia / Kazakhstan'],['55','Brazil'],['52','Mexico'],['27','South Africa'],['234','Nigeria'],['254','Kenya'],['20','Egypt'],['90','Türkiye'],['972','Israel'],['351','Portugal'],['48','Poland'],['30','Greece']];
document.querySelectorAll('[data-country-code]').forEach(select=>{for(const [code,country] of callingCodes){const option=document.createElement('option');option.value=code;option.textContent=`${country} (+${code})`;option.selected=code==='91';select.append(option)}});
function internationalNumber(number,countryCode){const value=String(number||'').trim(),digits=value.replace(/\D/g,'');if(!digits)throw Error('Enter a phone number');return value.startsWith('+')?`+${digits}`:`+${countryCode}${digits}`}
function formatUptime(seconds){const total=Math.floor(seconds||0),days=Math.floor(total/86400),hours=Math.floor(total%86400/3600),minutes=Math.floor(total%3600/60),secs=total%60;return{main:days?`${days}d ${hours}h`:`${hours}h ${minutes}m`,detail:`${minutes}m ${secs}s · since latest restart`}}
let scheduledMessages=[];
function renderScheduledMessages(messages){scheduledMessages=messages;const list=$('#schedule-preview');list.replaceChildren();for(const message of messages){const item=document.createElement('li');item.textContent=message;list.append(item)}$('#schedule-count').textContent=String(messages.length)}
async function loadScheduledBank(bank){notice($('#schedule-notice'),'Loading selected shayari…');try{const d=await api('/ui/message-bank/'+encodeURIComponent(bank)+'/messages');renderScheduledMessages(d.messages);notice($('#schedule-notice'),d.messages.length+' message(s) loaded.')}catch(e){renderScheduledMessages([]);notice($('#schedule-notice'),e.message,true)}}
async function loadScheduleConfiguration(){try{const d=await api('/ui/message-configuration');if(d.configured){$('#schedule-bank').value=d.bank;$('#schedule-phone').value='+'+d.recipient;$('#schedule-interval').value=d.interval_seconds;$('#schedule-loop').value=d.loop?'loop':'once';renderScheduledMessages(d.messages);notice($('#schedule-notice'),'Saved configuration restored.')}else{await loadScheduledBank($('#schedule-bank').value)}}catch(e){notice($('#schedule-notice'),e.message,true)}}
function updateScheduleStatus(schedule){const configured=schedule.configured,total=schedule.total||0,position=schedule.position||0,looping=schedule.loop&&configured;const progress=looping?`Cycle ${(schedule.cycles_completed||0)+1} · ${position} of ${total} sent`:`${position} of ${total} messages sent`;$('#schedule-progress').textContent=configured?`${schedule.enabled?'Running':'Stopped'} · ${progress}${schedule.last_error?' · '+schedule.last_error:''}`:'No saved configuration';$('#schedule-progress').className='notice'+(schedule.last_error?' error':'');$('#schedule-start').disabled=!configured||schedule.enabled||(!looping&&position>=total);$('#schedule-start').textContent=position||schedule.cycles_completed?'Resume':'Start';$('#schedule-stop').disabled=!configured||!schedule.enabled}
function show(logged,csrf){document.body.dataset.csrf=csrf||'';$('#login-view').classList.toggle('hidden',logged);$('#app-view').classList.toggle('hidden',!logged);$('#logout').classList.toggle('hidden',!logged);if(logged){loadContacts();loadStatus();loadScheduleConfiguration();loadGroups()}}
function renderConsole(events){const box=$('#console-lines');box.replaceChildren();if(!events.length){const empty=document.createElement('div');empty.className='console-empty';empty.textContent='Waiting for activity…';box.append(empty);return}for(const event of events){const row=document.createElement('div'),stamp=document.createElement('span'),message=document.createElement('span');row.className='console-line';stamp.className='console-time';stamp.textContent=new Date(event.at).toLocaleTimeString();message.textContent=event.message;row.append(stamp,message);box.append(row)}box.scrollTop=box.scrollHeight}
async function loadStatus(){try{const d=await api('/ui/status'),uptime=formatUptime(d.uptime_seconds),connected=d.connected,linked=d.linked,pairing=d.pairing;$('#connection-status').textContent=d.error||(connected?'WhatsApp connected':linked?'WhatsApp account linked; reconnecting':d.qr_code?'Scan this QR code with WhatsApp':d.pairing_code?'Enter the pairing code in WhatsApp':pairing?'Pairing started — waiting for the QR code':'Not linked — choose QR or phone pairing');$('#connection-status').className='notice '+(connected?'good':d.error?'error':'');$('#connection-help').textContent=d.error?'Check the server logs and restart the service.':connected?'Your WhatsApp account is connected.':linked?'The saved WhatsApp session is reconnecting.':pairing?(d.qr_code?'Scan the QR in WhatsApp. If it does not appear, restart the Render service and try QR pairing again.':'Pairing is waiting for a QR code. If it stays blank, restart the Render service, then press Start QR pairing again.'):'Choose QR pairing or enter your number to generate a pairing code.';$('#pairing-qr').src=d.qr_code||'';$('#pairing-qr').classList.toggle('hidden',linked||!d.qr_code);$('#pairing-code').textContent=d.pairing_code||'';$('#pairing-code').classList.toggle('hidden',linked||!d.pairing_code);$('#pair-code-form').classList.toggle('hidden',linked);$('#start-qr').classList.toggle('hidden',linked);$('#start-qr').disabled=pairing;$('#start-qr').textContent=pairing?'QR pairing in progress':'Start QR pairing';$('#pair-code-form').querySelector('button').disabled=pairing;$('#uptime').textContent=uptime.main;$('#uptime-detail').textContent=uptime.detail;$('#sent-count').textContent=Number(d.messages_sent||0).toLocaleString();$('#connection-label').textContent=connected?'Connected':linked?'Reconnecting':pairing?'Pairing':'Not linked';$('#connection-dot').classList.toggle('on',connected);updateScheduleStatus(d.schedule);renderConsole(d.console_events||[])}catch(e){notice($('#connection-status'),e.message,true)}}
async function loadContacts(){const box=$('#contacts');try{const d=await api('/ui/state');box.replaceChildren();if(!d.contacts.length){box.innerHTML='<div class="empty">No contacts saved yet. Add an opted-in contact above.</div>';return}for(const c of d.contacts){const item=document.createElement('div');item.className='contact';const info=document.createElement('div'),name=document.createElement('strong'),meta=document.createElement('small');name.textContent=(c.name?c.name+' · ':'')+'+'+c.phone;meta.textContent=(c.opted_in?'Opted in':'Opted out')+' · '+(c.consent_note||'No note');info.append(name,meta);item.append(info);if(c.opted_in){const b=document.createElement('button');b.className='danger';b.textContent='Revoke consent';b.onclick=async()=>{if(!confirm('Revoke consent for this number?'))return;try{await api('/ui/contacts/opt-out',{to:'+'+c.phone});await loadContacts()}catch(e){notice($('#list-notice'),e.message,true)}};item.append(b)}box.append(item)}}catch(e){notice($('#list-notice'),e.message,true)}}
async function loadGroups(){const box=$('#groups');try{const d=await api('/ui/groups');box.replaceChildren();if(!d.groups.length){box.innerHTML='<div class="empty">No joined groups found.</div>';return}for(const group of d.groups){const item=document.createElement('div'),info=document.createElement('div'),name=document.createElement('strong'),jid=document.createElement('small');item.className='contact';name.textContent=group.name||'Unnamed group';jid.textContent=group.jid;info.append(name,jid);item.append(info);box.append(item)}notice($('#groups-notice'),d.groups.length+' group(s) loaded.')}catch(e){notice($('#groups-notice'),e.message,true)}}
$('#login-form').onsubmit=async e=>{e.preventDefault();try{const d=await api('/ui/login',{token:$('#token').value});$('#token').value='';show(true,d.csrf)}catch(x){notice($('#login-notice'),x.message,true)}};
$('#logout').onclick=async()=>{try{const d=await api('/ui/logout',{});show(false,d.csrf)}catch(e){notice($('#login-notice'),e.message,true)}};
$('#contact-form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);try{await api('/ui/contacts',{to:internationalNumber(f.get('to'),f.get('country_code')),name:f.get('name'),consent_note:f.get('consent_note'),confirmed:f.get('confirmed')==='on'});e.target.reset();notice($('#contact-notice'),'Consent record saved.');await loadContacts()}catch(x){notice($('#contact-notice'),x.message,true)}};
$('#send-form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);try{const d=await api('/ui/messages/send',{to:internationalNumber(f.get('to'),f.get('country_code')),message:f.get('message')});notice($('#send-notice'),'Sent successfully · '+(d.message_id||'accepted'));await loadStatus()}catch(x){notice($('#send-notice'),x.message,true)}};
$('#message-bank').onchange=async e=>{const bank=e.target.value;if(bank==='custom'){notice($('#bank-notice'),'Paste your own single message below.');return}const field=$('#message-text');field.disabled=true;notice($('#bank-notice'),'Loading selected text…');try{const d=await api('/ui/message-bank/'+encodeURIComponent(bank));field.value=d.message;notice($('#bank-notice'),'Text loaded. Review or edit it before sending.')}catch(x){notice($('#bank-notice'),x.message,true)}finally{field.disabled=false}};
$('#schedule-bank').onchange=e=>loadScheduledBank(e.target.value);
$('#schedule-form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);try{const d=await api('/ui/message-configuration',{bank:$('#schedule-bank').value,to:internationalNumber(f.get('to'),f.get('country_code')),interval_seconds:Number($('#schedule-interval').value),loop:$('#schedule-loop').value==='loop',messages:scheduledMessages});notice($('#schedule-notice'),'Configuration saved · '+d.total+' messages'+(d.loop?' · looping enabled':'.'));await loadStatus()}catch(x){notice($('#schedule-notice'),x.message,true)}};
$('#schedule-start').onclick=async()=>{try{await api('/ui/message-configuration/start',{});await loadStatus()}catch(e){notice($('#schedule-notice'),e.message,true)}};
$('#schedule-stop').onclick=async()=>{try{await api('/ui/message-configuration/stop',{});await loadStatus()}catch(e){notice($('#schedule-notice'),e.message,true)}};
$('#pair-code-form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),button=e.submitter;button.disabled=true;try{const d=await api('/ui/pair-code',{phone:internationalNumber(f.get('phone'),f.get('country_code'))});$('#pairing-code').textContent=d.pairing_code;$('#pairing-code').classList.remove('hidden');notice($('#pair-code-notice'),'Enter this code in WhatsApp on the phone you are linking.');await loadStatus()}catch(x){notice($('#pair-code-notice'),x.message,true)}finally{button.disabled=false}};
$('#start-qr').onclick=async()=>{const button=$('#start-qr');button.disabled=true;try{await api('/ui/pair-qr',{});await loadStatus()}catch(e){notice($('#connection-status'),e.message,true)}finally{button.disabled=false}};
$('#refresh-groups').onclick=loadGroups;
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


def normalize_phone(value: str) -> str:
    if not PHONE_PATTERN.fullmatch(value):
        raise ValueError("Phone number must be in international format")
    return value.lstrip("+")


def record_console_event(application: FastAPI, message: str) -> None:
    events = application.state.console_events
    events.append(
        {
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "message": message,
        }
    )
    del events[:-50]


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
    message_bank_loader: Callable[[str], Awaitable[str]] | None = None,
) -> FastAPI:
    async def connect_whatsapp(application: FastAPI) -> None:
        connect_task = application.state.neonize_connect_task
        if connect_task is None or connect_task.done():
            record_console_event(application, "Neonize connection started")
            application.state.neonize_connect_task = (
                await application.state.neonize_client.connect()
            )

    async def deliver_message(application: FastAPI, recipient: str, message: str) -> Any:
        contact = application.state.database["contacts"].find_one(
            {"_id": recipient, "opted_in": True}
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
        client = application.state.neonize_client
        if (
            not application.state.whatsapp_connected
            or not client.is_logged_in
        ):
            raise HTTPException(status_code=503, detail="WhatsApp is not connected")
        try:
            result = await client.send_message(recipient, personalized_message)
        except NeonizeError:
            raise HTTPException(
                status_code=502, detail="Neonize could not send the message"
            ) from None
        application.state.messages_sent += 1
        record_console_event(application, "Message sent successfully")
        return result

    async def scheduled_sender(application: FastAPI) -> None:
        configurations = application.state.database["message_configurations"]
        while True:
            async with application.state.scheduler_lock:
                config = configurations.find_one({"_id": "active"})
                if (
                    config
                    and config.get("enabled")
                    and config.get("next_index", 0) < len(config.get("messages", []))
                    and application.state.whatsapp_connected
                    and application.state.neonize_client.is_logged_in
                ):
                    now = datetime.now(timezone.utc)
                    next_send_at = config.get("next_send_at") or now
                    if next_send_at.tzinfo is None:
                        next_send_at = next_send_at.replace(tzinfo=timezone.utc)
                    if next_send_at <= now:
                        try:
                            await deliver_message(
                                application,
                                config["recipient"],
                                config["messages"][config["next_index"]],
                            )
                        except HTTPException as error:
                            configurations.update_one(
                                {"_id": "active"},
                                {
                                    "$set": {
                                        "enabled": False,
                                        "last_error": error.detail,
                                    }
                                },
                            )
                            record_console_event(
                                application, "Scheduled sending paused after an error"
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
                                {"_id": "active"},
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
                            if finished:
                                record_console_event(
                                    application, "Scheduled message queue completed"
                                )
                            elif completed:
                                record_console_event(
                                    application, "Scheduled message loop restarted"
                                )
            await asyncio.sleep(1)

    def schedule_status() -> dict[str, Any]:
        config = application.state.database["message_configurations"].find_one(
            {"_id": "active"}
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
        application.state.database["contacts"].create_index("opted_in")
        application.state.database["message_configurations"].create_index("enabled")
        if neonize_client is None:
            from neonize.aioze.client import NewAClient

            application.state.neonize_client = NewAClient(
                application.state.settings.neonize_db_path
            )
        else:
            application.state.neonize_client = neonize_client
        from neonize.aioze.events import (
            ConnectedEv,
            DisconnectedEv,
            LoggedOutEv,
            StreamReplacedEv,
        )

        application.state.qr_code = None
        application.state.pairing_code = None
        application.state.neonize_connect_task = None
        application.state.whatsapp_connected = False
        application.state.started_monotonic = time.monotonic()
        application.state.messages_sent = 0
        application.state.console_events = []
        application.state.connection_error_logged = False
        application.state.last_connected = False
        application.state.scheduler_lock = asyncio.Lock()
        application.state.scheduler_task = None
        record_console_event(application, "Dashboard service started")

        async def save_qr(_client: Any, qr_data: bytes) -> None:
            import segno

            image = io.BytesIO()
            segno.make_qr(qr_data).save(image, kind="png", scale=5)
            encoded = base64.b64encode(image.getvalue()).decode("ascii")
            application.state.qr_code = f"data:image/png;base64,{encoded}"
            application.state.pairing_code = None
            record_console_event(application, "WhatsApp pairing QR is ready")

        async def update_pairing_code(
            _client: Any, _code: str, connected: bool
        ) -> None:
            if connected:
                application.state.pairing_code = None

        async def on_whatsapp_connected(_client: Any, _event: Any) -> None:
            application.state.whatsapp_connected = True

        async def on_whatsapp_disconnected(_client: Any, _event: Any) -> None:
            application.state.whatsapp_connected = False

        application.state.neonize_client.qr(save_qr)
        application.state.neonize_client.paircode(update_pairing_code)
        application.state.neonize_client.event(ConnectedEv)(on_whatsapp_connected)
        application.state.neonize_client.event(DisconnectedEv)(
            on_whatsapp_disconnected
        )
        application.state.neonize_client.event(StreamReplacedEv)(
            on_whatsapp_disconnected
        )
        application.state.neonize_client.event(LoggedOutEv)(
            on_whatsapp_disconnected
        )

        try:
            if application.state.neonize_client.is_logged_in:
                await connect_whatsapp(application)
            application.state.scheduler_task = asyncio.create_task(
                scheduled_sender(application)
            )
            yield
        finally:
            scheduler_task = application.state.scheduler_task
            if scheduler_task is not None:
                scheduler_task.cancel()
                try:
                    await scheduler_task
                except asyncio.CancelledError:
                    pass
            connect_task = application.state.neonize_connect_task
            if connect_task is not None:
                await application.state.neonize_client.disconnect()
                try:
                    await connect_task
                except NeonizeError:
                    LOGGER.exception("Neonize connection stopped with an error")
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
                "name": row.get("name", ""),
                "opted_in": bool(row.get("opted_in")),
                "consent_note": row.get("consent_note", ""),
            }
            for row in rows
        ]
        return {"csrf": csrf, "contacts": contacts}

    @application.get("/ui/groups")
    async def joined_groups(request: Request) -> dict[str, Any]:
        require_dashboard_session(request)
        client = application.state.neonize_client
        if (
            not application.state.whatsapp_connected
            or not client.is_logged_in
        ):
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
        require_dashboard_session(request)
        config = application.state.database["message_configurations"].find_one(
            {"_id": "active"}
        )
        if config is None:
            return {"configured": False}
        return {
            "configured": True,
            "bank": config["bank"],
            "recipient": config["recipient"],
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
        try:
            payload = await request.json()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid JSON") from None
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="Invalid configuration")
        bank = payload.get("bank")
        if not isinstance(bank, str) or bank not in MESSAGE_BANK_URLS:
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
        contact = application.state.database["contacts"].find_one(
            {"_id": recipient, "opted_in": True}
        )
        if not contact:
            raise HTTPException(status_code=403, detail="Recipient has not opted in")
        async with application.state.scheduler_lock:
            application.state.database["message_configurations"].update_one(
                {"_id": "active"},
                {
                    "$set": {
                        "bank": bank,
                        "recipient": recipient,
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
        async with application.state.scheduler_lock:
            configurations = application.state.database["message_configurations"]
            config = configurations.find_one({"_id": "active"})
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
                {"_id": config["recipient"], "opted_in": True}
            ):
                raise HTTPException(status_code=403, detail="Recipient has not opted in")
            configurations.update_one(
                {"_id": "active"},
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
                {"_id": "active"},
                {"$set": {"enabled": False}},
            )
            if not result.matched_count:
                raise HTTPException(
                    status_code=404, detail="No message configuration is saved"
                )
        return {"status": "stopped"}

    @application.get("/ui/status")
    def whatsapp_status(request: Request) -> dict[str, Any]:
        require_dashboard_session(request)
        client = application.state.neonize_client
        linked = bool(client.is_logged_in)
        connected = linked and application.state.whatsapp_connected
        connect_task = application.state.neonize_connect_task
        pairing = not linked and (
            application.state.qr_code is not None
            or application.state.pairing_code is not None
            or connect_task is not None and not connect_task.done()
        )
        if connected != application.state.last_connected:
            record_console_event(
                application,
                "WhatsApp connected" if connected else "WhatsApp disconnected",
            )
            application.state.last_connected = connected
        if connect_task is not None and connect_task.done():
            try:
                connect_task.result()
            except NeonizeError:
                if not application.state.connection_error_logged:
                    LOGGER.exception("Neonize connection failed")
                    record_console_event(application, "WhatsApp connection failed")
                    application.state.connection_error_logged = True
                return {
                    "connected": False,
                    "linked": linked,
                    "pairing": False,
                    "qr_code": None,
                    "pairing_code": None,
                    "error": "WhatsApp connection failed",
                    "uptime_seconds": int(
                        time.monotonic() - application.state.started_monotonic
                    ),
                    "messages_sent": application.state.messages_sent,
                    "console_events": application.state.console_events,
                    "schedule": schedule_status(),
                }
        return {
            "connected": connected,
            "linked": linked,
            "pairing": pairing,
            "qr_code": None if linked else application.state.qr_code,
            "pairing_code": None if linked else application.state.pairing_code,
            "error": None,
            "uptime_seconds": int(
                time.monotonic() - application.state.started_monotonic
            ),
            "messages_sent": application.state.messages_sent,
            "console_events": application.state.console_events,
            "schedule": schedule_status(),
        }

    @application.post("/ui/pair-qr")
    async def start_qr_pairing(request: Request) -> dict[str, str]:
        csrf = require_dashboard_session(request)
        check_csrf(request, csrf)
        if application.state.neonize_client.is_logged_in:
            raise HTTPException(status_code=409, detail="WhatsApp is already connected")
        connect_task = application.state.neonize_connect_task
        if connect_task is not None and not connect_task.done():
            raise HTTPException(status_code=409, detail="A pairing session is already in progress")
        await connect_whatsapp(application)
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
        client = application.state.neonize_client
        connect_task = application.state.neonize_connect_task
        if client.is_logged_in:
            raise HTTPException(status_code=409, detail="WhatsApp is already connected")
        if connect_task is not None and not connect_task.done():
            raise HTTPException(status_code=409, detail="A pairing session is already in progress")
        try:
            code = await client.PairPhone(phone, True)
        except NeonizeError:
            LOGGER.exception("Neonize could not create a phone pairing code")
            raise HTTPException(
                status_code=502, detail="Neonize could not create a pairing code"
            ) from None
        application.state.pairing_code = code
        record_console_event(application, "Phone pairing code generated")
        await connect_whatsapp(application)
        return {"pairing_code": code}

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
        name = payload.get("name", "")
        note = payload.get("consent_note")
        if not isinstance(recipient_value, str) or not isinstance(note, str) or not note.strip():
            raise HTTPException(status_code=422, detail="Phone and consent record are required")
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
                    "name": name.strip(),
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

    @application.post("/ui/messages/send")
    async def send_message(request: Request) -> dict[str, Any]:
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
        message = payload.get("message")
        if not isinstance(message, str) or not message.strip():
            raise HTTPException(status_code=422, detail="Message text is required")
        if len(message) > MAX_MESSAGE_LENGTH:
            raise HTTPException(status_code=422, detail="Message must be 4096 characters or fewer")
        result = await deliver_message(application, recipient, message)
        message_id = getattr(result, "ID", None)
        return {"status": "sent", "message_id": message_id}

    return application


app = create_app()
