"""Unit tests for the enrichment-trigger Firestore run lease and BQ swap retry.

Covers the 2026-12-17 duplicate Cloud Scheduler delivery failure where two
concurrent POST / runs collided on the BigQuery BEGIN TRANSACTION swap against
overnight_signals_enriched and the second returned HTTP 500.

Runs with stdlib unittest (no live GCP clients or third-party deps required):

    python3 -m unittest enrichment-trigger/tests/test_run_lease.py -v
"""

from __future__ import annotations

import importlib.util
import os
import sys
import types
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock, patch


class _FakeBadRequest(Exception):
    pass


class _FakeSnapshot:
    def __init__(self, data: dict | None):
        self._data = data

    @property
    def exists(self) -> bool:
        return self._data is not None

    def to_dict(self) -> dict | None:
        return dict(self._data) if self._data is not None else None


class _FakeTransaction:
    def __init__(self, store: dict):
        self._store = store

    def set(self, doc_ref, data: dict) -> None:
        self._store[doc_ref._key] = dict(data)

    def delete(self, doc_ref) -> None:
        self._store.pop(doc_ref._key, None)


class _FakeDocRef:
    def __init__(self, store: dict, key: str):
        self._store = store
        self._key = key

    def get(self, transaction=None) -> _FakeSnapshot:
        return _FakeSnapshot(self._store.get(self._key))


class _FakeCollection:
    def __init__(self, store: dict, name: str):
        self._store = store
        self._name = name

    def document(self, doc_id: str) -> _FakeDocRef:
        return _FakeDocRef(self._store, f"{self._name}/{doc_id}")


class _FakeFirestoreDB:
    def __init__(self, initial: dict | None = None):
        self.store: dict = dict(initial or {})

    def collection(self, name: str) -> _FakeCollection:
        return _FakeCollection(self.store, name)

    def transaction(self) -> _FakeTransaction:
        return _FakeTransaction(self.store)


class _FakeFlask:
    def __init__(self, name: str):
        self.name = name
        self.routes: dict[str, list[str]] = {}

    def route(self, rule, *args, **kwargs):
        self.routes[rule] = list(kwargs.get("methods", ["GET"]))

        def _decorator(fn):
            return fn
        return _decorator


class _FakeRequest:
    method = "POST"
    is_json = False
    args: dict = {}

    def get_json(self, silent: bool = True):
        return {}


def _load_main_module():
    """Import enrichment-trigger/main.py with lightweight stubs for third-party libs."""
    fake_firestore = types.ModuleType("google.cloud.firestore")
    fake_firestore.SERVER_TIMESTAMP = object()
    fake_firestore.transactional = lambda fn: (lambda txn, *a, **kw: fn(txn, *a, **kw))
    fake_firestore.Client = MagicMock

    fake_bigquery = types.ModuleType("google.cloud.bigquery")
    fake_bigquery.Client = MagicMock
    fake_storage = types.ModuleType("google.cloud.storage")
    fake_storage.Client = MagicMock

    fake_google = types.ModuleType("google")
    fake_cloud = types.ModuleType("google.cloud")
    fake_cloud.bigquery = fake_bigquery
    fake_cloud.storage = fake_storage
    fake_cloud.firestore = fake_firestore
    fake_google.cloud = fake_cloud

    fake_api_core = types.ModuleType("google.api_core")
    fake_exceptions = types.ModuleType("google.api_core.exceptions")
    fake_exceptions.BadRequest = _FakeBadRequest
    fake_api_core.exceptions = fake_exceptions
    fake_google.api_core = fake_api_core

    fake_genai = types.ModuleType("google.genai")
    fake_genai_types = types.ModuleType("google.genai.types")
    fake_genai.types = fake_genai_types
    fake_google.genai = fake_genai

    fake_flask = types.ModuleType("flask")
    fake_flask.Flask = _FakeFlask
    fake_flask.Request = object
    fake_flask.jsonify = lambda payload: payload
    fake_flask.request = _FakeRequest()

    fake_mcal = types.ModuleType("pandas_market_calendars")
    fake_mcal.get_calendar = lambda name: MagicMock()

    fake_requests = types.ModuleType("requests")

    stubs = {
        "google": fake_google,
        "google.cloud": fake_cloud,
        "google.cloud.bigquery": fake_bigquery,
        "google.cloud.storage": fake_storage,
        "google.cloud.firestore": fake_firestore,
        "google.api_core": fake_api_core,
        "google.api_core.exceptions": fake_exceptions,
        "google.genai": fake_genai,
        "google.genai.types": fake_genai_types,
        "flask": fake_flask,
        "pandas_market_calendars": fake_mcal,
        "requests": fake_requests,
    }

    main_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "main.py")
    )
    with patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location("enrichment_trigger_main", main_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod, fake_firestore


MAIN, FAKE_FIRESTORE = _load_main_module()


class _StubModulesMixin:
    def setUp(self):
        fake_exceptions = types.ModuleType("google.api_core.exceptions")
        fake_exceptions.BadRequest = _FakeBadRequest
        fake_api_core = types.ModuleType("google.api_core")
        fake_api_core.exceptions = fake_exceptions
        fake_cloud = types.ModuleType("google.cloud")
        fake_cloud.firestore = FAKE_FIRESTORE
        fake_google = types.ModuleType("google")
        fake_google.cloud = fake_cloud
        fake_google.api_core = fake_api_core
        self._mod_patcher = patch.dict(
            sys.modules,
            {
                "google": fake_google,
                "google.cloud": fake_cloud,
                "google.cloud.firestore": FAKE_FIRESTORE,
                "google.api_core": fake_api_core,
                "google.api_core.exceptions": fake_exceptions,
            },
        )
        self._mod_patcher.start()

    def tearDown(self):
        self._mod_patcher.stop()


class TestEnrichmentLease(_StubModulesMixin, unittest.TestCase):
    def test_acquire_and_release_owned_lease(self):
        db = _FakeFirestoreDB()
        status, holder = MAIN._try_acquire_enrichment_lease(db, "2026-12-16", "run-1", ttl_seconds=600)
        self.assertEqual(status, "acquired")
        self.assertIsNone(holder)
        self.assertIn("enrichment_locks/2026-12-16", db.store)

        # Different run cannot release run-1's lease.
        MAIN._release_enrichment_lease("2026-12-16", "run-2", db=db)
        self.assertIn("enrichment_locks/2026-12-16", db.store)

        # Owner can release it.
        MAIN._release_enrichment_lease("2026-12-16", "run-1", db=db)
        self.assertNotIn("enrichment_locks/2026-12-16", db.store)

    def test_held_by_other_active_run(self):
        db = _FakeFirestoreDB()
        MAIN._try_acquire_enrichment_lease(db, "2026-12-16", "run-1", ttl_seconds=600)
        status, holder = MAIN._try_acquire_enrichment_lease(db, "2026-12-16", "run-2", ttl_seconds=600)
        self.assertEqual(status, "held")
        self.assertEqual(holder["run_id"], "run-1")

    def test_reentrant_for_same_run_id(self):
        db = _FakeFirestoreDB()
        MAIN._try_acquire_enrichment_lease(db, "2026-12-16", "run-1", ttl_seconds=600)
        status, holder = MAIN._try_acquire_enrichment_lease(db, "2026-12-16", "run-1", ttl_seconds=600)
        self.assertEqual(status, "acquired")
        self.assertIsNone(holder)

    def test_expired_lease_is_taken_over(self):
        past = datetime.now(timezone.utc) - timedelta(seconds=10)
        db = _FakeFirestoreDB({
            "enrichment_locks/2026-12-16": {"run_id": "dead-run", "expires_at": past}
        })
        status, holder = MAIN._try_acquire_enrichment_lease(db, "2026-12-16", "run-2", ttl_seconds=600)
        self.assertEqual(status, "acquired")
        self.assertIsNone(holder)
        self.assertEqual(db.store["enrichment_locks/2026-12-16"]["run_id"], "run-2")

    def test_malformed_lease_without_expires_at_is_taken_over(self):
        db = _FakeFirestoreDB({
            "enrichment_locks/2026-12-16": {"run_id": "broken-run"}
        })
        status, _ = MAIN._try_acquire_enrichment_lease(db, "2026-12-16", "run-2", ttl_seconds=600)
        self.assertEqual(status, "acquired")

    def test_wait_acquires_after_holder_releases(self):
        db = _FakeFirestoreDB()
        MAIN._try_acquire_enrichment_lease(db, "2026-12-16", "run-1", ttl_seconds=600)
        calls = {"n": 0}

        def _fake_sleep(_sec):
            calls["n"] += 1
            if calls["n"] == 2:
                MAIN._release_enrichment_lease("2026-12-16", "run-1", db=db)

        with patch.object(MAIN.time, "sleep", side_effect=_fake_sleep):
            status, holder, out_db = MAIN._acquire_or_wait_enrichment_lease(
                "2026-12-16", "run-2", ttl_seconds=600, wait_seconds=30, poll_seconds=1, db=db
            )
        self.assertEqual(status, "acquired")
        self.assertIsNone(holder)
        self.assertIs(out_db, db)
        self.assertEqual(calls["n"], 2)

    def test_wait_times_out_when_still_held(self):
        db = _FakeFirestoreDB()
        MAIN._try_acquire_enrichment_lease(db, "2026-12-16", "run-1", ttl_seconds=600)
        clock = {"t": 0.0}

        def _fake_monotonic():
            return clock["t"]

        def _fake_sleep(sec):
            clock["t"] += sec

        with patch.object(MAIN.time, "monotonic", side_effect=_fake_monotonic), \
             patch.object(MAIN.time, "sleep", side_effect=_fake_sleep):
            status, holder, _ = MAIN._acquire_or_wait_enrichment_lease(
                "2026-12-16", "run-2", ttl_seconds=600, wait_seconds=10, poll_seconds=5, db=db
            )
        self.assertEqual(status, "held")
        self.assertEqual(holder["run_id"], "run-1")

    def test_fail_open_on_firestore_error(self):
        broken_db = MagicMock()
        broken_db.transaction.side_effect = RuntimeError("firestore down")
        status, holder, _ = MAIN._acquire_or_wait_enrichment_lease(
            "2026-12-16", "run-1", db=broken_db
        )
        self.assertEqual(status, "unavailable")
        self.assertIsNone(holder)


class TestBqSwapRetry(_StubModulesMixin, unittest.TestCase):
    def test_retries_concurrent_update_then_succeeds(self):
        bq = MagicMock()
        err = _FakeBadRequest(
            "400 GET ... Query error: Transaction is aborted due to concurrent update "
            "against table profitscout-fida8:profit_scout.overnight_signals_enriched."
        )
        ok_job = MagicMock()
        ok_job.result.return_value = None
        fail_job = MagicMock()
        fail_job.result.side_effect = err
        bq.query.side_effect = [fail_job, ok_job]

        with patch.object(MAIN.time, "sleep") as mock_sleep:
            MAIN._run_bq_swap_with_retry(bq, "BEGIN TRANSACTION; COMMIT TRANSACTION;", "2026-12-16", max_attempts=3)
        self.assertEqual(bq.query.call_count, 2)
        mock_sleep.assert_called_once()

    def test_does_not_retry_other_bad_request(self):
        bq = MagicMock()
        fail_job = MagicMock()
        fail_job.result.side_effect = _FakeBadRequest("Syntax error near SELECT")
        bq.query.return_value = fail_job

        with patch.object(MAIN.time, "sleep") as mock_sleep:
            with self.assertRaises(_FakeBadRequest):
                MAIN._run_bq_swap_with_retry(bq, "BAD SQL", "2026-12-16", max_attempts=3)
        self.assertEqual(bq.query.call_count, 1)
        mock_sleep.assert_not_called()

    def test_raises_after_exhausting_attempts(self):
        bq = MagicMock()
        fail_job = MagicMock()
        fail_job.result.side_effect = _FakeBadRequest("Transaction is aborted due to concurrent update")
        bq.query.return_value = fail_job

        with patch.object(MAIN.time, "sleep") as mock_sleep:
            with self.assertRaises(_FakeBadRequest):
                MAIN._run_bq_swap_with_retry(bq, "BEGIN;", "2026-12-16", max_attempts=3)
        self.assertEqual(bq.query.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)


class TestEnrichmentTriggerEntrypoint(_StubModulesMixin, unittest.TestCase):
    def _set_request(self, force: bool = False):
        req = _FakeRequest()
        req.args = {"force": "true"} if force else {}
        return patch.object(MAIN, "request", req)

    def test_root_route_accepts_post_only(self):
        self.assertEqual(MAIN.app.routes.get("/"), ["POST"])

    def test_skips_after_waiting_when_first_run_wrote_rows(self):
        today = date.today().isoformat()
        with self._set_request(force=False), \
             patch.object(MAIN, "get_signal_tickers", return_value=([{"ticker": "APP"}], today)), \
             patch.object(MAIN, "_count_enriched_today", side_effect=[0, 50]), \
             patch.object(MAIN, "_acquire_or_wait_enrichment_lease", return_value=("acquired", None, "db")), \
             patch.object(MAIN, "_release_enrichment_lease") as mock_release, \
             patch.object(MAIN, "_run_enrichment_pipeline") as mock_run:
            body, code = MAIN.enrichment_trigger()

        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "already_enriched")
        self.assertEqual(body["existing_rows"], 50)
        mock_run.assert_not_called()
        mock_release.assert_called_once()

    def test_releases_lease_when_pipeline_raises(self):
        today = date.today().isoformat()
        with self._set_request(force=False), \
             patch.object(MAIN, "get_signal_tickers", return_value=([{"ticker": "APP"}], today)), \
             patch.object(MAIN, "_count_enriched_today", side_effect=[0, 0]), \
             patch.object(MAIN, "_acquire_or_wait_enrichment_lease", return_value=("acquired", None, "db")), \
             patch.object(MAIN, "_release_enrichment_lease") as mock_release, \
             patch.object(MAIN, "_run_enrichment_pipeline", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                MAIN.enrichment_trigger()

        mock_release.assert_called_once()

    def test_held_timeout_returns_200_normal_and_409_force(self):
        today = date.today().isoformat()
        for force, expected_code in [(False, 200), (True, 409)]:
            with self._set_request(force=force), \
                 patch.object(MAIN, "get_signal_tickers", return_value=([{"ticker": "APP"}], today)), \
                 patch.object(MAIN, "_count_enriched_today", return_value=0), \
                 patch.object(MAIN, "_acquire_or_wait_enrichment_lease", return_value=("held", {"run_id": "r1"}, "db")), \
                 patch.object(MAIN, "_release_enrichment_lease") as mock_release, \
                 patch.object(MAIN, "_run_enrichment_pipeline") as mock_run:
                body, code = MAIN.enrichment_trigger()
            self.assertEqual(code, expected_code)
            self.assertEqual(body["status"], "already_running")
            self.assertEqual(body["holder"], "r1")
            mock_run.assert_not_called()
            mock_release.assert_not_called()

    def test_fail_open_runs_pipeline_without_releasing(self):
        today = date.today().isoformat()
        with self._set_request(force=False), \
             patch.object(MAIN, "get_signal_tickers", return_value=([{"ticker": "APP"}], today)), \
             patch.object(MAIN, "_count_enriched_today", return_value=0), \
             patch.object(MAIN, "_acquire_or_wait_enrichment_lease", return_value=("unavailable", None, None)), \
             patch.object(MAIN, "_release_enrichment_lease") as mock_release, \
             patch.object(MAIN, "_run_enrichment_pipeline", return_value=({"status": "success"}, 200)) as mock_run:
            body, code = MAIN.enrichment_trigger()

        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "success")
        mock_run.assert_called_once()
        mock_release.assert_not_called()


if __name__ == "__main__":
    unittest.main()
