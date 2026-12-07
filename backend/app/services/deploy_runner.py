import asyncio

from ..config import settings
from ..db import async_session
from ..models import Deployment, Project, utcnow
from . import docker, git
from .db_reset import reset_postgres
from .paths import project_root


class LogBroker:
    def __init__(self) -> None:
        self.history: list[tuple[int, str]] = []
        self.seq = 0
        self.subscribers: set[asyncio.Queue] = set()
        self.done = False

    async def emit(self, line: str) -> None:
        self.seq += 1
        item = (self.seq, line)
        self.history.append(item)
        for queue in list(self.subscribers):
            try:
                queue.put_nowait(item)
            except asyncio.QueueFull:
                pass

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=5000)
        self.subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self.subscribers.discard(queue)

    async def finish(self) -> None:
        self.done = True
        for queue in list(self.subscribers):
            try:
                queue.put_nowait(None)
            except asyncio.QueueFull:
                pass


_brokers: dict[int, LogBroker] = {}
_locks: dict[int, asyncio.Lock] = {}
_tasks: set[asyncio.Task] = set()


def get_broker(deployment_id: int) -> LogBroker:
    return _brokers.setdefault(deployment_id, LogBroker())


def get_existing_broker(deployment_id: int) -> LogBroker | None:
    return _brokers.get(deployment_id)


def _project_lock(project_id: int) -> asyncio.Lock:
    lock = _locks.get(project_id)
    if lock is None:
        lock = asyncio.Lock()
        _locks[project_id] = lock
    return lock


def schedule(deployment_id: int) -> None:
    task = asyncio.create_task(run_deploy(deployment_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def schedule_stop(deployment_id: int) -> None:
    task = asyncio.create_task(run_stop(deployment_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def run_stop(deployment_id: int) -> None:
    broker = get_broker(deployment_id)

    async with async_session() as session:
        deployment = await session.get(Deployment, deployment_id)
        if deployment is None:
            return
        project = await session.get(Project, deployment.project_id)
        if project is None:
            deployment.status = "failed"
            deployment.log = "Project not found"
            deployment.finished_at = utcnow()
            await session.commit()
            await broker.finish()
            return

        lock = _project_lock(project.id)
        async with lock:
            project.status = "stopping"
            project.updated_at = utcnow()
            await session.commit()

            await broker.emit(
                f"Stop #{deployment.id} for project '{project.name}'"
            )

            try:
                if not docker.compose_file_exists(project):
                    raise RuntimeError(
                        "docker-compose.prod.yml not found in repository root."
                    )
                await docker.down(
                    project, broker.emit, remove_volumes=False, strict=True
                )
                deployment.status = "success"
                project.status = "stopped"
                await broker.emit("Project stopped")
            except Exception as exc:  # noqa: BLE001
                await broker.emit(f"ERROR: {exc}")
                deployment.status = "failed"
                project.status = "error"
            finally:
                deployment.log = "\n".join(line for _, line in broker.history)
                deployment.finished_at = utcnow()
                project.updated_at = utcnow()
                await session.commit()
                await broker.finish()


async def run_deploy(deployment_id: int) -> None:
    broker = get_broker(deployment_id)

    async with async_session() as session:
        deployment = await session.get(Deployment, deployment_id)
        if deployment is None:
            return
        project = await session.get(Project, deployment.project_id)
        if project is None:
            deployment.status = "failed"
            deployment.log = "Project not found"
            deployment.finished_at = utcnow()
            await session.commit()
            await broker.finish()
            return

        lock = _project_lock(project.id)
        if lock.locked():
            await broker.emit("ERROR: another deployment is already running")
            deployment.status = "failed"
            deployment.log = "\n".join(line for _, line in broker.history)
            deployment.finished_at = utcnow()
            project.status = "error"
            project.updated_at = utcnow()
            await session.commit()
            await broker.finish()
            return

        async with lock:
            project.status = "deploying"
            project.updated_at = utcnow()
            await session.commit()

            await broker.emit(
                f"Deployment #{deployment.id} for project '{project.name}'"
            )
            await broker.emit(
                f"Repository: {deployment.repo_url} @ {deployment.branch}"
            )

            try:
                target = project_root(project)

                action = await git.classify(target, deployment.repo_url)
                deployment.action = action

                if action == "clone":
                    await broker.emit("Action: fresh clone")
                    await git.clone(
                        deployment.repo_url, deployment.branch, target, broker.emit
                    )
                elif action == "pull":
                    await broker.emit("Action: update (fetch + hard reset)")
                    await git.update(deployment.branch, target, broker.emit)
                else:
                    await broker.emit(
                        "Action: repository changed -> full wipe + clone"
                    )

                    async def _down() -> None:
                        await docker.down(
                            project,
                            broker.emit,
                            remove_volumes=deployment.wipe_volumes,
                        )

                    await git.wipe(
                        deployment.repo_url,
                        deployment.branch,
                        target,
                        broker.emit,
                        _down,
                    )

                deployment.commit_sha = await git.commit_sha(target)
                if deployment.commit_sha:
                    await broker.emit(f"Commit: {deployment.commit_sha}")

                if deployment.reset_db:
                    await broker.emit("Database reset: dropping all tables...")
                    await reset_postgres(project.db_url or settings.database_url)
                    await broker.emit("Database reset complete")
                else:
                    await broker.emit("Database reset: skipped")

                if not docker.compose_file_exists(project):
                    raise RuntimeError(
                        "docker-compose.prod.yml not found in repository root. "
                        "See the Template page for the required project structure."
                    )

                await docker.pull(project, broker.emit)
                await docker.up(project, broker.emit)
                await docker.verify_container(project, broker.emit)

                await broker.emit(
                    f"Caddy upstream: {settings.project_caddy_name}:"
                    f"{settings.project_upstream_port}"
                )

                deployment.status = "success"
                project.status = "active"
                await broker.emit("Deployment finished successfully")
            except Exception as exc:  # noqa: BLE001
                await broker.emit(f"ERROR: {exc}")
                deployment.status = "failed"
                project.status = "error"
            finally:
                deployment.log = "\n".join(line for _, line in broker.history)
                deployment.finished_at = utcnow()
                project.last_deploy_at = utcnow()
                project.updated_at = utcnow()
                await session.commit()
                await broker.finish()
