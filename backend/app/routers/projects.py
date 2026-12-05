import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from ..db import get_session
from ..deps import get_current_user
from ..models import Deployment, Project, User, utcnow
from ..schemas import ProjectCreate, ProjectOut, ProjectUpdate
from ..security import is_valid_branch, is_valid_repo_url, is_valid_slug, slugify
from ..services import docker, git
from ..services.paths import resolve_target

router = APIRouter(prefix="/api/projects", tags=["projects"])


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

    base_slug = payload.slug or slugify(payload.name) or f"project-{secrets.token_hex(3)}"
    if not is_valid_slug(base_slug):
        raise HTTPException(
            status_code=400,
            detail="Invalid slug. Use lowercase letters, digits and dashes.",
        )
    slug = await _unique_slug(session, base_slug)

    target_dir = payload.target_dir or slug
    try:
        resolve_target(target_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    project = Project(
        name=payload.name,
        slug=slug,
        repo_url=payload.repo_url.strip(),
        branch=payload.branch,
        target_dir=target_dir,
        domain=payload.domain,
        upstream_port=payload.upstream_port,
        upstream_service=payload.upstream_service,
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
    if payload.target_dir is not None:
        try:
            resolve_target(payload.target_dir)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        project.target_dir = payload.target_dir
    if payload.domain is not None:
        project.domain = payload.domain or None
    if payload.upstream_port is not None:
        project.upstream_port = payload.upstream_port
    if payload.upstream_service is not None:
        project.upstream_service = payload.upstream_service or None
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
async def caddy_snippet(
    project_id: int,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    project = await _get_project(session, project_id)
    upstream = project.upstream_container or f"{project.slug}-app-1"
    domain = project.domain or "example.com"
    snippet = (
        f"{domain} {{\n"
        f"    encode zstd gzip\n"
        f"    reverse_proxy {upstream}:{project.upstream_port}\n"
        f"}}\n"
    )
    return {"snippet": snippet, "upstream": f"{upstream}:{project.upstream_port}"}
