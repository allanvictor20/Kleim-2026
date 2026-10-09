from typing import Literal

from pydantic import BaseModel, Field

from app.core.schemas import RequestModel


class OtpRequest(RequestModel):
    phone: str = Field(min_length=9, max_length=20, examples=["+256700000000"])


class OtpVerify(RequestModel):
    phone: str = Field(min_length=9, max_length=20)
    code: str = Field(pattern=r"^[0-9]{6}$")


class RefreshRequest(RequestModel):
    refresh_token: str | None = None


class TokenPairOut(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int
    is_new_user: bool = False


class RoleRequest(RequestModel):
    role: Literal["seller", "rider"]


class RoleOut(BaseModel):
    role: str
    status: str
