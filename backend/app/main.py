from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, scans, dashboard, public, cases
from app.core.config import settings
from app.core.database import Base, engine, ensure_schema

# Dev convenience: auto-create tables if they don't exist. For anything
# beyond a hackathon demo, switch to Alembic migrations.
Base.metadata.create_all(bind=engine)
# Fill in any columns added to the models since the DB file was first
# created (see ensure_schema's docstring) — keeps existing scan data intact
# across this project's feature additions instead of requiring a DB wipe.
ensure_schema()

app = FastAPI(
    title=settings.APP_NAME,
    description="SIH26034 — Software System to check compliance of Packaged Commodities "
                 "under the Legal Metrology (Packaged Commodities) Rules, 2011.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(scans.router)
app.include_router(dashboard.router)
app.include_router(public.router)
app.include_router(cases.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.APP_NAME, "problem_statement_id": settings.PROBLEM_STATEMENT_ID}
