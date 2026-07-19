# file: backend/app/api/auth.py
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import create_access_token, verify_password
from ..database import get_db
from ..dependencies import get_current_user
from ..models import Company, User

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    company_ogrn: str
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserMeResponse(BaseModel):
    id: str
    username: str
    full_name: str
    role: str
    position: str
    company_ogrn: str


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Company).where(
            Company.ogrn == body.company_ogrn,
            Company.is_active == True,
        )
    )
    company = result.scalar_one_or_none()
    if company is None:
        raise HTTPException(status_code=401, detail="Неверные учётные данные")

    result = await db.execute(
        select(User).where(
            User.company_ogrn == body.company_ogrn,
            User.username == body.username,
        )
    )
    user = result.scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Неверные учётные данные")

    if not user.is_active:
        raise HTTPException(status_code=401, detail="Неверные учётные данные")

    token = create_access_token(
        data={
            "sub": str(user.id),
            "role": user.role.value,
            "company_ogrn": user.company_ogrn,
        }
    )
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserMeResponse)
async def me(current_user: User = Depends(get_current_user)):
    return UserMeResponse(
        id=str(current_user.id),
        username=current_user.username,
        full_name=current_user.full_name,
        role=current_user.role.value,
        position=current_user.position,
        company_ogrn=current_user.company_ogrn,
    )
