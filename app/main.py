from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

PHONE_PATTERN = re.compile(r"^\+?[1-9]\d{7,14}$")
SENDER_PATTERN = re.compile(r"^[1-9]\d{7,14}$")
MAX_TEXT_LENGTH = 4096
SERVICE_WINDOW = timedelta(hours=24)


@dataclass(frozen=True)
class Settings:
    mongo_uri: str
    mongo_db_name: str
    app_secret: str
    verify_token: str
    access_token: str
    phone_number_id: str
    graph_api_version: str
    api_token: str

    @classmethod
    def from_env(cls) -> Settings:
        names = {
            "MONGO_URI": os.getenv("MONGO_URI", "mongodb://localhost:27017"),
            "MONGO_DB_NAME": os.getenv("MONGO_DB_NAME", "whatsapp_convo"),
            "META_APP_SECRET": os.getenv("META_APP_SECRET", ""),
            "META_VERIFY_TOKEN": os.getenv("META_VERIFY_TOKEN", ""),
            "META_ACCESS_TOKEN": os.getenv("META_ACCESS_TOKEN", ""),
            "WHATSAPP_PHONE_NUMBER_ID": os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""),
            "WHATSAPP_GRAPH_API_VERSION": os.getenv("WHATSAPP_GRAPH_API_VERSION", ""),
            "API_TOKEN": os.getenv("API_TOKEN", ""),
        }
        missing = [key for key, value in names.items() if not value]
        if missing:
            raise RuntimeError(f"Missing required environment values: {', '.join(missing)}")
        return cls(
            mongo_uri=names["MONGO_URI"],
            mongo_db_name=names["MONGO_DB_NAME"],
            app_secret=names["META_APP_SECRET"],
            verify_token=names["META_VERIFY_TOKEN"],
            access_token=names["META_ACCESS_TOKEN"],
            phone_number_id=names["WHATSAPP_PHONE_NUMBER_ID"],
            graph_api_version=names["WHATSAPP_GRAPH_API_VERSION"],
            api_token=names["API_TOKEN"],
        )


def verify_signature(body: bytes, signature: str | None, app_secret: str) -> bool:
    if not signature or not signature.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        app_secret.encode("utf-8"), body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def normalize_phone(value: str) -> str:
    if not PHONE_PATTERN.fullmatch(value):
        raise ValueError("Phone number must be in international format")
    return value.lstrip("+")


def iter_inbound_messages(payload: dict[str, Any]):
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for message in value.get("messages", []):
                sender = message.get("from")
                message_id = message.get("id")
                if not isinstance(sender, str) or not isinstance(message_id, str):
                    continue
                timestamp = message.get("timestamp")
                try:
                    received_at = datetime.fromtimestamp(int(timestamp), timezone.utc)
                except (TypeError, ValueError, OverflowError):
                    received_at = datetime.now(timezone.utc)
                text = ""
                if message.get("type") == "text":
                    text = str(message.get("text", {}).get("body", "")).strip()
                yield sender, message_id, text, received_at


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
        application.state.database["processed_webhooks"].create_index("_id", unique=True)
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

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/webhook", response_class=PlainTextResponse)
    def verify_webhook(
        hub_mode: str | None = Query(default=None, alias="hub.mode"),
        hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
        hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
    ) -> PlainTextResponse:
        config: Settings = application.state.settings
        if hub_mode != "subscribe" or not hmac.compare_digest(
            (hub_verify_token or "").encode(), config.verify_token.encode()
        ):
            raise HTTPException(status_code=403, detail="Webhook verification failed")
        return PlainTextResponse(hub_challenge or "")

    @application.post("/webhook")
    async def receive_webhook(request: Request) -> dict[str, str]:
        config: Settings = application.state.settings
        body = await request.body()
        signature = request.headers.get("X-Hub-Signature-256")
        if not verify_signature(body, signature, config.app_secret):
            raise HTTPException(status_code=401, detail="Invalid webhook signature")
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from None
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Invalid webhook payload")

        contacts = application.state.database["contacts"]
        processed = application.state.database["processed_webhooks"]
        for sender, message_id, text, received_at in iter_inbound_messages(payload):
            if not SENDER_PATTERN.fullmatch(sender):
                continue
            if processed.find_one({"_id": message_id}):
                continue
            command = text.casefold()
            if command == "start":
                contacts.update_one(
                    {"_id": sender},
                    {"$set": {"opted_in": True, "last_inbound_at": received_at}},
                    upsert=True,
                )
            elif command == "stop":
                contacts.update_one(
                    {"_id": sender},
                    {"$set": {"opted_in": False, "last_inbound_at": received_at}},
                    upsert=True,
                )
            else:
                contacts.update_one(
                    {"_id": sender, "opted_in": True},
                    {"$set": {"last_inbound_at": received_at}},
                )
            try:
                processed.insert_one({"_id": message_id, "received_at": datetime.now(timezone.utc)})
            except DuplicateKeyError:
                pass
        return {"status": "ok"}

    @application.post("/messages")
    def send_message(
        payload: dict[str, Any],
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        config: Settings = application.state.settings
        expected = f"Bearer {config.api_token}"
        if not authorization or not hmac.compare_digest(
            authorization.encode(), expected.encode()
        ):
            raise HTTPException(status_code=401, detail="Unauthorized")

        recipient_value = payload.get("to")
        text = payload.get("text")
        if not isinstance(recipient_value, str):
            raise HTTPException(status_code=422, detail="'to' must be a phone number")
        try:
            recipient = normalize_phone(recipient_value)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_LENGTH:
            raise HTTPException(
                status_code=422,
                detail=f"'text' must contain 1 to {MAX_TEXT_LENGTH} characters",
            )

        contact = application.state.database["contacts"].find_one(
            {"_id": recipient, "opted_in": True}
        )
        if not contact:
            raise HTTPException(status_code=403, detail="Recipient has not opted in")
        last_inbound = contact.get("last_inbound_at")
        if not isinstance(last_inbound, datetime):
            raise HTTPException(status_code=403, detail="No recent inbound message")
        if last_inbound.tzinfo is None:
            last_inbound = last_inbound.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - last_inbound
        if age < timedelta(0) or age >= SERVICE_WINDOW:
            raise HTTPException(
                status_code=403,
                detail="The 24-hour service window has expired",
            )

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
                    "type": "text",
                    "text": {"body": text.strip()},
                },
            )
        except httpx.HTTPError:
            raise HTTPException(status_code=502, detail="WhatsApp Cloud API request failed") from None
        if response.is_error:
            raise HTTPException(
                status_code=502,
                detail="WhatsApp Cloud API rejected the message",
            )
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
