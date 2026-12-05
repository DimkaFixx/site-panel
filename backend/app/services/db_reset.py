import asyncpg

from ..config import settings


def normalize_postgres_url(url: str) -> str:
    url = url.replace("postgresql+asyncpg://", "postgresql://")
    url = url.replace("postgresql+psycopg://", "postgresql://")
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    return url


async def reset_postgres(url: str | None = None) -> None:
    """Drop all tables in the public schema without dropping the database itself."""
    target = url or settings.database_url
    if not target:
        raise ValueError("DATABASE_URL is not configured")

    conn = await asyncpg.connect(normalize_postgres_url(target), timeout=20)
    try:
        await conn.execute("DROP SCHEMA IF EXISTS public CASCADE")
        await conn.execute("CREATE SCHEMA public")
        await conn.execute("GRANT ALL ON SCHEMA public TO CURRENT_USER")
        await conn.execute("GRANT ALL ON SCHEMA public TO public")
    finally:
        await conn.close()
