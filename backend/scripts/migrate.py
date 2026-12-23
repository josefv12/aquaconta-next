from __future__ import annotations

import os
from pathlib import Path

import psycopg


def main() -> None:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise SystemExit("DATABASE_URL is required")

    repository_root = Path(__file__).resolve().parents[2]
    migrations_dir = repository_root / "database" / "migrations"
    migration_files = sorted(migrations_dir.glob("*.sql"))

    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
        connection.commit()

        for migration_file in migration_files:
            version = migration_file.name.split("_", maxsplit=1)[0]
            name = migration_file.stem
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT 1 FROM schema_migrations WHERE version = %s",
                    (version,),
                )
                if cursor.fetchone():
                    print(f"SKIP {migration_file.name}")
                    continue

                sql = migration_file.read_text(encoding="utf-8")
                try:
                    cursor.execute(sql, prepare=False)
                    cursor.execute(
                        """
                        INSERT INTO schema_migrations(version, name)
                        VALUES (%s, %s)
                        ON CONFLICT (version) DO NOTHING
                        """,
                        (version, name),
                    )
                    connection.commit()
                    print(f"APPLIED {migration_file.name}")
                except Exception:
                    connection.rollback()
                    raise


if __name__ == "__main__":
    main()
