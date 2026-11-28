import re
from typing import Annotated

from pydantic import AfterValidator, Field

from core.schemas import InModel, OutModel
from modules.auth.models import BusinessType


def normalise_phone(value: str) -> str:
    """Indian mobile number -> 10 digits, so +91/91/0 spellings are one account."""
    match = re.fullmatch(r"(?:\+91|91|0)?([6-9][0-9]{9})", re.sub(r"[ -]", "", value))
    if match is None:
        raise ValueError("Enter a valid 10-digit Indian mobile number")
    return match.group(1)


Phone = Annotated[str, Field(max_length=20), AfterValidator(normalise_phone)]


class SendOtpIn(InModel):
    phone: Phone


class SendOtpOut(OutModel):
    message: str
    expires_in: int
    resend_after: int
    debug_otp: str | None = None


class VerifyOtpIn(InModel):
    phone: Phone
    otp: str = Field(pattern=r"^[0-9]{6}$")
    # The next three are only used when the phone number is new.
    name: str | None = Field(default=None, max_length=120)
    shop_name: str | None = Field(default=None, max_length=160)
    business_type: BusinessType | None = None


class RefreshIn(InModel):
    refresh_token: str


class UserOut(OutModel):
    id: str
    phone: str
    name: str | None


class ShopOut(OutModel):
    id: str
    name: str
    business_type: BusinessType
    phone: str | None
    address: str | None
    state: str | None
    gstin: str | None


class TokensOut(OutModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class LoginOut(TokensOut):
    user: UserOut
    shops: list[ShopOut]


class MeOut(OutModel):
    user: UserOut
    shops: list[ShopOut]
