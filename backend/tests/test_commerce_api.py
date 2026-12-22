from fastapi.testclient import TestClient

from app.main import app
from app.services import cart_service


def test_restaurant_and_dish_search_keep_dataset_ids():
    with TestClient(app) as client:
        restaurants = client.get(
            "/api/v1/restaurants",
            params={"city": "Bengaluru", "min_rating": 4, "is_open": True},
        )
        assert restaurants.status_code == 200
        assert any(row["id"] == "R001" for row in restaurants.json()["results"])

        menu = client.get("/api/v1/restaurants/R001/menu")
        assert menu.status_code == 200
        assert any(row["id"] == "D0001" for row in menu.json()["dishes"])

        dishes = client.get(
            "/api/v1/dishes",
            params={"city": "Bengaluru", "veg_type": "veg", "limit": 100},
        )
        assert dishes.status_code == 200
        assert any(row["id"] == "D0001" for row in dishes.json()["results"])
        assert client.get("/api/v1/dishes/D0001").json()["id"] == "D0001"


def test_cart_add_update_remove_and_invalid_dish():
    cart_service.clear_cart()

    with TestClient(app) as client:
        added = client.post(
            "/api/v1/cart/items",
            json={"dish_id": "D0001", "quantity": 2},
        )
        assert added.status_code == 200
        assert added.json()["item_count"] == 2

        updated = client.patch(
            "/api/v1/cart/items/D0001",
            json={"quantity": 3},
        )
        assert updated.status_code == 200
        assert updated.json()["items"][0]["quantity"] == 3

        removed = client.delete("/api/v1/cart/items/D0001")
        assert removed.status_code == 200
        assert removed.json()["items"] == []

        missing = client.post(
            "/api/v1/cart/items",
            json={"dish_id": "UNKNOWN", "quantity": 1},
        )
        assert missing.status_code == 404
