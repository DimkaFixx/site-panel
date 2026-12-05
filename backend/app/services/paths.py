from pathlib import Path

from ..config import settings


def resolve_target(rel: str) -> Path:
    """Resolve a project target directory, guaranteeing it stays inside DEPLOY_ROOT."""
    rel = (rel or "").strip().strip("/")
    if not rel:
        raise ValueError("target_dir is required")
    root = settings.deploy_root_resolved
    candidate = (root / rel).resolve()
    if candidate == root:
        raise ValueError("target_dir must be a subdirectory of DEPLOY_ROOT")
    if root not in candidate.parents:
        raise ValueError("target_dir escapes DEPLOY_ROOT")
    return candidate
