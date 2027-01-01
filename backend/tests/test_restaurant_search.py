import pytest

from app.data.loader import load_restaurants
from app.services import restaurant_service


def test_restaurant_search_filters_and_pagination(commerce_client):
    source = sorted(load_restaurants(), key=lambda restaurant: restaurant["id"])

    all_restaurants = commerce_client.get("/api/v1/restaurants")
    assert all_restaurants.status_code == 200
    body = all_restaurants.json()
    assert body["total"] == len(source) == 120
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert body["page"] == 1
    assert body["total_pages"] == 6
    assert [row["id"] for row in body["results"]] == [
        row["id"] for row in source[:20]
    ]

    cases = [
        ({"city": "Bengaluru"}, lambda row: row["city"] == "Bengaluru"),
        ({"cuisine": "Desserts"}, lambda row: row["cuisine"] == "Desserts"),
        ({"min_rating": 4.5}, lambda row: row["rating"] >= 4.5),
        ({"is_open": False}, lambda row: row["is_open"] is False),
        ({"max_price_band": 2}, lambda row: row["price_band"] <= 2),
    ]
    for params, predicate in cases:
        response = commerce_client.get(
            "/api/v1/restaurants", params={**params, "limit": 100}
        )
        assert response.status_code == 200
        expected = [row for row in source if predicate(row)]
        assert response.json()["total"] == len(expected)
        assert response.json()["results"] == expected

    combined_params = {
        "city": "Bengaluru",
        "cuisine": "Desserts",
        "min_rating": 3.5,
        "is_open": True,
        "max_price_band": 3,
        "limit": 100,
    }
    combined = commerce_client.get(
        "/api/v1/restaurants", params=combined_params
    )
    expected = [
        row
        for row in source
        if row["city"] == combined_params["city"]
        and row["cuisine"] == combined_params["cuisine"]
        and row["rating"] >= combined_params["min_rating"]
        and row["is_open"] is combined_params["is_open"]
        and row["price_band"] <= combined_params["max_price_band"]
    ]
    assert combined.status_code == 200
    assert combined.json()["results"] == expected

    first_page = commerce_client.get(
        "/api/v1/restaurants", params={"limit": 7, "offset": 0}
    ).json()
    second_page = commerce_client.get(
        "/api/v1/restaurants", params={"limit": 7, "offset": 7}
    ).json()
    assert first_page["page"] == 1
    assert second_page["page"] == 2
    assert first_page["total_pages"] == second_page["total_pages"] == 18
    assert not {
        row["id"] for row in first_page["results"]
    }.intersection(row["id"] for row in second_page["results"])
    assert [row["id"] for row in first_page["results"] + second_page["results"]] == [
        row["id"] for row in source[:14]
    ]


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"min_rating": 5.1},
        {"max_price_band": 5},
    ],
)
def test_restaurant_search_rejects_invalid_filters_and_pagination(
    commerce_client, params
):
    response = commerce_client.get("/api/v1/restaurants", params=params)
    assert response.status_code == 422


def test_restaurant_search_caps_page_size_and_handles_no_matches(commerce_client):
    maximum = commerce_client.get("/api/v1/restaurants", params={"limit": 100})
    assert maximum.status_code == 200
    assert len(maximum.json()["results"]) == 100
    assert maximum.json()["total"] == 120
    assert commerce_client.get(
        "/api/v1/restaurants", params={"limit": 1000}
    ).status_code == 422

    empty = commerce_client.get(
        "/api/v1/restaurants",
        params={"city": "Bengaluru", "cuisine": "not-a-catalog-cuisine"},
    )
    assert empty.status_code == 200
    assert empty.json()["total"] == 0
    assert empty.json()["total_pages"] == 0
    assert empty.json()["results"] == []


def test_restaurant_api_does_not_load_and_filter_the_json_catalog(
    commerce_client, monkeypatch
):
    def unexpected_json_load():
        raise AssertionError("restaurant listing should query Commerce database")

    monkeypatch.setattr(restaurant_service, "load_restaurants", unexpected_json_load)
    response = commerce_client.get(
        "/api/v1/restaurants",
        params={"city": "Bengaluru", "limit": 3, "offset": 2},
    )
    assert response.status_code == 200
    assert len(response.json()["results"]) == 3
    assert response.json()["offset"] == 2
