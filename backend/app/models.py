from datetime import datetime

from pydantic import NaiveDatetime
from sqlalchemy import Column, Text
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.utcnow()


class User(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    password_hash: str
    role: str = Field(default="member")  # admin | member
    is_active: bool = Field(default=True)
    created_at: NaiveDatetime = Field(default_factory=utcnow)


class Session(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    token_hash: str = Field(index=True, unique=True)
    expires_at: NaiveDatetime
    created_at: NaiveDatetime = Field(default_factory=utcnow)


class Project(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    slug: str = Field(index=True, unique=True)
    repo_url: str = Field(default="")
    branch: str = Field(default="main")
    db_url: str | None = Field(default=None)
    status: str = Field(default="idle")  # idle | deploying | active | error
    last_deploy_at: NaiveDatetime | None = Field(default=None)
    created_at: NaiveDatetime = Field(default_factory=utcnow)
    updated_at: NaiveDatetime = Field(default_factory=utcnow)


class Deployment(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    user_id: int | None = Field(default=None, foreign_key="user.id")
    repo_url: str
    branch: str
    action: str = Field(default="clone")  # clone | pull | wipe | stop
    reset_db: bool = Field(default=False)
    wipe_volumes: bool = Field(default=False)
    status: str = Field(default="running")  # running | success | failed
    commit_sha: str | None = Field(default=None)
    log: str | None = Field(default=None, sa_column=Column(Text))
    started_at: NaiveDatetime = Field(default_factory=utcnow)
    finished_at: NaiveDatetime | None = Field(default=None)


class AuditLog(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, index=True)
    username: str = Field(default="")
    action: str = Field(index=True)
    target: str = Field(default="")
    details: str = Field(default="", sa_column=Column(Text))
    ip: str | None = Field(default=None)
    created_at: NaiveDatetime = Field(default_factory=utcnow)


class Setting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: str = Field(sa_column=Column(Text))
