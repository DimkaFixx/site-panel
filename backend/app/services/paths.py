import re
from pathlib import Path

from ..config import settings
from ..models import Project

COMPOSE_FILE = "docker-compose.prod.yml"
ENV_FILE = ".env"

_SAFE_DIR_RE = re.compile(r"[^A-Za-z0-9._-]+")


def repo_dir_name(repo_url: str) -> str:
    """Folder name for a checkout, derived from the repository URL."""
    value = (repo_url or "").strip().rstrip("/")
    if value.endswith(".git"):
        value = value[:-4]
    name = re.split(r"[/\\:]", value)[-1] if value else ""
    name = _SAFE_DIR_RE.sub("-", name).strip(".-_")
    return name[:64] or "project"


def looks_like_project(path: Path) -> bool:
    return (path / ".git").exists() or (path / COMPOSE_FILE).is_file()


def project_root(project: Project) -> Path:
    """The project's checkout location: DEPLOY_ROOT/<repo>, or legacy DEPLOY_ROOT."""
    base = settings.deploy_root_resolved
    derived = base / repo_dir_name(project.repo_url)
    if derived.exists():
        return derived
    if looks_like_project(base):
        return base
    return derived
