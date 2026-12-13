import sqlite3
import asyncio
import multiprocessing
import time
import email.utils

import httpx
import pytest

from app.local_observer_outbox import SQLiteEventOutbox
from app.local_observer_publisher import LocalEventPublisher


def make_event(key="publisher-001"):
    return {
        "schema_version": 2,
        "event_type": "repository.change",
        "source": "local_observer",
        "summary": "Publisher test",
        "producer_id": "publisher-test",
        "source_instance_id": "host-test",
        "idempotency_key": key,
        "repository": "IA-LAB",
        "branch": "test",
        "git_head": "a" * 40,
        "payload": {},
    }


def make_publisher(tmp_path, handler, *, timeout=2, lease=10):
    outbox = SQLiteEventOutbox(tmp_path / "outbox.sqlite3")
    outbox.enqueue(make_event())
    transport = httpx.MockTransport(handler)
    client = httpx.AsyncClient(transport=transport, timeout=timeout)
    publisher = LocalEventPublisher(
        outbox,
        "https://ledger.test",
        client,
        lease_seconds=lease,
        timeout_seconds=timeout,
    )
    return outbox, client, publisher


def read_row(outbox):
    with sqlite3.connect(outbox.db_path) as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            "SELECT * FROM local_event_outbox WHERE producer_id=?",
            ("publisher-test",),
        ).fetchone()
    return dict(row)


def test_valid_ack_marks_event_delivered(tmp_path):
    def handler(request):
        assert request.url.path == "/api/project-memory/activity-events"
        body = __import__("json").loads(request.content)
        assert body["idempotency_key"] == "publisher-001"
        return httpx.Response(
            200,
            json={
                "id": 123,
                "event_id": "central-event-123",
                "recorded": True,
                "duplicate": False,
            },
        )

    outbox, client, publisher = make_publisher(tmp_path, handler)
    try:
        result = asyncio.run(publisher.publish_once())
    finally:
        asyncio.run(client.aclose())

    assert result["delivered"] == 1
    row = read_row(outbox)
    assert row["status"] == "delivered"
    assert row["ledger_event_id"] == "central-event-123"


def test_duplicate_ack_is_accepted_as_delivered(tmp_path):
    def handler(request):
        return httpx.Response(
            200,
            json={
                "event_id": "existing-central-event",
                "recorded": True,
                "duplicate": True,
            },
        )

    outbox, client, publisher = make_publisher(tmp_path, handler)
    try:
        result = asyncio.run(publisher.publish_once())
    finally:
        asyncio.run(client.aclose())

    assert result["delivered"] == 1
    assert read_row(outbox)["ledger_event_id"] == "existing-central-event"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"recorded": False, "event_id": "x"},
        {"recorded": True, "event_id": ""},
        {"recorded": True, "event_id": " x "},
        {"recorded": True, "event_id": "x", "duplicate": "yes"},
    ],
)
def test_invalid_ack_never_marks_delivered(tmp_path, body):
    def handler(request):
        return httpx.Response(200, json=body)

    outbox, client, publisher = make_publisher(tmp_path, handler)
    try:
        result = asyncio.run(publisher.publish_once())
    finally:
        asyncio.run(client.aclose())

    assert result["retryable"] == 1
    assert read_row(outbox)["status"] == "pending"
    assert read_row(outbox)["ledger_event_id"] is None


def test_409_marks_conflict(tmp_path):
    def handler(request):
        return httpx.Response(409)

    outbox, client, publisher = make_publisher(tmp_path, handler)
    try:
        result = asyncio.run(publisher.publish_once())
    finally:
        asyncio.run(client.aclose())

    assert result["conflict"] == 1
    assert read_row(outbox)["status"] == "conflict"


@pytest.mark.parametrize("status", [404, 413, 422])
def test_permanent_rejections_mark_failed(tmp_path, status):
    def handler(request):
        return httpx.Response(status)

    outbox, client, publisher = make_publisher(tmp_path, handler)
    try:
        result = asyncio.run(publisher.publish_once())
    finally:
        asyncio.run(client.aclose())

    assert result["failed"] == 1
    assert read_row(outbox)["status"] == "failed"


def test_429_respects_retry_after(tmp_path):
    def handler(request):
        return httpx.Response(429, headers={"Retry-After": "3600"})

    outbox, client, publisher = make_publisher(tmp_path, handler)
    try:
        result = asyncio.run(publisher.publish_once())
    finally:
        asyncio.run(client.aclose())

    assert result["retryable"] == 1
    row = read_row(outbox)
    assert row["status"] == "pending"
    assert row["next_attempt_at"] > 0


@pytest.mark.parametrize("status", [500, 502, 503])
def test_server_errors_remain_retryable(tmp_path, status):
    def handler(request):
        return httpx.Response(status)

    outbox, client, publisher = make_publisher(tmp_path, handler)
    try:
        result = asyncio.run(publisher.publish_once())
    finally:
        asyncio.run(client.aclose())

    assert result["retryable"] == 1
    assert read_row(outbox)["status"] == "pending"


def test_network_error_remains_retryable(tmp_path):
    def handler(request):
        raise httpx.ConnectError("simulated connection failure")

    outbox, client, publisher = make_publisher(tmp_path, handler)
    try:
        result = asyncio.run(publisher.publish_once())
    finally:
        asyncio.run(client.aclose())

    assert result["retryable"] == 1
    assert read_row(outbox)["status"] == "pending"


def test_lease_must_exceed_timeout(tmp_path):
    outbox = SQLiteEventOutbox(tmp_path / "outbox.sqlite3")
    client = httpx.AsyncClient()

    with pytest.raises(ValueError):
        LocalEventPublisher(
            outbox,
            "https://ledger.test",
            client,
            lease_seconds=5,
            timeout_seconds=5,
        )

    import asyncio
    asyncio.run(client.aclose())


def test_payload_identity_mismatch_is_rejected_without_http_publish(tmp_path):
    outbox = SQLiteEventOutbox(tmp_path / "outbox.sqlite3")
    outbox.enqueue(make_event())

    claimed = outbox.claim_pending(1, lease_seconds=10)
    assert len(claimed) == 1

    # Simulate inconsistent/corrupted payload after it was claimed.
    item = claimed[0]
    item["event"]["idempotency_key"] = "different-key"

    class NoNetworkClient:
        async def post(self, *args, **kwargs):
            raise AssertionError("HTTP must not be called for mismatched identity")

    publisher = LocalEventPublisher(
        outbox,
        "https://ledger.test",
        NoNetworkClient(),
        lease_seconds=10,
        timeout_seconds=2,
    )

    # Inject the claimed record to isolate identity validation.
    original_claim = outbox.claim_pending
    outbox.claim_pending = lambda *args, **kwargs: [item]

    try:
        result = asyncio.run(publisher.publish_once())
    finally:
        outbox.claim_pending = original_claim

    assert result["failed"] == 1
    row = read_row(outbox)
    assert row["status"] == "failed"
    assert row["ledger_event_id"] is None


def test_ack_then_local_crash_recovers_through_duplicate_ack(tmp_path):
    outbox = SQLiteEventOutbox(tmp_path / "outbox.sqlite3")
    outbox.enqueue(make_event())

    calls = []

    def handler(request):
        calls.append(request.headers.get("Idempotency-Key"))
        assert request.headers["Idempotency-Key"] == "publisher-001"
        return httpx.Response(
            200,
            json={
                "recorded": True,
                "event_id": "central-event-stable",
                "duplicate": len(calls) > 1,
            },
        )

    transport = httpx.MockTransport(handler)
    client = httpx.AsyncClient(transport=transport, timeout=2)

    publisher = LocalEventPublisher(
        outbox,
        "https://ledger.test",
        client,
        lease_seconds=10,
        timeout_seconds=2,
    )

    original_mark_delivered = outbox.mark_delivered

    def simulate_local_crash(*args, **kwargs):
        raise RuntimeError("simulated crash after central ACK")

    outbox.mark_delivered = simulate_local_crash

    try:
        try:
            asyncio.run(publisher.publish_once())
            raise AssertionError("Expected simulated local crash")
        except RuntimeError as exc:
            assert "simulated crash" in str(exc)
    finally:
        outbox.mark_delivered = original_mark_delivered

    # Simulate lease expiration after process restart.
    with sqlite3.connect(outbox.db_path) as db:
        db.execute(
            """
            UPDATE local_event_outbox
            SET lease_expires_at = 0
            WHERE producer_id = ? AND idempotency_key = ?
            """,
            ("publisher-test", "publisher-001"),
        )

    try:
        result = asyncio.run(publisher.publish_once())
    finally:
        asyncio.run(client.aclose())

    assert result["delivered"] == 1
    assert calls == ["publisher-001", "publisher-001"]

    row = read_row(outbox)
    assert row["status"] == "delivered"
    assert row["ledger_event_id"] == "central-event-stable"


def _claim_in_separate_process(db_path, start_event, result_queue):
    from app.local_observer_outbox import SQLiteEventOutbox

    outbox = SQLiteEventOutbox(db_path)
    start_event.wait(timeout=10)
    claimed = outbox.claim_pending(1, lease_seconds=30)
    result_queue.put(len(claimed))


def test_two_processes_cannot_claim_the_same_event(tmp_path):
    db_path = tmp_path / "multiprocess.sqlite3"
    outbox = SQLiteEventOutbox(db_path)
    outbox.enqueue(make_event("multiprocess-key"))

    context = multiprocessing.get_context("fork")
    start_event = context.Event()
    result_queue = context.Queue()

    processes = [
        context.Process(
            target=_claim_in_separate_process,
            args=(str(db_path), start_event, result_queue),
        )
        for _ in range(2)
    ]

    for process in processes:
        process.start()

    start_event.set()

    results = [result_queue.get(timeout=15) for _ in processes]

    for process in processes:
        process.join(timeout=15)
        assert process.exitcode == 0

    assert sorted(results) == [0, 1]


def test_retry_after_http_date_is_parsed_as_future_delay():
    future_timestamp = time.time() + 120
    retry_date = email.utils.formatdate(future_timestamp, usegmt=True)
    response = httpx.Response(
        429,
        headers={"Retry-After": retry_date},
    )

    delay = LocalEventPublisher._retry_after(response)

    assert 110 <= delay <= 120


def test_cli_disabled_does_not_create_http_client(monkeypatch, capsys):
    import app.publish_local_outbox as cli

    monkeypatch.setenv("IA_LAB_PUBLISH", "false")
    monkeypatch.delenv("IA_LAB_LEDGER_URL", raising=False)

    def forbidden_client(*args, **kwargs):
        raise AssertionError("HTTP client must not be created while disabled")

    monkeypatch.setattr(cli.httpx, "AsyncClient", forbidden_client)

    result = asyncio.run(cli.run_once())

    captured = capsys.readouterr()

    assert result == 2
    assert "PUBLISH_DISABLED" in captured.out


def test_total_request_timeout_keeps_event_pending(tmp_path):
    async def handler(request):
        await asyncio.sleep(0.15)
        return httpx.Response(
            200,
            json={"recorded": True, "event_id": "too-late"},
        )

    async def scenario():
        outbox = SQLiteEventOutbox(tmp_path / "timeout.sqlite3")
        outbox.enqueue(make_event())

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport, timeout=5) as client:
            publisher = LocalEventPublisher(
                outbox,
                "https://ledger.test",
                client,
                lease_seconds=2,
                timeout_seconds=0.03,
            )
            return await publisher.publish_once()

    result = asyncio.run(scenario())

    assert result["claimed"] == 1
    assert result["retryable"] == 1
    assert result["delivered"] == 0

    row = read_row(SQLiteEventOutbox(tmp_path / "timeout.sqlite3"))
    assert row["status"] == "pending"
    assert row["attempt_count"] == 1
    assert row["lease_token"] is None
    assert row["lease_expires_at"] is None


@pytest.mark.parametrize("timeout", [0, -1, float("nan"), float("inf"), True])
def test_invalid_total_timeout_is_rejected(tmp_path, timeout):
    outbox = SQLiteEventOutbox(tmp_path / "invalid-timeout.sqlite3")
    client = httpx.AsyncClient()

    try:
        with pytest.raises(ValueError):
            LocalEventPublisher(
                outbox,
                "https://ledger.test",
                client,
                lease_seconds=60,
                timeout_seconds=timeout,
            )
    finally:
        asyncio.run(client.aclose())


def test_total_timeout_is_stored(tmp_path):
    outbox = SQLiteEventOutbox(tmp_path / "stored-timeout.sqlite3")
    client = httpx.AsyncClient()

    try:
        publisher = LocalEventPublisher(
            outbox,
            "https://ledger.test",
            client,
            lease_seconds=10,
            timeout_seconds=2.5,
        )
        assert publisher.timeout_seconds == 2.5
    finally:
        asyncio.run(client.aclose())


def test_timeout_after_ledger_record_recovers_through_idempotent_ack(tmp_path):
    async def scenario():
        db_path = tmp_path / "idempotent-recovery.sqlite3"
        outbox = SQLiteEventOutbox(db_path)
        original_event = make_event("timeout-recovery-key")
        outbox.enqueue(original_event)

        # Simulated central Ledger idempotency registry.
        ledger_registry = {}
        request_keys = []
        ledger_writes = []

        async def handler(request):
            key = request.headers["Idempotency-Key"]
            payload = request.read()
            request_keys.append(key)

            if key in ledger_registry:
                return httpx.Response(
                    200,
                    json={
                        "recorded": True,
                        "duplicate": True,
                        "event_id": ledger_registry[key],
                    },
                )

            # The Ledger commits the event before the response is delayed.
            event_id = "central-event-timeout-recovery"
            ledger_registry[key] = event_id
            ledger_writes.append(payload)

            # The Publisher's total timeout will expire during this wait.
            await asyncio.sleep(0.15)

            return httpx.Response(
                200,
                json={
                    "recorded": True,
                    "duplicate": False,
                    "event_id": event_id,
                },
            )

        transport = httpx.MockTransport(handler)

        async with httpx.AsyncClient(
            transport=transport,
            timeout=5,
        ) as client:
            publisher = LocalEventPublisher(
                outbox,
                "https://ledger.test",
                client,
                batch_size=1,
                lease_seconds=2,
                timeout_seconds=0.03,
            )

            first = await publisher.publish_once()

            first_row = read_row(outbox)

            # The transport timed out, but the simulated Ledger committed.
            assert first["claimed"] == 1
            assert first["retryable"] == 1
            assert first["delivered"] == 0
            assert first_row["status"] == "pending"
            assert first_row["lease_token"] is None
            assert first_row["attempt_count"] == 1
            assert len(ledger_writes) == 1

            # Retry immediately: mark_failed released the lease.
            second = await publisher.publish_once()

        final_row = read_row(outbox)

        return (
            first,
            second,
            final_row,
            request_keys,
            ledger_registry,
            ledger_writes,
            original_event,
        )

    (
        first,
        second,
        final_row,
        request_keys,
        ledger_registry,
        ledger_writes,
        original_event,
    ) = asyncio.run(scenario())

    assert first["retryable"] == 1
    assert second["claimed"] == 1
    assert second["delivered"] == 1
    assert second["retryable"] == 0

    # Both HTTP attempts must carry the same idempotency identity.
    assert request_keys == [
        original_event["idempotency_key"],
        original_event["idempotency_key"],
    ]

    # The simulated central Ledger must have one committed record only.
    assert len(ledger_registry) == 1
    assert len(ledger_writes) == 1

    assert final_row["status"] == "delivered"
    assert final_row["ledger_event_id"] == "central-event-timeout-recovery"
    assert final_row["attempt_count"] == 1
    assert final_row["lease_token"] is None
    assert final_row["lease_expires_at"] is None


# LO02B8_PUBLISHER_TESTS

@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_retry_after_non_finite_values_are_ignored(value):
    response = httpx.Response(
        429,
        headers={"Retry-After": value},
    )
    assert LocalEventPublisher._retry_after(response) == 0.0


@pytest.mark.parametrize(
    "parameter,value",
    [
        ("batch_size", True),
        ("lease_seconds", True),
    ],
)
def test_publisher_rejects_boolean_integer_parameters(
    tmp_path, parameter, value
):
    outbox = SQLiteEventOutbox(tmp_path / f"{parameter}.sqlite3")
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200)
    ))

    kwargs = {
        "batch_size": 25,
        "lease_seconds": 60,
        "timeout_seconds": 10,
    }
    kwargs[parameter] = value

    try:
        with pytest.raises(ValueError):
            LocalEventPublisher(
                outbox,
                "https://ledger.test",
                client,
                **kwargs,
            )
    finally:
        asyncio.run(client.aclose())


# LO04A_CONTINUOUS_PUBLISHER_TESTS

def test_publisher_loop_runs_immediately_and_stops_cleanly():
    from app.publish_local_outbox import run_publisher_loop

    class FakePublisher:
        def __init__(self):
            self.calls = 0

        async def publish_once(self):
            self.calls += 1
            if self.calls == 2:
                stop_event.set()
            return {"claimed": 0, "delivered": 0}

    async def scenario():
        nonlocal stop_event
        stop_event = asyncio.Event()
        publisher = FakePublisher()

        await run_publisher_loop(
            publisher,
            stop_event,
            interval_seconds=0.001,
        )
        return publisher.calls

    stop_event = None
    calls = asyncio.run(scenario())

    assert calls == 2


def test_publisher_loop_continues_after_cycle_error():
    from app.publish_local_outbox import run_publisher_loop

    class FakePublisher:
        def __init__(self):
            self.calls = 0

        async def publish_once(self):
            self.calls += 1
            if self.calls == 1:
                raise OSError("simulated temporary failure")
            stop_event.set()
            return {"claimed": 1, "delivered": 1}

    async def scenario():
        nonlocal stop_event
        stop_event = asyncio.Event()
        publisher = FakePublisher()

        await run_publisher_loop(
            publisher,
            stop_event,
            interval_seconds=0.001,
        )
        return publisher.calls

    stop_event = None
    calls = asyncio.run(scenario())

    assert calls == 2


@pytest.mark.parametrize(
    "interval",
    [0, -1, float("nan"), float("inf"), True, "5"],
)
def test_publisher_loop_rejects_invalid_interval(interval):
    from app.publish_local_outbox import run_publisher_loop

    class FakePublisher:
        async def publish_once(self):
            return {}

    async def scenario():
        with pytest.raises(ValueError):
            await run_publisher_loop(
                FakePublisher(),
                asyncio.Event(),
                interval,
            )

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "value",
    ["0", "-1", "NaN", "Infinity", "-Infinity"],
)
def test_positive_float_rejects_invalid_interval_environment(
    monkeypatch, value
):
    from app.publish_local_outbox import positive_float

    monkeypatch.setenv("IA_LAB_PUBLISH_INTERVAL_SECONDS", value)

    with pytest.raises(ValueError):
        positive_float("IA_LAB_PUBLISH_INTERVAL_SECONDS", 5)


def test_cli_requires_exactly_one_mode(monkeypatch):
    import sys
    import app.publish_local_outbox as cli

    monkeypatch.setattr(sys, "argv", ["publish_local_outbox.py"])

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 2


def test_cli_rejects_both_modes(monkeypatch):
    import sys
    import app.publish_local_outbox as cli

    monkeypatch.setattr(
        sys,
        "argv",
        ["publish_local_outbox.py", "--once", "--loop"],
    )

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 2


# LO04B_SQLITE_DIAGNOSTIC_TESTS

def test_run_once_reports_sqlite_initialization_error(monkeypatch, capsys):
    import sqlite3
    import app.publish_local_outbox as cli

    monkeypatch.setenv("IA_LAB_PUBLISH", "true")
    monkeypatch.setenv("IA_LAB_LEDGER_URL", "https://ledger.test")
    monkeypatch.setenv("IA_LAB_ACTIVITY_INGEST_TOKEN", "t" * 43)

    def broken_outbox(*args, **kwargs):
        raise sqlite3.OperationalError("simulated database failure")

    monkeypatch.setattr(cli, "SQLiteEventOutbox", broken_outbox)

    result = asyncio.run(cli.run_once())
    captured = capsys.readouterr()

    assert result == 2
    assert "SQLITE_ERROR" in captured.out
    assert "simulated database failure" in captured.out


def test_run_loop_reports_sqlite_initialization_error(monkeypatch, capsys):
    import sqlite3
    import app.publish_local_outbox as cli

    monkeypatch.setenv("IA_LAB_PUBLISH", "true")
    monkeypatch.setenv("IA_LAB_LEDGER_URL", "https://ledger.test")
    monkeypatch.setenv("IA_LAB_ACTIVITY_INGEST_TOKEN", "t" * 43)

    def broken_outbox(*args, **kwargs):
        raise sqlite3.OperationalError("simulated database failure")

    monkeypatch.setattr(cli, "SQLiteEventOutbox", broken_outbox)

    result = asyncio.run(cli.run_loop(asyncio.Event()))
    captured = capsys.readouterr()

    assert result == 2
    assert "SQLITE_ERROR" in captured.err
    assert "simulated database failure" in captured.err


def test_sqlite_error_during_cycle_does_not_stop_worker():
    from app.publish_local_outbox import run_publisher_loop

    async def scenario():
        stop_event = asyncio.Event()
        calls = 0

        class StoppingPublisher:
            async def publish_once(self):
                nonlocal calls
                calls += 1
                if calls == 1:
                    raise __import__("sqlite3").OperationalError(
                        "temporary database failure"
                    )
                stop_event.set()
                return {"claimed": 0, "delivered": 0}

        await run_publisher_loop(
            StoppingPublisher(),
            stop_event,
            interval_seconds=0.001,
        )
        return calls

    assert asyncio.run(scenario()) == 2


def test_publisher_sends_configured_bearer_token(tmp_path):
    token = "a" * 43
    seen = []

    def handler(request):
        seen.append(request.headers.get("Authorization"))
        return httpx.Response(200, json={"recorded": True, "event_id": "authenticated-central-event"})

    async def scenario():
        outbox = SQLiteEventOutbox(tmp_path / "authenticated-outbox.sqlite3")
        outbox.enqueue(make_event())
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            publisher = LocalEventPublisher(outbox, "https://ledger.test", client, lease_seconds=10, timeout_seconds=2, auth_token=token)
            return await publisher.publish_once()

    result = asyncio.run(scenario())
    assert result["delivered"] == 1
    assert seen == [f"Bearer {token}"]


def test_publisher_rejects_short_auth_token(tmp_path):
    outbox = SQLiteEventOutbox(tmp_path / "short-token.sqlite3")
    client = httpx.AsyncClient()
    try:
        with pytest.raises(ValueError):
            LocalEventPublisher(outbox, "https://ledger.test", client, lease_seconds=10, timeout_seconds=2, auth_token="short")
    finally:
        asyncio.run(client.aclose())


def test_cli_requires_service_auth_token(monkeypatch):
    import app.publish_local_outbox as cli
    monkeypatch.setenv("IA_LAB_LEDGER_URL", "https://ledger.test")
    monkeypatch.setenv("IA_LAB_ACTIVITY_INGEST_TOKEN", "t" * 43)
    monkeypatch.delenv("IA_LAB_ACTIVITY_INGEST_TOKEN", raising=False)
    with pytest.raises(ValueError, match="IA_LAB_ACTIVITY_INGEST_TOKEN"):
        cli.publisher_configuration()


@pytest.mark.parametrize("status", [401, 403])
def test_authentication_rejection_is_permanent_and_does_not_leak_token(tmp_path, status):
    secret = "s" * 43

    def handler(request):
        assert request.headers["Authorization"] == f"Bearer {secret}"
        return httpx.Response(status, text="credentials rejected")

    async def scenario():
        outbox = SQLiteEventOutbox(tmp_path / f"auth-{status}.sqlite3")
        outbox.enqueue(make_event())
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            publisher = LocalEventPublisher(
                outbox, "https://ledger.test", client,
                lease_seconds=10, timeout_seconds=2, auth_token=secret,
            )
            result = await publisher.publish_once()
        return result, read_row(outbox)

    result, row = asyncio.run(scenario())
    assert result["failed"] == 1
    assert result["retryable"] == 0
    assert row["status"] == "failed"
    assert secret not in str(row)


@pytest.mark.parametrize("url", [
    "http://ledger.test",
    "http://192.0.2.10",
    "ftp://ledger.test",
    "https://user:pass@ledger.test",
    "https://ledger.test/path?token=x",
])
def test_publisher_rejects_unsafe_ledger_urls(tmp_path, url):
    outbox = SQLiteEventOutbox(tmp_path / "unsafe-url.sqlite3")
    client = httpx.AsyncClient()
    try:
        with pytest.raises(ValueError):
            LocalEventPublisher(
                outbox, url, client,
                lease_seconds=10, timeout_seconds=2,
            )
    finally:
        asyncio.run(client.aclose())


@pytest.mark.parametrize("url", [
    "http://localhost", "http://127.0.0.1:8000", "http://[::1]:8000",
    "https://ledger.test",
])
def test_publisher_accepts_https_or_loopback_http_urls(tmp_path, url):
    outbox = SQLiteEventOutbox(tmp_path / "safe-url.sqlite3")
    client = httpx.AsyncClient()
    try:
        publisher = LocalEventPublisher(
            outbox, url, client,
            lease_seconds=10, timeout_seconds=2,
        )
        assert publisher.endpoint.startswith(url + "/api/")
    finally:
        asyncio.run(client.aclose())


# LO04C_AUDITED_FAILED_EVENT_RECOVERY

def test_manual_recovery_requeues_failed_event_and_audits_operator_action(tmp_path):
    import json

    outbox = SQLiteEventOutbox(tmp_path / "manual-recovery.sqlite3")
    receipt = outbox.enqueue(make_event("recover-me"))
    outbox.mark_failed(
        "publisher-test",
        "recover-me",
        "HTTP 401: credentials rejected",
        retryable=False,
    )
    before = read_row(outbox)

    assert outbox.recover_failed(
        receipt["outbox_id"],
        operator="operator-test",
        reason="Credentials corrected and endpoint independently verified",
    ) is True

    after = read_row(outbox)
    assert after["status"] == "pending"
    assert after["event_json"] == before["event_json"]
    assert after["fingerprint"] == before["fingerprint"]
    assert after["idempotency_key"] == before["idempotency_key"]
    assert after["attempt_count"] == before["attempt_count"]
    assert after["last_error"] is None
    assert after["next_attempt_at"] is None
    assert after["lease_token"] is None
    assert after["ledger_event_id"] is None

    with sqlite3.connect(outbox.db_path) as db:
        db.row_factory = sqlite3.Row
        audit = db.execute(
            "SELECT * FROM local_event_outbox_recovery_audit WHERE outbox_id = ?",
            (receipt["outbox_id"],),
        ).fetchone()

    assert audit is not None
    assert audit["operator"] == "operator-test"
    assert audit["reason"] == "Credentials corrected and endpoint independently verified"
    assert audit["previous_error"] == "HTTP 401: credentials rejected"


def test_manual_recovery_is_rejected_for_missing_delivered_or_conflicted_rows(tmp_path):
    outbox = SQLiteEventOutbox(tmp_path / "recovery-guards.sqlite3")

    delivered = outbox.enqueue(make_event("already-delivered"))
    outbox.mark_delivered(
        "publisher-test",
        "already-delivered",
        "central-event-already-delivered",
    )

    conflicted = outbox.enqueue(make_event("already-conflicted"))
    claimed = outbox.claim_pending(1, lease_seconds=10)
    assert claimed[0]["idempotency_key"] == "already-conflicted"
    outbox.mark_conflict(
        "publisher-test",
        "already-conflicted",
        "HTTP 409: idempotency conflict",
        lease_token=claimed[0]["lease_token"],
    )

    kwargs = {
        "operator": "operator-test",
        "reason": "Manual recovery guard test",
    }
    assert outbox.recover_failed(999999, **kwargs) is False
    assert outbox.recover_failed(delivered["outbox_id"], **kwargs) is False
    assert outbox.recover_failed(conflicted["outbox_id"], **kwargs) is False

    with sqlite3.connect(outbox.db_path) as db:
        count = db.execute(
            "SELECT COUNT(*) FROM local_event_outbox_recovery_audit"
        ).fetchone()[0]
    assert count == 0


@pytest.mark.parametrize(
    "operator,reason",
    [
        ("", "Valid reason"),
        (" operator", "Valid reason"),
        ("operator", ""),
        ("operator", " reason"),
        ("x" * 129, "Valid reason"),
        ("operator", "x" * 1001),
    ],
)
def test_manual_recovery_requires_bounded_audit_metadata(
    tmp_path, operator, reason
):
    outbox = SQLiteEventOutbox(tmp_path / "recovery-validation.sqlite3")
    receipt = outbox.enqueue(make_event("recovery-validation"))
    outbox.mark_failed(
        "publisher-test",
        "recovery-validation",
        "permanent rejection",
        retryable=False,
    )

    with pytest.raises(ValueError):
        outbox.recover_failed(
            receipt["outbox_id"],
            operator=operator,
            reason=reason,
        )

    assert read_row(outbox)["status"] == "failed"


def test_recovery_cli_is_local_only_and_does_not_require_publish_enablement(
    tmp_path, monkeypatch, capsys
):
    import app.publish_local_outbox as cli

    db_path = tmp_path / "cli-recovery.sqlite3"
    monkeypatch.setenv("IA_LAB_OUTBOX_DB", str(db_path))
    monkeypatch.setenv("IA_LAB_PUBLISH", "false")
    outbox = SQLiteEventOutbox(db_path)
    receipt = outbox.enqueue(make_event("cli-recovery"))
    outbox.mark_failed(
        "publisher-test",
        "cli-recovery",
        "HTTP 403: forbidden",
        retryable=False,
    )

    result = cli.run_recover_failed(
        receipt["outbox_id"],
        operator="operator-test",
        reason="Credential fixed and target verified",
    )
    captured = capsys.readouterr()

    assert result == 0
    assert "RECOVERY_RESULT=requeued" in captured.out
    assert read_row(outbox)["status"] == "pending"


def test_recovery_cli_returns_distinct_code_when_row_is_not_recoverable(
    tmp_path, monkeypatch, capsys
):
    import app.publish_local_outbox as cli

    monkeypatch.setenv("IA_LAB_OUTBOX_DB", str(tmp_path / "cli-guard.sqlite3"))
    result = cli.run_recover_failed(
        987654,
        operator="operator-test",
        reason="Unknown row guard test",
    )
    captured = capsys.readouterr()

    assert result == 3
    assert "RECOVERY_RESULT=not_recoverable" in captured.out
