from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from ..db import get_session
from ..deps import require_admin
from ..models import Session, User
from ..schemas import UserCreate, UserOut, UserUpdate
from ..security import hash_password

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=list[UserOut])
async def list_users(
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> list[User]:
    result = await session.exec(select(User).order_by(User.id))
    return list(result.all())


@router.post("", response_model=UserOut)
async def create_user(
    payload: UserCreate,
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> User:
    if payload.role not in {"admin", "member"}:
        raise HTTPException(status_code=400, detail="Invalid role")
    existing = await session.exec(select(User).where(User.username == payload.username))
    if existing.first():
        raise HTTPException(status_code=409, detail="Username already exists")
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: int,
    payload: UserUpdate,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> User:
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if payload.role is not None:
        if payload.role not in {"admin", "member"}:
            raise HTTPException(status_code=400, detail="Invalid role")
        user.role = payload.role
    if payload.is_active is not None:
        if not payload.is_active and user.id == admin.id:
            raise HTTPException(status_code=400, detail="Cannot disable yourself")
        user.is_active = payload.is_active
    if payload.password:
        user.password_hash = hash_password(payload.password)
        sessions = await session.exec(
            select(Session).where(Session.user_id == user.id)
        )
        for db_session in sessions.all():
            await session.delete(db_session)

    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@router.delete("/{user_id}")
async def delete_user(
    user_id: int,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict[str, bool]:
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    admins = await session.exec(select(User).where(User.role == "admin"))
    admin_list = list(admins.all())
    if user.role == "admin" and len(admin_list) <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete the last admin",
        )

    sessions = await session.exec(select(Session).where(Session.user_id == user.id))
    for db_session in sessions.all():
        await session.delete(db_session)
    await session.delete(user)
    await session.commit()
    return {"ok": True}
