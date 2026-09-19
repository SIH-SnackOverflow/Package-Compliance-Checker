from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base

from app.core.config import settings

connect_args = {"check_same_thread": False} if "sqlite" in settings.DATABASE_URL else {}
engine = create_engine(settings.DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schema() -> None:
    """
    Additive, SQLite-only migration run on every startup (see main.py).

    Base.metadata.create_all() only creates TABLES that don't exist yet — it
    never adds a column to a table that's already there. This project skips
    Alembic for hackathon-demo simplicity (per the original note in
    main.py), so as new columns get added to the ORM models over time (e.g.
    Scan.commodity_type, DeclarationResult.bbox_left), this fills the gap:
    for every column the models declare that the live table is missing, run
    an ALTER TABLE ADD COLUMN. Never drops or renames anything, so it can't
    lose existing scan data, and it's a no-op once the DB already matches
    the models — safe to call unconditionally on every boot.

    SQLite's ADD COLUMN leaves every existing row's new cell NULL — it does
    not apply the column's Python-side `default=`. Left alone, that's a trap
    for any non-nullable-in-spirit column (e.g. a Boolean flag like
    DeclarationResult.corrected): old rows would report None instead of the
    intended default, which a strict Pydantic response model then rejects
    outright. So for every added column that declares a plain scalar
    default, backfill existing (now-NULL) rows with it right after adding
    the column.
    """
    if not settings.DATABASE_URL.startswith("sqlite"):
        return  # ALTER TABLE ADD COLUMN syntax below is SQLite-specific

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue  # create_all() will have made it fresh, every column included
            existing_cols = {c["name"] for c in inspector.get_columns(table.name)}
            added = []
            for col in table.columns:
                if col.name in existing_cols:
                    continue
                col_type = col.type.compile(engine.dialect)
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col_type}'))
                added.append(col)
            for col in added:
                if col.index or col.unique:
                    idx_name = f"ix_{table.name}_{col.name}"
                    conn.execute(text(
                        f'CREATE INDEX IF NOT EXISTS "{idx_name}" ON "{table.name}" ("{col.name}")'
                    ))
                default = col.default
                if default is not None and getattr(default, "is_scalar", False):
                    default_val = default.arg
                    if isinstance(default_val, bool):
                        default_val = int(default_val)  # SQLite has no native boolean type
                    conn.execute(
                        text(f'UPDATE "{table.name}" SET "{col.name}" = :val WHERE "{col.name}" IS NULL'),
                        {"val": default_val},
                    )
