from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: str
    is_active: bool
    created_at: datetime


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=256)
    role: str = "member"


class UserUpdate(BaseModel):
    password: str | None = Field(default=None, min_length=8, max_length=256)
    role: str | None = None
    is_active: bool | None = None


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    repo_url: str
    branch: str = "main"
    slug: str | None = None
    target_dir: str | None = None
    domain: str | None = None
    upstream_port: int = 3000
    upstream_service: str | None = None
    db_url: str | None = None


class ProjectUpdate(BaseModel):
    name: str | None = None
    repo_url: str | None = None
    branch: str | None = None
    target_dir: str | None = None
    domain: str | None = None
    upstream_port: int | None = None
    upstream_service: str | None = None
    db_url: str | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    repo_url: str
    branch: str
    target_dir: str
    domain: str | None
    upstream_port: int
    upstream_service: str | None
    upstream_container: str | None
    db_url: str | None
    status: str
    last_deploy_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DeployIn(BaseModel):
    branch: str | None = None
    reset_db: bool = False
    wipe_volumes: bool = False


class DeploymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    user_id: int | None
    repo_url: str
    branch: str
    action: str
    reset_db: bool
    wipe_volumes: bool
    status: str
    commit_sha: str | None
    started_at: datetime
    finished_at: datetime | None


class TemplateIn(BaseModel):
    content: str
