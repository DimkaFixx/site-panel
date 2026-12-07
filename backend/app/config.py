from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    admin_username: str = "admin"
    admin_password: str = "admin12345"
    admin_password_sync: bool = False

    deploy_root: Path = Path("./deployments")
    proxy_network: str = "proxy_net"
    panel_container_name: str = "sites-admin-panel-1"
    panel_internal_port: int = 80

    # Internal Caddy container in front of the panel. The server gateway
    # proxies the panel domain to this container.
    panel_caddy_container_name: str = "sites-admin-panel-caddy"

    # Fixed name of the deployed project's internal Caddy container. The
    # project compose file must use
    # `container_name: ${PROJECT_CADDY_CONTAINER_NAME}` so the server gateway
    # can be configured in advance.
    project_caddy_container_name: str = ""
    project_upstream_port: int = 80

    # Single project seeded from .env on first start (when the DB is empty).
    project_name: str = ""
    project_repo_url: str = ""
    project_branch: str = "main"

    # Target application database (Postgres) used by the "drop tables" button.
    database_url: str = ""
    # Panel's own metadata database (SQLite).
    panel_db_path: str = "./data/panel.db"

    session_secure: bool = False
    session_ttl_days: int = 7
    deploy_timeout: int = 1800
    public_base_url: str = ""
    frontend_dist: str = ""

    rate_limit_attempts: int = 8
    rate_limit_window: int = 300

    @property
    def deploy_root_resolved(self) -> Path:
        return self.deploy_root.expanduser().resolve()

    @property
    def project_caddy_name(self) -> str:
        return self.project_caddy_container_name or "project-caddy"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
