import math

import pytest

from app.services.eta_service import (
    DestinationResolution,
    estimate_delivery_eta,
    resolve_destination,
)


def test_eta_known_coordinates_is_deterministic():
    destination = resolve_destination("Test destination", 12.9716, 77.5946)
    estimate = estimate_delivery_eta(
        prep_minutes=20,
        restaurant_latitude=12.9716,
        restaurant_longitude=77.5946,
        destination=destination,
    )
    assert estimate.distance_km == 0
    assert estimate.travel_minutes == 0
    assert estimate.eta_minutes == 20
    assert estimate.eta_available is True


def test_eta_short_distance_rounds_travel_up():
    destination = resolve_destination("nearby", 12.9726, 77.5946)
    estimate = estimate_delivery_eta(
        prep_minutes=10,
        restaurant_latitude=12.9716,
        restaurant_longitude=77.5946,
        destination=destination,
    )
    assert estimate.distance_km > 0
    assert estimate.travel_minutes == 1
    assert estimate.eta_minutes == 11


@pytest.mark.parametrize(
    "lat,lng",
    [(91, 0), (0, 181), (float("nan"), 0), (None, 1)],
)
def test_invalid_or_incomplete_destination_coordinates_are_unavailable(lat, lng):
    destination = resolve_destination("text address", lat, lng)
    assert destination.available is False


def test_free_text_address_is_not_silently_geocoded():
    result = resolve_destination("12 Example Street, Bengaluru")
    assert result.available is False
    assert "not geocoded" in result.reason


@pytest.mark.parametrize(
    "lat,lng",
    [(None, 77.5), (12.9, None), (91, 77.5), (12.9, 181), (None, None)],
)
def test_invalid_and_missing_restaurant_coordinates_return_unavailable(lat, lng):
    destination = resolve_destination("Destination", 12.9, 77.5)
    result = estimate_delivery_eta(
        prep_minutes=10,
        restaurant_latitude=lat,
        restaurant_longitude=lng,
        destination=destination,
    )
    assert result.eta_available is False
    assert result.eta_minutes is None

