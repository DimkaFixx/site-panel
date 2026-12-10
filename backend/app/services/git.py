import os
import shutil
import time
from pathlib import Path

from ..config import settings
from .commands import Emit, run_capture, run_stream


def normalize_repo(url: str) -> str:
    value = (url or "").strip().lower()
    value = value.rstrip("/")
    if value.endswith(".git"):
        value = value[:-4]
    return value


def is_git_repo(path: Path) -> bool:
    return (path / ".git").exists()


async def get_origin(path: Path) -> str:
    if not is_git_repo(path):
        return ""
    code, out = await run_capture(
        ["git", "remote", "get-url", "origin"], cwd=str(path), check=False
    )
    return out.strip() if code == 0 else ""


async def classify(path: Path, repo_url: str) -> str:
    if not path.exists():
        return "clone"
    if not is_git_repo(path):
        return "wipe" if any(path.iterdir()) else "clone"
    origin = await get_origin(path)
    if not origin:
        return "clone"
    return "pull" if normalize_repo(origin) == normalize_repo(repo_url) else "wipe"


async def clone(repo_url: str, branch: str, target: Path, emit: Emit) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    await run_stream(
        [
            "git",
            "clone",
            "--branch",
            branch,
            "--single-branch",
            repo_url,
            str(target),
        ],
        cwd=str(target.parent),
        emit=emit,
        timeout=settings.deploy_timeout,
    )


async def update(branch: str, target: Path, emit: Emit) -> None:
    await run_stream(
        [
            "git",
            "fetch",
            "--prune",
            "origin",
            "+refs/heads/*:refs/remotes/origin/*",
        ],
        cwd=str(target),
        emit=emit,
    )
    await run_stream(
        # Clones created with --single-branch only fetch their original branch.
        # Fetching all heads above makes a changed project branch available here.
        # -B also repairs stale local branch refs and sets the upstream explicitly.
        ["git", "checkout", "-B", branch, f"origin/{branch}"],
        cwd=str(target),
        emit=emit,
    )
    await run_stream(
        ["git", "reset", "--hard", f"origin/{branch}"], cwd=str(target), emit=emit
    )


async def commit_sha(target: Path) -> str:
    code, out = await run_capture(
        ["git", "rev-parse", "HEAD"], cwd=str(target), check=False
    )
    return out.strip() if code == 0 else ""


_ENV_EXAMPLES = {
    ".env.example",
    ".env.sample",
    ".env.template",
    ".env.dist",
}
_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}


def _collect_env_files(target: Path) -> dict[str, bytes]:
    preserved: dict[str, bytes] = {}
    for root, dirs, files in os.walk(target):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for name in files:
            if name in _ENV_EXAMPLES:
                continue
            if name == ".env" or name.startswith(".env."):
                path = Path(root) / name
                preserved[str(path.relative_to(target))] = path.read_bytes()
    return preserved


async def wipe(
    repo_url: str,
    branch: str,
    target: Path,
    emit: Emit,
    down,
) -> None:
    """Full re-clone. Preserves .env files (recursively) from the previous checkout."""
    await down()

    preserved: dict[str, bytes] = {}
    old = target.with_name(f"{target.name}.__old__{int(time.time())}")

    if target.exists():
        preserved = _collect_env_files(target)
        target.rename(old)
        await emit(f"Previous checkout moved to {old.name}")

    try:
        await clone(repo_url, branch, target, emit)
        for name, data in preserved.items():
            destination = target / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            await emit(f"Restored {name}")
        if old.exists():
            shutil.rmtree(old, ignore_errors=True)
    except Exception:
        shutil.rmtree(target, ignore_errors=True)
        if old.exists():
            old.rename(target)
        raise


async def list_remote_branches(repo_url: str) -> list[str]:
    code, out = await run_capture(
        ["git", "ls-remote", "--heads", repo_url], cwd="/tmp", check=False
    )
    if code != 0:
        raise ValueError(out or "Failed to list remote branches")
    branches: list[str] = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) != 2:
            continue
        ref = parts[1].strip()
        if ref.startswith("refs/heads/"):
            branches.append(ref[len("refs/heads/") :])
    return sorted(branches)
