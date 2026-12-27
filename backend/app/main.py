
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from alembic.config import Config
from alembic.script import ScriptDirectory

from app.config import cors_origins, production_mode
from app.evaluation.token_rate_limit import rate_limit_settings
from app.security import jwt_secret
from app.routers import auth, cart, dishes, evaluation, orders, restaurants, users
from app.database import BACKEND_DIR, EVALUATION_MODE, engine


DATABASE_DIALECT = engine.dialect.name
DATABASE_PERSISTENCE = "mysql" if DATABASE_DIALECT == "mysql" else "sqlite"


if production_mode():
    jwt_secret()
    # Invalid production limits fail startup rather than leaving the
    # evaluation-token endpoint unbounded by configuration.
    rate_limit_settings()

app = FastAPI(
    title="Ordexa Commerce API",
    description="Restaurant discovery and food catalogue API",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/api/v1/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "service": "Ordexa Commerce API",
        "evaluation_mode": EVALUATION_MODE,
        "database_isolated": EVALUATION_MODE,
        "persistence": DATABASE_PERSISTENCE,
        "single_instance_required": DATABASE_DIALECT == "sqlite",
    }


@app.get("/api/v1/ready", tags=["Health"])
def readiness_check():
    """Report readiness only when the database is reachable and at migration head."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    expected_revision = ScriptDirectory.from_config(config).get_current_head()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            current_revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one_or_none()
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unready",
                "ready": False,
                "reason": "database_unavailable_or_unversioned",
                "service": "Ordexa Commerce API",
            },
        )

    if current_revision != expected_revision:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unready",
                "ready": False,
                "reason": "database_migration_required",
                "service": "Ordexa Commerce API",
            },
        )
    return {
        "status": "ready",
        "ready": True,
        "schema_current": True,
        "database_isolated": EVALUATION_MODE,
        "evaluation_mode": EVALUATION_MODE,
        "persistence": DATABASE_PERSISTENCE,
        "single_instance_required": DATABASE_DIALECT == "sqlite",
        "service": "Ordexa Commerce API",
    }


app.include_router(restaurants.router)
app.include_router(dishes.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(evaluation.router)
