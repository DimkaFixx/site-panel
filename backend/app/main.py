import logging
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import select
from starlette.requests import Request

from .config import settings
from .db import async_session, init_db
from .models import Deployment, Project, Setting, User, utcnow
from .routers import (
    audit,
    auth,
    deployments,
    projects,
    settings as settings_router,
    users,
)
from .security import (
    hash_password,
    is_valid_branch,
    is_valid_repo_url,
    slugify,
    verify_password,
)
from .services.template import default_template

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 1_000_000


async def _reset_stale_state() -> None:
    """Mark deployments interrupted by a restart as failed."""
    async with async_session() as session:
        projects = await session.exec(
            select(Project).where(Project.status.in_(["deploying", "stopping"]))
        )
        for project in projects.all():
            project.status = "error"
            project.updated_at = utcnow()
            session.add(project)

        deployments = await session.exec(
            select(Deployment).where(Deployment.status == "running")
        )
        for deployment in deployments.all():
            deployment.status = "failed"
            deployment.finished_at = utcnow()
            session.add(deployment)

        await session.commit()


async def _ensure_env_admin(session) -> None:
    """Ensure the admin account from .env exists.

    Creates the user if it is missing. The password of an existing user is
    only overwritten when ADMIN_PASSWORD_SYNC=true.
    """
    username = (settings.admin_username or "").strip()
    password = settings.admin_password or ""
    if not username or not password:
        return

    result = await session.exec(select(User).where(User.username == username))
    user = result.first()

    if user is None:
        session.add(
            User(
                username=username,
                password_hash=hash_password(password),
                role="admin",
                is_active=True,
            )
        )
        return

    if not settings.admin_password_sync:
        return

    changed = False
    if not verify_password(user.password_hash, password):
        user.password_hash = hash_password(password)
        changed = True
    if user.role != "admin":
        user.role = "admin"
        changed = True
    if not user.is_active:
        user.is_active = True
        changed = True
    if changed:
        session.add(user)


async def _ensure_env_project(session) -> None:
    """Seed the single project from .env when the DB is empty."""
    repo_url = (settings.project_repo_url or "").strip()
    if not repo_url:
        return

    existing = await session.exec(select(Project))
    if existing.first():
        return

    if not is_valid_repo_url(repo_url):
        logger.warning(
            "PROJECT_REPO_URL is not a valid repository URL, skipping seed"
        )
        return

    name = (settings.project_name or "").strip() or "site"
    slug = slugify(name) or "site"
    branch = (settings.project_branch or "").strip() or "main"
    if not is_valid_branch(branch):
        branch = "main"

    session.add(
        Project(
            name=name,
            slug=slug,
            repo_url=repo_url,
            branch=branch,
        )
    )


async def _seed() -> None:
    async with async_session() as session:
        await _ensure_env_admin(session)
        await _ensure_env_project(session)
        template = await session.get(Setting, "agent_template")
        if not template:
            session.add(
                Setting(key="agent_template", value=default_template())
            )
        await session.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.deploy_root_resolved.mkdir(parents=True, exist_ok=True)
    await init_db()
    await _seed()
    await _reset_stale_state()
    yield


app = FastAPI(title="Site Admin", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def enforce_origin(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        length = request.headers.get("content-length")
        if length:
            try:
                too_large = int(length) > MAX_BODY_BYTES
            except ValueError:
                too_large = True
            if too_large:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Request body too large"},
                )
        origin = request.headers.get("origin")
        if origin:
            host = request.headers.get("host", "")
            parsed = urlparse(origin)
            allowed = {
                "localhost:5173",
                "127.0.0.1:5173",
            }
            if parsed.netloc not in allowed and parsed.netloc != host:
                return JSONResponse(
                    status_code=403, content={"detail": "Bad origin"}
                )
    return await call_next(request)


app.include_router(auth.router)
app.include_router(users.router)
app.include_router(projects.router)
app.include_router(deployments.router)
app.include_router(settings_router.router)
app.include_router(audit.router)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


def _find_frontend_dist() -> Path | None:
    candidates: list[Path] = []
    if settings.frontend_dist:
        candidates.append(Path(settings.frontend_dist))
    here = Path(__file__).resolve()
    candidates.append(here.parent.parent / "frontend_dist")
    candidates.append(here.parent.parent.parent / "frontend" / "dist")
    for candidate in candidates:
        if (candidate / "index.html").is_file():
            return candidate
    return None


_dist = _find_frontend_dist()
if _dist is not None:
    _dist_base = _dist.resolve()
    if (_dist_base / "assets").is_dir():
        app.mount(
            "/assets",
            StaticFiles(directory=_dist_base / "assets"),
            name="assets",
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        if "\x00" in full_path or full_path.startswith(("/", "\\")):
            return FileResponse(_dist_base / "index.html")
        candidate = (_dist_base / full_path).resolve()
        if candidate.is_relative_to(_dist_base) and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_dist_base / "index.html")
