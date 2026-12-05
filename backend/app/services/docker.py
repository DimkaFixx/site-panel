import json
from pathlib import Path

from ..models import Project
from .commands import CommandError, Emit, run_capture, run_stream
from .paths import resolve_target

COMPOSE_FILE = "docker-compose.prod.yml"


def target_of(project: Project) -> Path:
    return resolve_target(project.target_dir)


def compose_cmd(project: Project, *args: str) -> list[str]:
    return [
        "docker",
        "compose",
        "-p",
        project.slug,
        "-f",
        COMPOSE_FILE,
        *args,
    ]


def compose_file_exists(project: Project) -> bool:
    return (target_of(project) / COMPOSE_FILE).is_file()


async def down(
    project: Project, emit: Emit, remove_volumes: bool = False
) -> None:
    target = target_of(project)
    if not target.exists():
        return
    args = ["down", "--remove-orphans"]
    if remove_volumes:
        args.append("-v")
    try:
        await run_stream(
            compose_cmd(project, *args), cwd=str(target_of(project)), emit=emit
        )
    except CommandError as exc:
        await emit(f"warning: compose down failed (ignored): {exc}")


async def pull(project: Project, emit: Emit) -> None:
    try:
        await run_stream(
            compose_cmd(project, "pull", "--ignore-buildable"),
            cwd=str(target_of(project)),
            emit=emit,
        )
    except CommandError as exc:
        await emit(f"warning: compose pull failed (continuing): {exc}")


async def up(project: Project, emit: Emit) -> None:
    await run_stream(
        compose_cmd(project, "up", "-d", "--build", "--remove-orphans"),
        cwd=str(target_of(project)),
        emit=emit,
    )


def _parse_ps(out: str) -> list[dict]:
    out = out.strip()
    if not out:
        return []
    try:
        parsed = json.loads(out)
        if isinstance(parsed, dict):
            return [parsed]
        if isinstance(parsed, list):
            return [e for e in parsed if isinstance(e, dict)]
    except json.JSONDecodeError:
        entries = []
        for line in out.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return entries
    return []


async def detect_upstream(
    project: Project, emit: Emit
) -> tuple[str | None, int | None]:
    code, out = await run_capture(
        compose_cmd(project, "ps", "--format", "json"),
        cwd=str(target_of(project)),
        check=False,
    )
    if code != 0:
        await emit(f"warning: could not inspect containers: {out}")
        return None, None

    entries = _parse_ps(out)
    if not entries:
        return None, None

    running = [
        e
        for e in entries
        if str(e.get("State", "")).lower() == "running"
        or str(e.get("Status", "")).lower().startswith("up")
    ]
    pool = running or entries

    chosen = None
    if project.upstream_service:
        for entry in pool:
            if entry.get("Service") == project.upstream_service:
                chosen = entry
                break

    if chosen is None:
        preferred = {"app", "web", "frontend", "api", "backend", "server"}

        def score(entry: dict) -> int:
            value = 0
            if entry.get("Publishers"):
                value += 2
            if str(entry.get("Service", "")).lower() in preferred:
                value += 3
            return value

        chosen = max(pool, key=score)

    name = chosen.get("Name") or chosen.get("Names")
    if isinstance(name, list):
        name = name[0] if name else None

    port = None
    for publisher in chosen.get("Publishers") or []:
        target_port = publisher.get("TargetPort")
        if target_port:
            port = int(target_port)
            break

    return name, port
