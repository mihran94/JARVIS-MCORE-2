"""Request and response schemas for the local API."""

from __future__ import annotations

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
