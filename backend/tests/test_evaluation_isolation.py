import asyncio
from pathlib import Path

import pytest

from app.evaluation.storage import (
    CHECKPOINT_ENV_NAME,
    evaluation_cleanup_targets,
    expected_evaluation_checkpoint,
    expected_evaluation_database,
    resolve_checkpoint_path,
    resolve_database_url,
    validate_evaluation_runner_environment,
)


def _sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


def test_evaluation_database_requires_exact_explicit_file(tmp_path):
    expected = expected_evaluation_database(tmp_path)
    assert resolve_database_url(
        _sqlite_url(expected), "sqlite:///normal.sqlite3", evaluation_mode=True,
        data_dir=tmp_path,
    ) == _sqlite_url(expected)
    with pytest.raises(RuntimeError, match="explicit"):
        resolve_database_url(None, "sqlite:///normal.sqlite3", evaluation_mode=True, data_dir=tmp_path)
    with pytest.raises(RuntimeError, match="dedicated"):
        resolve_database_url(_sqlite_url(tmp_path / "normal.sqlite3"), "", evaluation_mode=True,
                             data_dir=tmp_path)
    with pytest.raises(RuntimeError, match="absolute"):
        resolve_database_url("sqlite:///relative.sqlite3", "", evaluation_mode=True, data_dir=tmp_path)


def test_evaluation_checkpoint_requires_exact_explicit_file(tmp_path):
    expected = expected_evaluation_checkpoint(tmp_path)
    assert resolve_checkpoint_path(str(expected), tmp_path / "normal.sqlite3",
                                   evaluation_mode=True, data_dir=tmp_path) == expected
    with pytest.raises(RuntimeError, match=CHECKPOINT_ENV_NAME):
        resolve_checkpoint_path(None, tmp_path / "normal.sqlite3", evaluation_mode=True,
                                data_dir=tmp_path)
    with pytest.raises(RuntimeError, match="dedicated"):
        resolve_checkpoint_path(tmp_path / "normal.sqlite3", tmp_path / "normal.sqlite3",
                                evaluation_mode=True, data_dir=tmp_path)


def test_runner_requires_loopback_evaluation_services_and_matching_storage(tmp_path, monkeypatch):
    database = expected_evaluation_database(tmp_path)
    checkpoint = expected_evaluation_checkpoint(tmp_path)
    monkeypatch.setenv("ORDEXA_EVALUATION_MODE", "true")
    monkeypatch.setenv("ORDEXA_DATABASE_URL", _sqlite_url(database))
    monkeypatch.setenv(CHECKPOINT_ENV_NAME, str(checkpoint))
    monkeypatch.setenv("ORDEXA_API_BASE_URL", "http://127.0.0.1:8102")
    validate_evaluation_runner_environment("http://127.0.0.1:8103", "http://127.0.0.1:8102",
                                           data_dir=tmp_path)
    with pytest.raises(ValueError, match="port 8103"):
        validate_evaluation_runner_environment("http://127.0.0.1:8003", "http://127.0.0.1:8102",
                                               data_dir=tmp_path)
    monkeypatch.setenv("ORDEXA_DATABASE_URL", _sqlite_url(tmp_path / "normal.sqlite3"))
    with pytest.raises(ValueError, match="dedicated"):
        validate_evaluation_runner_environment("http://127.0.0.1:8103", "http://127.0.0.1:8102",
                                               data_dir=tmp_path)


def test_cleanup_targets_are_limited_to_exact_evaluation_artifacts(tmp_path):
    database = expected_evaluation_database(tmp_path)
    checkpoint = expected_evaluation_checkpoint(tmp_path)
    targets = evaluation_cleanup_targets(tmp_path, database, checkpoint)
    assert len(targets) == 8
    assert all(target.parent == tmp_path.resolve() for target in targets)
    with pytest.raises(ValueError, match="exactly match"):
        evaluation_cleanup_targets(tmp_path, tmp_path / "ordexa_commerce.sqlite3", checkpoint)


def test_runner_health_preflight_aborts_before_evaluation_identity_creation(tmp_path, monkeypatch):
    from app.evaluation import runner
    from app.evaluation import storage

    database = expected_evaluation_database(tmp_path)
    checkpoint = expected_evaluation_checkpoint(tmp_path)
    monkeypatch.setenv("ORDEXA_EVALUATION_MODE", "true")
    monkeypatch.setenv("ORDEXA_DATABASE_URL", _sqlite_url(database))
    monkeypatch.setenv(CHECKPOINT_ENV_NAME, str(checkpoint))
    monkeypatch.setenv("ORDEXA_API_BASE_URL", "http://127.0.0.1:8102")
    monkeypatch.setattr(
        runner, "validate_evaluation_runner_environment",
        lambda agent, commerce: storage.validate_evaluation_runner_environment(
            agent, commerce, data_dir=tmp_path
        ),
    )
    calls = []

    class Response:
        def __init__(self, body):
            self.body = body

        def raise_for_status(self):
            return None

        def json(self):
            return self.body

    class Client:
        def __init__(self, base_url, timeout):
            self.base_url = str(base_url)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, path):
            if "8102" in self.base_url:
                return Response({"evaluation_mode": True, "database_isolated": False})
            return Response({"evaluation_mode": True, "storage_isolated": True, "agent_ready": True})

        async def post(self, *args, **kwargs):
            calls.append((self.base_url, args))
            return Response({"token": "never-created"})

    monkeypatch.setattr(runner.httpx, "AsyncClient", Client)
    intent = {"id": 1, "profile": {"diet": "veg", "allergens": [], "city": "Pune"},
              "text": "browse", "expect": {}}
    with pytest.raises(RuntimeError, match="isolated evaluation storage"):
        asyncio.run(runner.run_integration(
            [intent], "http://127.0.0.1:8103", "http://127.0.0.1:8102", 1
        ))
    assert calls == []
