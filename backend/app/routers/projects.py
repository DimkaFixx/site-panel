import hashlib
import os
import stat
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from ..config import settings
from ..db import get_session
from ..deps import get_current_user, require_admin
from ..models import Project, User, utcnow
from ..schemas import BranchesIn, ProjectEnvIn, ProjectOut, ProjectUpdate
from ..security import is_valid_branch, is_valid_repo_url, redact_url
from ..services import audit, git
from ..services.paths import ENV_FILE, project_root, repo_dir_name

router = APIRouter(prefix="/api/projects", tags=["projects"])

MAX_ENV_BYTES = 512_000


async def _get_project(session: AsyncSession, project_id: int) -> Project:
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def _project_root_checked(project: Project) -> Path:
    base = settings.deploy_root_resolved.resolve()
    root = project_root(project).resolve()
    if root != base and not root.is_relative_to(base):
        raise HTTPException(
            status_code=400, detail="Project path is outside DEPLOY_ROOT"
        )
    return root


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
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Project:
    project = await _get_project(session, project_id)
    changes: dict[str, dict[str, object]] = {}
    repo_changed = False

    if payload.repo_url is not None:
        new_repo = payload.repo_url.strip()
        if new_repo and not is_valid_repo_url(new_repo):
            raise HTTPException(status_code=400, detail="Invalid repository URL")
        if new_repo != project.repo_url:
            changes["repo_url"] = {
                "from": redact_url(project.repo_url),
                "to": redact_url(new_repo),
            }
            repo_changed = True
        project.repo_url = new_repo
    if payload.branch is not None:
        if not is_valid_branch(payload.branch):
            raise HTTPException(status_code=400, detail="Invalid branch name")
        if payload.branch != project.branch:
            changes["branch"] = {"from": project.branch, "to": payload.branch}
        project.branch = payload.branch
    elif repo_changed and project.repo_url:
        project.branch = "main"

    name = (payload.name or "").strip()
    if name:
        if name != project.name:
            changes["name"] = {"from": project.name, "to": name}
        project.name = name
    elif repo_changed and project.repo_url:
        derived = repo_dir_name(project.repo_url)
        if derived != project.name:
            changes["name"] = {"from": project.name, "to": derived}
        project.name = derived
    if payload.db_url is not None:
        new_db = payload.db_url or None
        if new_db != project.db_url:
            changes["db_url"] = {
                "from": redact_url(project.db_url or ""),
                "to": redact_url(new_db or ""),
            }
        project.db_url = new_db

    project.updated_at = utcnow()
    session.add(project)
    await session.commit()
    await session.refresh(project)

    if changes:
        await audit.record(
            session,
            user=user,
            action="project.update",
            target=f"project:{project.id}",
            details=changes,
            request=request,
        )
        await session.commit()

    return project


@router.get("/{project_id}/env")
async def read_project_env(
    project_id: int,
    response: Response,
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    project = await _get_project(session, project_id)
    root = _project_root_checked(project)
    path = root / ENV_FILE

    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"

    if not root.is_dir():
        return {
            "exists": False,
            "cloned": False,
            "content": "",
            "path": str(path),
        }

    try:
        st = path.lstat()
    except FileNotFoundError:
        return {
            "exists": False,
            "cloned": True,
            "content": "",
            "path": str(path),
        }

    if stat.S_ISLNK(st.st_mode):
        raise HTTPException(
            status_code=400, detail="Refusing to read a symlink"
        )
    if not stat.S_ISREG(st.st_mode):
        raise HTTPException(
            status_code=400, detail=".env is not a regular file"
        )

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise HTTPException(
                status_code=400, detail=".env is not a regular file"
            )
        if st.st_size > MAX_ENV_BYTES:
            raise HTTPException(status_code=413, detail=".env is too large")
        with os.fdopen(fd, "r", encoding="utf-8", errors="replace") as handle:
            fd = -1
            content = handle.read()
    finally:
        if fd != -1:
            os.close(fd)

    return {
        "exists": True,
        "cloned": True,
        "content": content,
        "path": str(path),
    }


@router.put("/{project_id}/env")
async def write_project_env(
    project_id: int,
    payload: ProjectEnvIn,
    request: Request,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    project = await _get_project(session, project_id)
    root = _project_root_checked(project)
    if not root.is_dir():
        raise HTTPException(
            status_code=409,
            detail="Project is not cloned yet. Deploy it first.",
        )

    path = root / ENV_FILE
    try:
        st = path.lstat()
    except FileNotFoundError:
        st = None
    if st is not None:
        if stat.S_ISLNK(st.st_mode):
            raise HTTPException(
                status_code=400, detail="Refusing to write through a symlink"
            )
        if not stat.S_ISREG(st.st_mode):
            raise HTTPException(
                status_code=400, detail=".env is not a regular file"
            )

    data = payload.content.encode("utf-8")
    if len(data) > MAX_ENV_BYTES:
        raise HTTPException(status_code=413, detail=".env is too large")

    fd, tmp = tempfile.mkstemp(dir=str(root), prefix=".env.", suffix=".tmp")
    tmp_path = Path(tmp)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
        tmp_path = None
    finally:
        if fd != -1:
            os.close(fd)
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except FileNotFoundError:
                pass

    await audit.record(
        session,
        user=user,
        action="env.update",
        target=f"project:{project.id}",
        details={
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        },
        request=request,
    )
    await session.commit()

    return {"ok": True, "exists": True, "path": str(path)}


@router.post("/{project_id}/branches")
async def list_branches(
    project_id: int,
    payload: BranchesIn | None = None,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, list[str]]:
    project = await _get_project(session, project_id)
    repo_url = (
        payload.repo_url
        if payload is not None and payload.repo_url is not None
        else project.repo_url
    )
    repo_url = (repo_url or "").strip()
    if not repo_url:
        raise HTTPException(status_code=400, detail="Set repository URL first")
    if not is_valid_repo_url(repo_url):
        raise HTTPException(status_code=400, detail="Invalid repository URL")
    try:
        branches = await git.list_remote_branches(repo_url)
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
