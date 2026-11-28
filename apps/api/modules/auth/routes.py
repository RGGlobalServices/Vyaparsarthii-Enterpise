from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import get_user
from modules.auth.models import User
from modules.auth.schemas import LoginOut, MeOut, RefreshIn, SendOtpIn, SendOtpOut, TokensOut, VerifyOtpIn
from modules.auth.service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/send-otp", response_model=SendOtpOut)
async def send_otp(body: SendOtpIn, db: AsyncSession = Depends(get_db)):
    return await AuthService(db).send_otp(body.phone)


@router.post("/verify-otp", response_model=LoginOut)
async def verify_otp(body: VerifyOtpIn, db: AsyncSession = Depends(get_db)):
    return await AuthService(db).verify_otp(body)


@router.post("/refresh", response_model=TokensOut)
async def refresh(body: RefreshIn, db: AsyncSession = Depends(get_db)):
    return await AuthService(db).refresh(body.refresh_token)


@router.get("/me", response_model=MeOut)
async def me(user: User = Depends(get_user), db: AsyncSession = Depends(get_db)):
    return await AuthService(db).me(user)


@router.post("/logout", status_code=204)
async def logout(user: User = Depends(get_user), db: AsyncSession = Depends(get_db)):
    await AuthService(db).logout(user)
