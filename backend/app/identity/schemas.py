from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.core.schemas import RequestModel


class OtpRequest(RequestModel):
    phone: str = Field(min_length=9, max_length=20, examples=["+256700000000"])


class OtpVerify(RequestModel):
    phone: str = Field(min_length=9, max_length=20)
    code: str = Field(pattern=r"^[0-9]{6}$")


class RegisterRequest(RequestModel):
    full_name: str = Field(min_length=2, max_length=60)
    email: EmailStr
    phone: str = Field(min_length=9, max_length=20, examples=["+256700000000"])
    password: str = Field(min_length=8, max_length=128)
    role: Literal["customer", "seller", "rider"] = "customer"
    accept_terms: Literal[True]


class LoginRequest(RequestModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class PasswordChange(RequestModel):
    current_password: str | None = Field(default=None, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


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
