
from fastapi import FastAPI

from app.routers import restaurants, dishes , cart , orders

app = FastAPI(
    title="Ordexa Commerce API",
    description="Restaurant discovery and food catalogue API",
    version="1.0.0"
)


@app.get("/api/v1/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "service": "Ordexa Commerce API"
    }


app.include_router(restaurants.router)
app.include_router(dishes.router)
app.include_router(cart.router)
app.include_router(orders.router)