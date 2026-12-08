"""FastAPI application for the production sapient-ai stack.

It preserves the published n8n API contract, adds real webhook intake for
WhatsApp and mail, NVIDIA NIM inference, a deterministic demo reset, and the
same health-check discipline as the reference production stack.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from contextlib import asynccontextmanager, suppress
from typing import Any

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .. import config
from ..version import get_version
from . import actions, classifier, db, demo, google, identity, ingest, mailer, read, users, whats
from .auth import current_login, require_admin
from .errors import sanitize_error
from .schemas import (
    ActionRequest,
    ActionResponse,
    DemoResponse,
    IngestRequest,
    SendRequest,
    SendResponse,
)

_mail_stop: asyncio.Event | None = None
_gmail_stop: asyncio.Event | None = None
_gmail_task: asyncio.Task[None] | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _mail_stop, _gmail_stop, _gmail_task
    await db.connect()
    await users.bootstrap_admin()
    if str(os.environ.get("SAPIENT_AUTO_SEED", config.param("runtime", "auto_seed", True))).lower() in {
        "1", "true", "yes"
    }:
        await demo.ensure_seeded()
    if mailer.configured()["imap"]:
        _mail_stop = asyncio.Event()
        asyncio.create_task(mailer.poll_forever(_mail_stop))
    _gmail_stop = asyncio.Event()
    _gmail_task = asyncio.create_task(google.poll_forever(_gmail_stop))
    yield
    if _mail_stop is not None:
        _mail_stop.set()
    if _gmail_stop is not None:
        _gmail_stop.set()
    if _gmail_task is not None:
        _gmail_task.cancel()
        with suppress(asyncio.CancelledError):
            await _gmail_task
    await db.close()


app = FastAPI(title="sapient-ai API", version=get_version(), lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[str(o) for o in config.param("api", "cors_origins", ["*"])],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(identity.router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": sanitize_error(exc)})


def run() -> None:
    import uvicorn

    uvicorn.run(
        "sapient_api.api.main:app",
        host=str(config.param("api", "host", "0.0.0.0")),
        port=int(config.param("api", "port", 8000)),
    )


async def _all_events(owner_login: str) -> list[dict[str, Any]]:
    """Legacy events without owner_login belong to the bootstrap admin tenant."""
    events = await db.store().all(db.collection_names()["events"])
    return [e for e in events if str(e.get("owner_login") or "admin") == owner_login]


async def _all_staff() -> list[dict[str, Any]]:
    return await db.store().all(db.collection_names()["staff"])


@app.get("/health")
async def health() -> dict[str, Any]:
    wa = await whats.health()
    return {
        "status": "ok",
        "version": get_version(),
        "db_driver": db.driver(),
        "whatsapp_bridge": wa.get("status", "unavailable"),
        "mail": mailer.configured(),
    }


@app.get("/version")
async def version() -> dict[str, str]:
    return {"version": get_version()}


# --- Internal contract used by the v2.0 n8n pipelines -------------------------
# These endpoints give the real n8n nodes bounded access to MongoDB, inference
# and persistence without exposing secrets or requiring environment expressions.


@app.get("/internal/directories")
async def internal_directories() -> dict[str, Any]:
    """Directory context for the n8n enrichment node (MongoDB only)."""
    names = db.collection_names()
    store = db.store()
    return {
        "staff": await store.all(names["staff"]),
        "families": await store.all(names["family"]),
    }


@app.post("/internal/classify")
async def internal_classify(payload: dict[str, Any]) -> dict[str, Any]:
    """Classify one enriched event via NVIDIA NIM, or the deterministic fallback."""
    event = payload
    if set(payload) == {"event"} and isinstance(payload.get("event"), dict):
        event = payload["event"]
    result = await classifier.classify(event)
    assist = result.get("assist")
    if not isinstance(assist, dict):
        assist = {}
    patch = assist.get("calendar_patch")
    if not isinstance(patch, dict):
        patch = {}
    patch.setdefault("should_render", False)
    assist["calendar_patch"] = patch
    result["assist"] = assist
    return result


@app.post("/internal/persist")
async def internal_persist(payload: dict[str, Any]) -> dict[str, Any]:
    """Upsert one finalized, classified event into MongoDB school_events."""
    record = dict(payload)
    record.setdefault("owner_login", "admin")
    original_id = str(record.get("original_id") or "").strip()
    if not original_id:
        original_id = f"n8n-{uuid.uuid4().hex[:12]}"
        record["original_id"] = original_id
    record.setdefault("status", "new")
    assist = record.get("assist")
    patch = assist.get("calendar_patch") if isinstance(assist, dict) else None
    should_render = bool(isinstance(patch, dict) and patch.get("should_render") is True)
    await db.store().upsert(db.collection_names()["events"], "original_id", record)
    return {"status": "stored", "original_id": original_id, "should_render": should_render}


@app.get("/dashboard/brief")
async def dashboard_brief(
    role: str = Query(default="teacher"),
    staff_id: str = Query(default="staff_1"),
    login: str = Depends(current_login),
) -> dict[str, Any]:
    user = await users.get_user(login)
    events, staff = await _all_events(login), await _all_staff()
    return read.build_brief(events, staff, role, staff_id, user)


@app.get("/dashboard/feed")
async def dashboard_feed(
    role: str = Query(default="teacher"),
    staff_id: str = Query(default="staff_1"),
    categories: str | None = Query(default=None),
    action_required: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    login: str = Depends(current_login),
) -> dict[str, Any]:
    cats = [c.strip() for c in categories.split(",") if c.strip()] if categories else []
    flag: bool | None = None
    if action_required is not None and action_required.strip():
        flag = action_required.strip().lower() in {"1", "true", "yes"}
    events = await _all_events(login)
    return {
        "items": read.build_feed(events, staff_id, role, cats, flag, limit),
    }


@app.get("/dashboard/event")
async def dashboard_event(
    id: str = Query(...), login: str = Depends(current_login)
) -> dict[str, Any]:
    events = await _all_events(login)
    match = next((e for e in read.dedupe(events) if str(e.get("original_id")) == id), None)
    if match is None:
        return {"success": False, "error": "Event not found", "event_id": id}
    return read.build_detail(match)


@app.post("/dashboard/action", response_model=ActionResponse)
async def dashboard_action(
    payload: ActionRequest, login: str = Depends(current_login)
) -> ActionResponse:
    try:
        updated = await actions.apply_action(
            payload.event_id, payload.action, payload.actor_id, payload.note, login
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return ActionResponse(
        success=True,
        event_id=payload.event_id,
        action=payload.action,
        new_status=str(updated["status"]),
    )


async def _accept(kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    record = await ingest.process_event(payload, kind)
    return {"status": "accepted", "event_id": record["original_id"], "source": kind}


@app.post("/webhooks/whatsapp")
async def whatsapp_webhook(payload: dict[str, Any], tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(ingest.process_event, payload, "whatsapp")
    return {"status": "accepted"}


@app.post("/webhooks/wa-event")
async def wa_event_webhook(payload: dict[str, Any], tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(ingest.process_event, payload, "whatsapp")
    return {"status": "accepted"}


@app.post("/webhooks/email")
async def email_webhook(payload: dict[str, Any], tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(ingest.process_event, payload, "email")
    return {"status": "accepted"}


@app.post("/webhooks/ingest")
async def generic_ingest(payload: IngestRequest, tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(ingest.process_event, payload.payload, payload.source)
    return {"status": "accepted"}


@app.post("/mail/send", response_model=SendResponse)
async def mail_send(payload: SendRequest, _login: str = Depends(current_login)) -> SendResponse:
    result = await mailer.send_email(payload.to, payload.subject, payload.body)
    return SendResponse(**result)


@app.post("/whatsapp/send", response_model=SendResponse)
async def whatsapp_send(
    payload: SendRequest, login: str = Depends(current_login)
) -> SendResponse:
    try:
        result = await whats.send_message(payload.to, payload.body, login)
    except Exception as exc:  # noqa: BLE001
        return SendResponse(success=False, channel="whatsapp", detail=sanitize_error(exc))
    return SendResponse(success=True, channel="whatsapp", detail=str(result.get("status", "sent")))


async def _reset_response(with_seed: bool, owner_login: str) -> DemoResponse:
    counts = await demo.reset(with_seed=with_seed, owner_login=owner_login)
    return DemoResponse(success=True, action="reset" if with_seed else "clear", **counts)


@app.post("/demo/reset", response_model=DemoResponse)
async def demo_reset(
    seed: bool = Query(default=True), login: str = Depends(current_login)
) -> DemoResponse:
    """Reset the caller's demo data to the deterministic baseline."""
    return await _reset_response(seed, login)


@app.post("/api/demo/reset", response_model=DemoResponse)
async def demo_reset_alias(
    seed: bool = Query(default=True), login: str = Depends(current_login)
) -> DemoResponse:
    return await _reset_response(seed, login)


@app.post("/api/admin/reset", response_model=DemoResponse)
async def admin_reset(
    seed: bool = Query(default=True), _admin: str = Depends(require_admin)
) -> DemoResponse:
    return await _reset_response(seed, "admin")


@app.post("/demo/seed", response_model=DemoResponse)
async def demo_seed(login: str = Depends(current_login)) -> DemoResponse:
    counts = await demo.seed(login)
    return DemoResponse(success=True, action="seed", **counts)


@app.delete("/api/me/google/calendar/events/{event_id}")
async def delete_google_calendar_event(
    event_id: str, login: str = Depends(current_login)
) -> dict[str, Any]:
    """Delete one of the authenticated user's Google Calendar test events."""
    user = await users.get_user(login)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    try:
        return await google.delete_calendar_event(user, event_id)
    except Exception as exc:  # noqa: BLE001 - boundary: never leak tokens
        raise HTTPException(status_code=502, detail=sanitize_error(exc)) from exc
