"""Request and response schemas for the local API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SubmitTaskRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    goal: str = Field(min_length=1, max_length=2000)
    locale: str = Field(default='en')
    source: str = Field(default='api')


class ApproveActionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    action_hash: str = Field(min_length=64, max_length=64, pattern=r'^[0-9a-f]{64}$')


class ErrorResponse(BaseModel):
    error_code: str
    message: str


class SessionResponse(BaseModel):
    owner_id: str
    csrf_token: str
    expires_at: float


# --------------------------------------------------------------------- control
class ControlSessionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    allowed_apps: list[str] = Field(default_factory=list, max_length=64)
    allowed_origins: list[str] = Field(default_factory=list, max_length=64)
    allowed_categories: list[str] = Field(default_factory=list, max_length=8)
    ttl_seconds: float = Field(default=300.0, gt=0, le=1800)
    max_actions: int = Field(default=200, ge=1, le=2000)


class ControlActionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    tool_id: str = Field(max_length=64)
    typed_args: dict[str, Any] = Field(default_factory=dict)
    source: str = Field(default='control', max_length=32)


# -------------------------------------------------------------------- selfdev
class SelfDevRunRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    gap_id: str | None = Field(default=None, max_length=64)
    provider_id: str = Field(default='mock', max_length=32)
    max_retries: int = Field(default=1, ge=0, le=3)
    max_runtime_seconds: float = Field(default=120.0, gt=0, le=600)
