"""CLI helper to run Alembic migrations (upgrade head) and idempotently seed demo data.

Does NOT use Base.metadata.create_all() — schema is managed strictly by Alembic migrations.
"""
from alembic import command
from alembic.config import Config
from pathlib import Path

from app.database import SessionLocal
from app.services.demo_seed import ensure_core_reference_data, seed_demo_data


def main():
    alembic_ini = Path(__file__).resolve().parent / "alembic.ini"
    alembic_cfg = Config(str(alembic_ini))
    print("Applying Alembic migrations (upgrade head)...")
    command.upgrade(alembic_cfg, "head")

    db = SessionLocal()
    try:
        ensure_core_reference_data(db)
        status = seed_demo_data(db)
        print("Demo seed complete!")
        print("Counts:", status["demo_counts"])
        print("Credentials file:", status["credentials_file"])
    finally:
        db.close()


if __name__ == "__main__":
    main()
