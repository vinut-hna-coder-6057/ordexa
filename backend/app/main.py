
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import auth, cart, dishes, evaluation, orders, restaurants, users
from app.database import EVALUATION_MODE

app = FastAPI(
    title="Ordexa Commerce API",
    description="Restaurant discovery and food catalogue API",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
    ],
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
    }


app.include_router(restaurants.router)
app.include_router(dishes.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(evaluation.router)
