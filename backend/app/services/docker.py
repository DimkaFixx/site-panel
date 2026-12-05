from pathlib import Path

from ..config import settings
from ..models import Project
from .commands import CommandError, Emit, run_capture, run_stream
from .paths import project_root

COMPOSE_FILE = "docker-compose.prod.yml"


def target_of(project: Project) -> Path:
    return project_root()


def compose_env() -> dict[str, str]:
    name = settings.project_caddy_name
    return {
        "PROJECT_CADDY_CONTAINER_NAME": name,
        # Legacy alias for compose files written against the old contract.
        "PROJECT_CONTAINER_NAME": name,
    }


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
            compose_cmd(project, *args),
            cwd=str(target_of(project)),
            emit=emit,
            env_extra=compose_env(),
        )
    except CommandError as exc:
        await emit(f"warning: compose down failed (ignored): {exc}")


async def pull(project: Project, emit: Emit) -> None:
    try:
        await run_stream(
            compose_cmd(project, "pull", "--ignore-buildable"),
            cwd=str(target_of(project)),
            emit=emit,
            env_extra=compose_env(),
        )
    except CommandError as exc:
        await emit(f"warning: compose pull failed (continuing): {exc}")


async def up(project: Project, emit: Emit) -> None:
    await run_stream(
        compose_cmd(project, "up", "-d", "--build", "--remove-orphans"),
        cwd=str(target_of(project)),
        emit=emit,
        env_extra=compose_env(),
    )


async def verify_container(project: Project, emit: Emit) -> None:
    name = settings.project_caddy_name
    code, out = await run_capture(
        [
            "docker",
            "inspect",
            "-f",
            "{{.State.Running}}|{{range $k,$v := .NetworkSettings.Networks}}"
            "{{$k}} {{end}}",
            name,
        ],
        cwd=str(target_of(project)),
        check=False,
    )
    if code != 0:
        raise RuntimeError(
            f"Container '{name}' does not exist. The project's "
            "docker-compose.prod.yml must define a caddy service with "
            "container_name: ${PROJECT_CADDY_CONTAINER_NAME}, listening on "
            f"port {settings.project_upstream_port}."
        )

    running, _, networks = out.strip().partition("|")
    if running.lower() != "true":
        raise RuntimeError(f"Container '{name}' is not running.")
    if settings.proxy_network not in networks.split():
        raise RuntimeError(
            f"Container '{name}' is not connected to "
            f"'{settings.proxy_network}'. Add the external network to the "
            "project's caddy service."
        )
    await emit(
        f"Verified container '{name}' is running on "
        f"'{settings.proxy_network}'"
    )
