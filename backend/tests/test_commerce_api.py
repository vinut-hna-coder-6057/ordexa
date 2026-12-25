def test_restaurant_and_dish_search_keep_dataset_ids(commerce_client):
    restaurants = commerce_client.get(
        "/api/v1/restaurants",
        params={"city": "Bengaluru", "min_rating": 4, "is_open": True},
    )
    assert restaurants.status_code == 200
    assert any(row["id"] == "R001" for row in restaurants.json()["results"])

    menu = commerce_client.get("/api/v1/restaurants/R001/menu")
    assert menu.status_code == 200
    assert any(row["id"] == "D0001" for row in menu.json()["dishes"])

    dishes = commerce_client.get(
        "/api/v1/dishes",
        params={"city": "Bengaluru", "veg_type": "veg", "limit": 100},
    )
    assert dishes.status_code == 200
    assert any(row["id"] == "D0001" for row in dishes.json()["results"])
    assert commerce_client.get("/api/v1/dishes/D0001").json()["id"] == "D0001"


def test_cart_add_update_remove_and_invalid_dish(commerce_client, register_user):
    headers = {"Authorization": f"Bearer {register_user().json()['access_token']}"}
    added = commerce_client.post(
        "/api/v1/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 2},
    )
    assert added.status_code == 200
    assert added.json()["item_count"] == 2

    updated = commerce_client.patch(
        "/api/v1/cart/items/D0001",
        headers=headers,
        json={"quantity": 3},
    )
    assert updated.status_code == 200
    assert updated.json()["items"][0]["quantity"] == 3

    removed = commerce_client.delete("/api/v1/cart/items/D0001", headers=headers)
    assert removed.status_code == 200
    assert removed.json()["items"] == []

    missing = commerce_client.post(
        "/api/v1/cart/items",
        headers=headers,
        json={"dish_id": "UNKNOWN", "quantity": 1},
    )
    assert missing.status_code == 404


def test_order_history_lists_only_authenticated_users_orders(commerce_client, register_user):
    first = register_user("first-order@example.test").json()["access_token"]
    second = register_user("second-order@example.test").json()["access_token"]
    first_headers = {"Authorization": f"Bearer {first}"}
    second_headers = {"Authorization": f"Bearer {second}"}
    added = commerce_client.post(
        "/api/v1/cart/items", headers=first_headers,
        json={"dish_id": "D0001", "quantity": 1},
    )
    assert added.status_code == 200
    preview = commerce_client.post(
        "/api/v1/orders/preview", headers=first_headers,
        json={"delivery_address": "123 Test Street"},
    )
    assert preview.status_code == 200
    approved = commerce_client.post(
        "/api/v1/orders/approval", headers=first_headers,
        json={"confirmation_id": preview.json()["confirmation_id"]},
    )
    assert approved.status_code == 200
    placed = commerce_client.post(
        "/api/v1/orders", headers=first_headers,
        json={"confirmation_id": preview.json()["confirmation_id"]},
    )
    assert placed.status_code == 201

    own_orders = commerce_client.get("/api/v1/orders", headers=first_headers)
    other_orders = commerce_client.get("/api/v1/orders", headers=second_headers)
    assert own_orders.status_code == other_orders.status_code == 200
    assert [order["order_id"] for order in own_orders.json()] == [placed.json()["order_id"]]
    assert other_orders.json() == []
