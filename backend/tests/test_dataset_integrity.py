import csv
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

from app.data.loader import DATA_DIRECTORY, load_dishes, load_restaurants
from app.main import app


RESTAURANT_FIELDS = {
    "id", "name", "city", "cuisine", "description", "lat", "lng",
    "rating", "open_hours", "is_open", "price_band",
}
DISH_FIELDS = {
    "id", "restaurant_id", "name", "veg_type", "jain_friendly",
    "spice_level", "allergens", "price", "prep_minutes", "rating",
}


def _records(filename):
    return json.loads((DATA_DIRECTORY / filename).read_text(encoding="utf-8"))


def test_bundled_restaurant_dataset_integrity():
    records = _records("restaurants.json")
    assert len(records) == 120
    ids = [row["id"] for row in records]
    assert len(set(ids)) == len(ids)
    for row in records:
        assert RESTAURANT_FIELDS <= row.keys()
        assert all(row[key] is not None for key in RESTAURANT_FIELDS)
        assert isinstance(row["lat"], (int, float)) and -90 <= row["lat"] <= 90
        assert isinstance(row["lng"], (int, float)) and -180 <= row["lng"] <= 180
        assert 0 <= row["rating"] <= 5
        assert isinstance(row["is_open"], bool)
        assert 1 <= row["price_band"] <= 4


def test_bundled_dish_dataset_integrity():
    restaurants = _records("restaurants.json")
    records = _records("dishes.json")
    assert len(records) == 3000
    ids = [row["id"] for row in records]
    assert len(set(ids)) == len(ids)
    restaurant_ids = {row["id"] for row in restaurants}
    assert Counter(row["restaurant_id"] for row in records) == Counter(
        {restaurant_id: 25 for restaurant_id in restaurant_ids}
    )
    for row in records:
        assert DISH_FIELDS <= row.keys()
        assert all(row[key] is not None for key in DISH_FIELDS)
        assert row["restaurant_id"] in restaurant_ids
        assert row["price"] > 0
        assert row["prep_minutes"] > 0
        assert row["veg_type"] in {"veg", "egg", "nonveg"}
        assert isinstance(row["jain_friendly"], bool)
        assert isinstance(row["allergens"], list)


def test_api_returns_official_records_and_filters():
    restaurants = {row["id"]: row for row in load_restaurants()}
    dishes = {row["id"]: row for row in load_dishes()}
    with TestClient(app) as client:
        found = client.get("/api/v1/restaurants", params={"city": "Bengaluru"}).json()
        assert found["total"] == 20
        expected_restaurant = restaurants[found["results"][0]["id"]]
        assert found["results"][0] == expected_restaurant
        dish_list = client.get(
            "/api/v1/dishes", params={"veg_type": "veg", "max_price": 300}
        ).json()
        assert all(row["veg_type"] == "veg" and row["price"] <= 300 for row in dish_list["results"])
        dish_id = dish_list["results"][0]["id"]
        assert client.get(f"/api/v1/dishes/{dish_id}").json() == dishes[dish_id]
        menu = client.get("/api/v1/restaurants/R001/menu").json()
        expected_menu = [row for row in load_dishes() if row["restaurant_id"] == "R001"]
        assert menu["total"] == 25
        assert menu["dishes"] == expected_menu


def test_supported_cities_and_no_match_filters_are_explicit_in_commerce():
    cities = {row["city"] for row in load_restaurants()}
    assert cities == {"Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"}
    with TestClient(app) as client:
        unsupported_city = client.get(
            "/api/v1/restaurants", params={"city": "West Godavari"}
        ).json()
        existing_city = client.get(
            "/api/v1/restaurants", params={"city": "Hyderabad"}
        ).json()
        no_filter_match = client.get(
            "/api/v1/restaurants",
            params={"city": "Hyderabad", "cuisine": "not-a-catalog-cuisine"},
        ).json()
    assert unsupported_city["total"] == 0
    assert existing_city["total"] > 0
    assert no_filter_match["total"] == 0


def test_optional_official_dataset_comparison():
    root_value = os.getenv("ORDEXA_OFFICIAL_DATASET_DIR")
    if not root_value:
        return
    root = Path(root_value)
    if not root.is_dir():
        raise AssertionError(f"Explicit official dataset path does not exist: {root}")
    for filename in ("restaurants.json", "dishes.json"):
        official = root / filename
        bundled = DATA_DIRECTORY / filename
        assert official.is_file(), f"Missing official file: {official}"
        assert hashlib.sha256(official.read_bytes()).digest() == hashlib.sha256(bundled.read_bytes()).digest()
        assert json.loads(official.read_text(encoding="utf-8")) == json.loads(
            bundled.read_text(encoding="utf-8")
        )
    for stem in ("restaurants", "dishes"):
        official_rows = json.loads((root / f"{stem}.json").read_text(encoding="utf-8"))
        csv_path = root / f"{stem}.csv"
        with csv_path.open(encoding="utf-8-sig", newline="") as stream:
            csv_rows = list(csv.DictReader(stream))
        assert len(csv_rows) == len(official_rows)
        by_id = {row["id"]: row for row in official_rows}
        assert len(by_id) == len(official_rows)
        for csv_row in csv_rows:
            json_row = by_id[csv_row["id"]]
            for key, raw in csv_row.items():
                value = json_row[key]
                if isinstance(value, bool):
                    parsed = raw.casefold() == "true"
                elif isinstance(value, int):
                    parsed = int(raw)
                elif isinstance(value, float):
                    parsed = float(raw)
                elif isinstance(value, list):
                    parsed = [item for item in raw.split(";") if item]
                else:
                    parsed = raw
                assert parsed == value, f"{stem} CSV mismatch for {csv_row['id']} field {key}"
