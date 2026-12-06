"""Pydantic response models shared by the API routes."""

from typing import Any, Literal

from pydantic import BaseModel


class EngineStatus(BaseModel):
    available: bool
    version: str | None
    error: str | None


class ApiStatus(BaseModel):
    status: Literal["ok"]
    version: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    api: ApiStatus
    engine: EngineStatus


class ApiInfo(BaseModel):
    name: str
    api_version: Literal["v1"]
    version: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict[str, Any]] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
