import json

from sqlmodel.ext.asyncio.session import AsyncSession

from ..models import AuditLog, User


async def record(
    session: AsyncSession,
    *,
    user: User | None,
    action: str,
    target: str = "",
    details: dict | None = None,
    request=None,
) -> None:
    ip = None
    if request is not None and getattr(request, "client", None) is not None:
        ip = request.client.host
    session.add(
        AuditLog(
            user_id=user.id if user else None,
            username=user.username if user else "",
            action=action,
            target=target,
            details=json.dumps(details or {}, ensure_ascii=False, default=str),
            ip=ip,
        )
    )
