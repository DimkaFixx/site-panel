import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlmodel import select

from ..db import async_session, get_session
from ..deps import get_current_user
from ..models import Deployment, Project, User, utcnow
from ..schemas import DeployIn, DeploymentOut
from ..security import is_valid_branch, is_valid_service_name
from ..services import docker
from ..services.deploy_runner import get_existing_broker, schedule, schedule_stop
from sqlmodel.ext.asyncio.session import AsyncSession

router = APIRouter(tags=["deployments"])


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post(
    "/api/projects/{project_id}/deploy", response_model=DeploymentOut
)
async def deploy_project(
    project_id: int,
    payload: DeployIn,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Deployment:
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if not (project.repo_url or "").strip():
        raise HTTPException(
            status_code=400,
            detail="Set the project repository URL before deploying",
        )

    if user.role != "admin":
        if payload.branch is not None and payload.branch != project.branch:
            raise HTTPException(
                status_code=403,
                detail="Only admins can deploy a different branch",
            )
        if payload.reset_db or payload.wipe_volumes:
            raise HTTPException(
                status_code=403,
                detail="Only admins can reset the database or wipe volumes",
            )

    if user.role == "admin":
        branch = payload.branch or project.branch
    else:
        branch = project.branch
    if not is_valid_branch(branch):
        raise HTTPException(status_code=400, detail="Invalid branch name")

    if project.status in {"deploying", "stopping"}:
        raise HTTPException(
            status_code=409, detail="Another operation is already running"
        )

    deployment = Deployment(
        project_id=project.id,
        user_id=user.id,
        repo_url=project.repo_url,
        branch=branch,
        reset_db=payload.reset_db,
        wipe_volumes=payload.wipe_volumes,
        status="running",
    )
    project.status = "deploying"
    project.updated_at = utcnow()
    session.add(deployment)
    session.add(project)
    await session.commit()
    await session.refresh(deployment)

    schedule(deployment.id)
    return deployment


@router.post(
    "/api/projects/{project_id}/stop", response_model=DeploymentOut
)
async def stop_project(
    project_id: int,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Deployment:
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.status in {"deploying", "stopping"}:
        raise HTTPException(
            status_code=409, detail="Another operation is already running"
        )

    if not docker.compose_file_exists(project):
        raise HTTPException(
            status_code=409,
            detail="Nothing to stop: docker-compose.prod.yml not found",
        )

    deployment = Deployment(
        project_id=project.id,
        user_id=user.id,
        repo_url=project.repo_url,
        branch=project.branch,
        action="stop",
        status="running",
    )
    project.status = "stopping"
    project.updated_at = utcnow()
    session.add(deployment)
    session.add(project)
    await session.commit()
    await session.refresh(deployment)

    schedule_stop(deployment.id)
    return deployment


@router.get(
    "/api/projects/{project_id}/deployments",
    response_model=list[DeploymentOut],
)
async def list_deployments(
    project_id: int,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[Deployment]:
    result = await session.exec(
        select(Deployment)
        .where(Deployment.project_id == project_id)
        .order_by(Deployment.id.desc())
    )
    return list(result.all())


@router.get("/api/projects/{project_id}/services")
async def list_project_services(
    project_id: int,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, list[str]]:
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not docker.compose_file_exists(project):
        raise HTTPException(
            status_code=409,
            detail="docker-compose.prod.yml not found",
        )
    try:
        services = await docker.list_services(project)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "services": [name for name in services if is_valid_service_name(name)]
    }


@router.get("/api/projects/{project_id}/logs")
async def project_container_logs(
    project_id: int,
    request: Request,
    service: str | None = None,
    tail: int = 200,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    project = await session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not docker.compose_file_exists(project):
        raise HTTPException(
            status_code=409,
            detail="Nothing to show: docker-compose.prod.yml not found",
        )

    if service:
        if not is_valid_service_name(service):
            raise HTTPException(status_code=400, detail="Unknown service")
        try:
            services = await docker.list_services(project)
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if service not in services:
            raise HTTPException(status_code=400, detail="Unknown service")

    tail = max(10, min(tail, 2000))

    async def event_stream():
        try:
            async for line in docker.stream_logs(project, service, tail):
                if await request.is_disconnected():
                    break
                yield _sse({"type": "log", "line": line})
        except Exception as exc:  # noqa: BLE001
            yield _sse({"type": "error", "line": str(exc)})
        yield _sse({"type": "end"})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/api/deployments/{deployment_id}", response_model=DeploymentOut)
async def get_deployment(
    deployment_id: int,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Deployment:
    deployment = await session.get(Deployment, deployment_id)
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return deployment


@router.get("/api/deployments/{deployment_id}/logs")
async def deployment_logs(
    deployment_id: int,
    _: User = Depends(get_current_user),
) -> StreamingResponse:
    async with async_session() as session:
        deployment = await session.get(Deployment, deployment_id)
        if not deployment:
            raise HTTPException(status_code=404, detail="Deployment not found")
        status = deployment.status
        stored_log = deployment.log or ""

    broker = get_existing_broker(deployment_id)

    async def event_stream():
        last_seq = 0
        if broker is not None:
            for seq, line in list(broker.history):
                if seq <= last_seq:
                    continue
                last_seq = seq
                yield _sse({"type": "log", "line": line})

        if broker is None or broker.done or status != "running":
            if last_seq == 0 and stored_log:
                for line in stored_log.splitlines():
                    yield _sse({"type": "log", "line": line})
            yield _sse({"type": "end"})
            return

        queue = broker.subscribe()
        try:
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=30)
                except asyncio.TimeoutError:
                    yield _sse({"type": "ping"})
                    continue
                if item is None:
                    break
                seq, line = item
                if seq <= last_seq:
                    continue
                last_seq = seq
                yield _sse({"type": "log", "line": line})
        finally:
            broker.unsubscribe(queue)
        yield _sse({"type": "end"})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
