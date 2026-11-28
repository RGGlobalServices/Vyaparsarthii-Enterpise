import hmac
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from core.auth import create_token, decode_token, generate_otp, hash_otp
from core.clock import now
from core.config import get_settings
from core.errors import AppError, Forbidden, TooManyRequests, Unauthorized, Unavailable
from modules.auth.models import OtpCode, Shop, User
from modules.auth.repository import AuthRepository
from modules.auth.schemas import LoginOut, MeOut, SendOtpOut, ShopOut, TokensOut, UserOut, VerifyOtpIn

# A number gets at most SEND_LIMIT codes and OTP_MAX_ATTEMPTS wrong guesses until it has had no new code
# for SEND_WINDOW_SECONDS. Resending never resets either count.
SEND_LIMIT = 5
SEND_WINDOW_SECONDS = 3600
# shortcut: OtpCode has no send counter, so OtpCode.attempts holds sends * _SEND_UNIT + wrong_guesses;
# split it into two columns the next time the model changes (needs OTP_MAX_ATTEMPTS < _SEND_UNIT).
_SEND_UNIT = 1000
INVALID_OTP = "Invalid or expired OTP"


def deliver_otp(phone: str, code: str) -> str | None:
    """Plug the SMS provider in here. Returns the code only when it may be shown to the caller."""
    if get_settings().OTP_DEBUG:
        return code
    raise Unavailable("SMS delivery is not configured")


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = AuthRepository(db)

    async def send_otp(self, phone: str) -> SendOtpOut:
        s = get_settings()
        await self.repo.lock_phone(phone)
        row = await self.repo.get_otp(phone)
        sends = wrong = 0
        if row is not None:
            quiet = (now() - row.last_sent_at).total_seconds()
            if quiet < s.OTP_RESEND_SECONDS:
                raise TooManyRequests("Please wait before requesting another OTP")
            if quiet < SEND_WINDOW_SECONDS:
                sends, wrong = divmod(row.attempts, _SEND_UNIT)
                if sends >= SEND_LIMIT or wrong >= s.OTP_MAX_ATTEMPTS:
                    raise TooManyRequests("Too many OTP requests or attempts. Try again later")
        code = generate_otp()
        debug_otp = deliver_otp(phone, code)  # raises before anything is stored
        if row is None:
            row = OtpCode(phone=phone)
            self.db.add(row)
        row.code_hash = hash_otp(phone, code)
        row.expires_at = now() + timedelta(seconds=s.OTP_TTL_SECONDS)
        row.attempts = (sends + 1) * _SEND_UNIT + wrong
        row.last_sent_at = now()
        await self.db.commit()
        return SendOtpOut(
            message="OTP sent", expires_in=s.OTP_TTL_SECONDS, resend_after=s.OTP_RESEND_SECONDS,
            debug_otp=debug_otp,
        )

    async def verify_otp(self, body: VerifyOtpIn) -> LoginOut:
        row = await self.repo.get_otp(body.phone)
        if row is None or row.expires_at <= now():
            raise AppError(INVALID_OTP)
        if row.attempts % _SEND_UNIT >= get_settings().OTP_MAX_ATTEMPTS:
            raise TooManyRequests("Too many incorrect attempts. Try again later")
        if not hmac.compare_digest(row.code_hash, hash_otp(body.phone, body.otp)):
            row.attempts += 1  # safe: the row is locked
            await self.db.commit()  # must survive the error response
            raise AppError(INVALID_OTP)

        user = await self.repo.user_by_phone(body.phone)
        if user is None:
            if not body.shop_name or body.business_type is None:
                raise AppError("shop_name and business_type are required to create an account")
            user = User(phone=body.phone, name=body.name or None)
            self.db.add(user)
            await self.db.flush()
            self.db.add(Shop(owner_id=user.id, name=body.shop_name, business_type=body.business_type))
            await self.db.flush()
        elif not user.is_active:
            raise Forbidden("This account is disabled")
        await self.repo.delete_otp(body.phone)  # single use
        shops = await self.repo.shops_of(user.id)
        await self.db.commit()
        return LoginOut(**self._tokens(user).model_dump(), **self._profile(user, shops))

    async def refresh(self, token: str) -> TokensOut:
        # Stateless rotation: an older refresh token stays usable until it expires or the user logs out.
        claims = decode_token(token, "refresh")
        user = await self.repo.get_user(claims["sub"])
        if user is None or not user.is_active or user.token_version != claims.get("ver"):
            raise Unauthorized("Session is no longer valid")
        return self._tokens(user)

    async def me(self, user: User) -> MeOut:
        return MeOut(**self._profile(user, await self.repo.shops_of(user.id)))

    async def logout(self, user: User) -> None:
        await self.repo.bump_token_version(user.id)
        await self.db.commit()

    @staticmethod
    def _tokens(user: User) -> TokensOut:
        return TokensOut(
            access_token=create_token(user.id, user.token_version, "access"),
            refresh_token=create_token(user.id, user.token_version, "refresh"),
        )

    @staticmethod
    def _profile(user: User, shops: list[Shop]) -> dict:
        return {"user": UserOut.model_validate(user), "shops": [ShopOut.model_validate(s) for s in shops]}
