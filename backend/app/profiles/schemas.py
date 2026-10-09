import uuid
from typing import Any

from pydantic import BaseModel, EmailStr, Field

from app.core.schemas import RequestModel


class RoleOut(BaseModel):
    role: str
    status: str


class ProfileOut(BaseModel):
    display_name: str | None = None
    usual_size: str | None = None
    preferred_styles: list[str] = []
    preferred_colours: list[str] = []
    default_address_id: uuid.UUID | None = None
    size_profile: dict[str, Any] | None = None


class MeOut(BaseModel):
    id: uuid.UUID
    phone: str
    email: str | None
    roles: list[RoleOut]
    profile: ProfileOut


class ProfileUpdate(RequestModel):
    display_name: str | None = Field(default=None, max_length=60)
    email: EmailStr | None = None
    usual_size: str | None = Field(default=None, max_length=8)
    preferred_styles: list[str] | None = Field(default=None, max_length=12)
    preferred_colours: list[str] | None = Field(default=None, max_length=12)
    default_address_id: uuid.UUID | None = None
