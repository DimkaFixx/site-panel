from datetime import datetime

from fastapi import Depends, HTTPException, Request, status
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from .db import get_session
from .models import Session, User, utcnow
from .security import hash_token

SESSION_COOKIE = "panel_session"


async def get_current_user(
    request: Request, session: AsyncSession = Depends(get_session)
) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated"
        )
    result = await session.exec(
        select(Session).where(Session.token_hash == hash_token(token))
    )
    db_session = result.first()
    if not db_session or db_session.expires_at < utcnow():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired"
        )
    user = await session.get(User, db_session.user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User disabled"
        )
    return user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required"
        )
    return user


def session_expiry() -> datetime:
    from datetime import timedelta

    from .config import settings

    return utcnow() + timedelta(days=settings.session_ttl_days)
