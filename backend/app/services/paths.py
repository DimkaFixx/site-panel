from pathlib import Path

from ..config import settings


def project_root() -> Path:
    """The single project's checkout location: DEPLOY_ROOT itself."""
    return settings.deploy_root_resolved
