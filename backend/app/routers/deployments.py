import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import select

from ..db import async_session, get_session
from ..deps import get_current_user
from ..models import Deployment, Project, User, utcnow
from ..schemas import DeployIn, DeploymentOut
from ..security import is_valid_branch
from ..services.deploy_runner import get_existing_broker, schedule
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

    branch = payload.branch or project.branch
    if not is_valid_branch(branch):
        raise HTTPException(status_code=400, detail="Invalid branch name")

    if project.status == "deploying":
        raise HTTPException(
            status_code=409, detail="A deployment is already running"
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
