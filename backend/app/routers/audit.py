from fastapi import APIRouter, Depends
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from ..db import get_session
from ..deps import require_admin
from ..models import AuditLog, User

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
async def list_audit(
    limit: int = 100,
    offset: int = 0,
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    result = await session.exec(
        select(AuditLog)
        .order_by(AuditLog.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return [
        {
            "id": row.id,
            "user_id": row.user_id,
            "username": row.username,
            "action": row.action,
            "target": row.target,
            "details": row.details,
            "ip": row.ip,
            "created_at": row.created_at,
        }
        for row in result.all()
    ]
