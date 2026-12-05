import asyncio
import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from ..config import settings
from ..db import get_session
from ..deps import get_current_user
from ..models import Deployment, Project, User, utcnow
from ..schemas import BranchListIn, ProjectCreate, ProjectOut, ProjectUpdate
from ..security import is_valid_branch, is_valid_repo_url, is_valid_slug, slugify
from ..services import docker, git

router = APIRouter(prefix="/api/projects", tags=["projects"])

# This panel is single-project: serialize creation to avoid a race where two
# concurrent requests both pass the "no project yet" check.
_create_lock = asyncio.Lock()


async def _unique_slug(session: AsyncSession, base: str) -> str:
    candidate = base
    for _ in range(50):
        result = await session.exec(select(Project).where(Project.slug == candidate))
        if not result.first():
            return candidate
        candidate = f"{base[:34]}-{secrets.token_hex(2)}"
    return f"{base[:30]}-{secrets.token_hex(4)}"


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


@router.post("", response_model=ProjectOut)
async def create_project(
    payload: ProjectCreate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Project:
    if not is_valid_repo_url(payload.repo_url):
        raise HTTPException(status_code=400, detail="Invalid repository URL")
    if not is_valid_branch(payload.branch):
        raise HTTPException(status_code=400, detail="Invalid branch name")

    base_slug = slugify(payload.name) or f"project-{secrets.token_hex(3)}"
    if not is_valid_slug(base_slug):
        raise HTTPException(
            status_code=400,
            detail="Invalid slug. Use lowercase letters, digits and dashes.",
        )
    slug = await _unique_slug(session, base_slug)

    async with _create_lock:
        existing = await session.exec(select(Project))
        if existing.first():
            raise HTTPException(
                status_code=409,
                detail="Панель рассчитана на один проект",
            )

        project = Project(
            name=payload.name,
            slug=slug,
            repo_url=payload.repo_url.strip(),
            branch=payload.branch,
            db_url=payload.db_url,
        )
        session.add(project)
        await session.commit()
        await session.refresh(project)
        return project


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


@router.delete("/{project_id}")
async def delete_project(
    project_id: int,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, bool]:
    project = await _get_project(session, project_id)

    async def _emit(_line: str) -> None:
        return None

    await docker.down(project, _emit)

    deployments = await session.exec(
        select(Deployment).where(Deployment.project_id == project.id)
    )
    for deployment in deployments.all():
        await session.delete(deployment)
    await session.delete(project)
    await session.commit()
    return {"ok": True}


@router.post("/branches")
async def preview_branches(
    payload: BranchListIn,
    _: User = Depends(get_current_user),
) -> dict[str, list[str]]:
    if not is_valid_repo_url(payload.repo_url):
        raise HTTPException(status_code=400, detail="Invalid repository URL")
    try:
        branches = await git.list_remote_branches(payload.repo_url.strip())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"branches": branches}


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
        f"{settings.project_container_name}:{settings.project_upstream_port}"
    )
    return {
        "upstream": upstream,
        "reverse_proxy": f"reverse_proxy {upstream}",
    }
