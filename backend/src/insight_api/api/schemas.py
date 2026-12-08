"""Typed request/response contracts mirroring the published n8n API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CalendarPatch(BaseModel):
    should_render: bool = False
    patch_type: str = "meeting"
    date: str | None = None
    start_time: str | None = None
    end_time: str | None = None
    title: str | None = None
    location: str | None = None


class Assist(BaseModel):
    calendar_patch: CalendarPatch = Field(default_factory=CalendarPatch)


class DashboardBrief(BaseModel):
    greeting: str
    date_label: str
    summary: str
    stats: dict[str, int]
    focus: list[str]


class DashboardFeedItem(BaseModel):
    id: str
    category: str
    urgent: bool
    important: bool
    action_required: bool
    title: str
    summary: str
    sender_label: str
    time_label: str
    status: str
    primary_action: str = "Handled"
    secondary_action: str = "Archive"
    assist: Assist = Field(default_factory=Assist)


class DashboardFeedResponse(BaseModel):
    items: list[DashboardFeedItem]


class EventDetail(BaseModel):
    id: str
    category: str
    urgent: bool
    important: bool
    action_required: bool
    status: str
    title: str
    summary: str
    sender: dict[str, str]
    receivers: list[str]
    subject: str
    content: str
    timestamp: str
    suggested_reply: str | None = None
    assist: Assist = Field(default_factory=Assist)
    history: list[str] = Field(default_factory=list)


class ActionRequest(BaseModel):
    event_id: str
    action: str
    actor_id: str = ""
    note: str = ""


class ActionResponse(BaseModel):
    success: bool
    event_id: str
    action: str
    new_status: str


class IngestRequest(BaseModel):
    source: str = "webhook"
    payload: dict[str, Any] = Field(default_factory=dict)


class SendRequest(BaseModel):
    to: str
    subject: str = ""
    body: str


class SendResponse(BaseModel):
    success: bool
    channel: str
    detail: str = ""


class DemoResponse(BaseModel):
    success: bool
    action: str
    events: int = 0
    staff: int = 0
    families: int = 0
