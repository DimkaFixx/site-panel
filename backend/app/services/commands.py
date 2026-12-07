import asyncio
import os
import shlex
from typing import Awaitable, Callable

from ..config import settings
from ..security import redact_url

Emit = Callable[[str], Awaitable[None]]


class CommandError(Exception):
    pass


def build_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    # SSH is not part of the deployment contract. Ignore any ambient value so
    # a leftover GIT_SSH_COMMAND line in .env has no effect on git commands.
    env.pop("GIT_SSH_COMMAND", None)
    if extra:
        env.update({k: str(v) for k, v in extra.items()})
    return env


async def run_stream(
    cmd: list[str],
    cwd: str,
    emit: Emit,
    env_extra: dict[str, str] | None = None,
    timeout: int | None = None,
) -> None:
    await emit("$ " + " ".join(shlex.quote(redact_url(c)) for c in cmd))
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=cwd,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        env=build_env(env_extra),
    )

    async def pump() -> None:
        assert proc.stdout is not None
        async for raw in proc.stdout:
            line = raw.decode("utf-8", errors="replace").rstrip("\n")
            await emit(line)

    try:
        await asyncio.wait_for(pump(), timeout=timeout or settings.deploy_timeout)
    except asyncio.TimeoutError as exc:
        proc.kill()
        await proc.wait()
        raise CommandError(f"Command timed out: {' '.join(cmd)}") from exc

    code = await proc.wait()
    if code != 0:
        raise CommandError(f"Command failed with exit code {code}: {' '.join(cmd)}")


async def run_capture(
    cmd: list[str],
    cwd: str,
    env_extra: dict[str, str] | None = None,
    check: bool = True,
) -> tuple[int, str]:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=cwd,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=build_env(env_extra),
    )
    stdout, stderr = await proc.communicate()
    out = stdout.decode("utf-8", errors="replace")
    err = stderr.decode("utf-8", errors="replace")
    code = await proc.wait()
    if check and code != 0:
        raise CommandError(err.strip() or f"Command failed: {' '.join(cmd)}")
    return code, (out + err).strip()
