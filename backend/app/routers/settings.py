from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from ..config import settings
from ..db import get_session
from ..deps import get_current_user, require_admin
from ..models import Setting, User
from ..schemas import TemplateIn
from ..services.template import default_template

router = APIRouter(prefix="/api/settings", tags=["settings"])

TEMPLATE_KEY = "agent_template"


@router.get("/template")
async def get_template(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    setting = await session.get(Setting, TEMPLATE_KEY)
    content = setting.value if setting else default_template()
    return {"content": content}


@router.put("/template")
async def update_template(
    payload: TemplateIn,
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    setting = await session.get(Setting, TEMPLATE_KEY)
    if setting:
        setting.value = payload.content
    else:
        setting = Setting(key=TEMPLATE_KEY, value=payload.content)
    session.add(setting)
    await session.commit()
    return {"content": setting.value}


@router.post("/template/reset")
async def reset_template(
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    content = default_template()
    setting = await session.get(Setting, TEMPLATE_KEY)
    if setting:
        setting.value = content
    else:
        setting = Setting(key=TEMPLATE_KEY, value=content)
    session.add(setting)
    await session.commit()
    return {"content": setting.value}


@router.get("/info")
async def get_info(_: User = Depends(get_current_user)) -> dict[str, object]:
    return {
        "deploy_root": str(settings.deploy_root_resolved),
        "proxy_network": settings.proxy_network,
        "panel_container_name": settings.panel_container_name,
        "panel_internal_port": settings.panel_internal_port,
        "panel_caddy_container_name": settings.panel_caddy_container_name,
        "project_caddy_container_name": settings.project_caddy_name,
        "project_upstream_port": settings.project_upstream_port,
        "database_configured": bool(settings.database_url),
    }
