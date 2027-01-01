import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.data.loader import load_restaurants
from app.models import Restaurant


@pytest.fixture
def test_database(tmp_path):
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'test-commerce.sqlite3').as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with TestSession() as session:
        session.add_all(Restaurant(**restaurant) for restaurant in load_restaurants())
        session.commit()

    def override_get_db():
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield {"engine": engine, "session_factory": TestSession}
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


@pytest.fixture
def commerce_client(test_database, monkeypatch):
    monkeypatch.setenv("ORDEXA_JWT_SECRET", "k7Vq2mN9xL4pR8tW3yB6cF1hJ5sD0aZq")
    with TestClient(app) as client:
        yield client


@pytest.fixture
def register_user(commerce_client):
    def register(email="customer@example.test", **overrides):
        payload = {
            "full_name": "Ordexa Test User",
            "email": email,
            "password": "StrongPass123",
            "delivery_address": "123 Test Street",
            "city": "Bengaluru",
            "dietary_preference": "veg",
            "allergens": [],
            "default_order_budget": 500,
        }
        payload.update(overrides)
        response = commerce_client.post("/api/v1/auth/register", json=payload)
        return response

    return register
