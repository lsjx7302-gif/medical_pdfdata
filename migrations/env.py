import re
from logging.config import fileConfig
from urllib.parse import quote_plus

from alembic import context
from sqlalchemy import create_engine, text

from config.settings import get_env

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None


def _db_url(include_database=True):
    user = quote_plus(str(get_env("MEDICAL_DB_USER", "root")))
    password = quote_plus(str(get_env("MEDICAL_DB_PASSWORD", "root")))
    host = str(get_env("MEDICAL_DB_HOST", "localhost"))
    port = str(get_env("MEDICAL_DB_PORT", "3306"))
    database = str(get_env("MEDICAL_DB_NAME", "medical"))
    if not re.fullmatch(r"[A-Za-z0-9_]+", database):
        raise RuntimeError(f"非法数据库名：{database!r}")
    suffix = f"/{database}" if include_database else "/"
    return f"mysql+pymysql://{user}:{password}@{host}:{port}{suffix}?charset=utf8mb4"


def run_migrations_offline():
    context.configure(
        url=_db_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    database = str(get_env("MEDICAL_DB_NAME", "medical"))
    server_engine = create_engine(_db_url(include_database=False))
    with server_engine.connect() as connection:
        connection.execute(
            text(
                f"CREATE DATABASE IF NOT EXISTS `{database}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        )
        connection.commit()
    server_engine.dispose()

    engine = create_engine(_db_url())
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
