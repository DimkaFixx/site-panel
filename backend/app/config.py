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

    # Fixed name of the deployed project's container. The project compose file
    # must use `container_name: ${PROJECT_CONTAINER_NAME}` so Caddy can be
    # configured in advance.
    project_container_name: str = "app"
    project_upstream_port: int = 80

    # Target application database (Postgres) used by the "drop tables" button.
    database_url: str = ""
    # Panel's own metadata database (SQLite).
    panel_db_path: str = "./data/panel.db"

    git_ssh_command: str = ""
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


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
