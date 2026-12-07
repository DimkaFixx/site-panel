from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from ..config import settings
from ..db import get_session
from ..deps import get_current_user
from ..models import Project, User, utcnow
from ..schemas import ProjectOut, ProjectUpdate
from ..security import is_valid_branch, is_valid_repo_url
from ..services import git

router = APIRouter(prefix="/api/projects", tags=["projects"])


async def _get_project(session: AsyncSession, project_id: int) -> Project:
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.get("", response_model=list[ProjectOut])
async def list_projects(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[Project]:
    result = await session.exec(select(Project).order_by(Project.id.desc()))
    return list(result.all())


@router.get("/{project_id}", response_model=ProjectOut)
async def get_project(
    project_id: int,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Project:
    return await _get_project(session, project_id)


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: int,
    payload: ProjectUpdate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Project:
    project = await _get_project(session, project_id)

    if payload.repo_url is not None:
        if not is_valid_repo_url(payload.repo_url):
            raise HTTPException(status_code=400, detail="Invalid repository URL")
        project.repo_url = payload.repo_url.strip()
    if payload.branch is not None:
        if not is_valid_branch(payload.branch):
            raise HTTPException(status_code=400, detail="Invalid branch name")
        project.branch = payload.branch
    if payload.name is not None:
        project.name = payload.name
    if payload.db_url is not None:
        project.db_url = payload.db_url or None

    project.updated_at = utcnow()
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return project


@router.post("/{project_id}/branches")
async def list_branches(
    project_id: int,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, list[str]]:
    project = await _get_project(session, project_id)
    try:
        branches = await git.list_remote_branches(project.repo_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"branches": branches}


@router.get("/{project_id}/caddy")
async def caddy_upstream(
    project_id: int,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    await _get_project(session, project_id)
    upstream = (
        f"{settings.project_caddy_name}:{settings.project_upstream_port}"
    )
    return {
        "upstream": upstream,
        "reverse_proxy": f"reverse_proxy {upstream}",
    }
