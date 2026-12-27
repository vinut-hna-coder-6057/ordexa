from __future__ import annotations

import pytest

from app.config import normalize_commerce_api_base_url, validate_checkpoint_database_url


def test_checkpoint_database_url_requires_verify_full_tls():
    value = (
        "postgresql://checkpoint-user:synthetic-password@"
        "ep-ordexa-test.us-east-2.aws.neon.tech/ordexa_checkpoints"
        "?sslmode=verify-full&channel_binding=require"
    )
    assert validate_checkpoint_database_url(value, production=True) == value

    for invalid in (
        None,
        "postgresql://checkpoint-user:synthetic-password@db.test/checkpoints?sslmode=require",
        "postgresql://checkpoint-user:synthetic-password@db.test/checkpoints?sslmode=verify-ca",
        "sqlite:///checkpoints.sqlite3",
    ):
        with pytest.raises(RuntimeError):
            validate_checkpoint_database_url(invalid, production=True)


def test_checkpoint_setup_requires_direct_neon_connection_url():
    pooled = (
        "postgresql://checkpoint-user:synthetic-password@"
        "ep-ordexa-test-pooler.us-east-2.aws.neon.tech/ordexa_checkpoints"
        "?sslmode=verify-full"
    )
    with pytest.raises(RuntimeError, match="direct"):
        validate_checkpoint_database_url(pooled, production=True, direct=True)


def test_render_public_commerce_host_is_upgraded_to_https():
    assert normalize_commerce_api_base_url(
        "ordexa-commerce.onrender.com", production=True
    ) == "https://ordexa-commerce.onrender.com"
    assert normalize_commerce_api_base_url(
        "ordexa-commerce:10000", production=True
    ) == "http://ordexa-commerce:10000"
