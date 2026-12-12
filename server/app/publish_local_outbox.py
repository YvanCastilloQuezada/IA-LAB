from __future__ import annotations

import argparse
import asyncio
import math
import os
import signal
import sqlite3
import sys
from pathlib import Path

import httpx

from .local_observer_outbox import SQLiteEventOutbox
from .local_observer_publisher import LocalEventPublisher


def resolve_outbox_db_path() -> Path | None:
    configured = os.getenv("IA_LAB_OUTBOX_DB", "").strip()
    if not configured:
        return None

    path = Path(configured).expanduser()
    if not path.is_absolute():
        repository_root = Path(__file__).resolve().parents[2]
        path = repository_root / path

    return path


def positive_int(name: str, default: int) -> int:
    value = int(os.getenv(name, str(default)))
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def positive_float(name: str, default: float) -> float:
    value = float(os.getenv(name, str(default)))
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and positive")
    return value


def publishing_enabled() -> bool:
    return os.getenv("IA_LAB_PUBLISH", "false").strip().lower() in {
        "1", "true", "yes", "on"
    }


def publisher_configuration() -> tuple[str, str, int, float, int, float]:
    ledger_url = os.getenv("IA_LAB_LEDGER_URL", "").strip()
    if not ledger_url:
        raise ValueError("IA_LAB_LEDGER_URL is required.")

    auth_token = os.getenv("IA_LAB_ACTIVITY_INGEST_TOKEN", "")
    if len(auth_token) < 32:
        raise ValueError("IA_LAB_ACTIVITY_INGEST_TOKEN is required and must contain at least 32 characters.")

    batch_size = positive_int("IA_LAB_PUBLISH_BATCH_SIZE", 25)
    timeout = positive_float("IA_LAB_PUBLISH_TIMEOUT_SECONDS", 20)
    lease = positive_int("IA_LAB_PUBLISH_LEASE_SECONDS", 60)
    interval = positive_float("IA_LAB_PUBLISH_INTERVAL_SECONDS", 5)

    if lease <= timeout:
        raise ValueError(
            "Lease duration must be greater than HTTP timeout."
        )

    return ledger_url, auth_token, batch_size, timeout, lease, interval


async def run_publisher_loop(
    publisher: LocalEventPublisher,
    stop_event: asyncio.Event,
    interval_seconds: float,
) -> None:
    if (
        isinstance(interval_seconds, bool)
        or not isinstance(interval_seconds, (int, float))
        or not math.isfinite(interval_seconds)
        or interval_seconds <= 0
    ):
        raise ValueError("interval_seconds must be finite and positive")

    cycle = 0

    while not stop_event.is_set():
        cycle += 1
        try:
            result = await publisher.publish_once()
            print(
                f"PUBLISH_CYCLE={cycle}",
                flush=True,
            )
            for key, value in result.items():
                print(f"{key.upper()}={value}", flush=True)

        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(
                f"PUBLISH_CYCLE_ERROR={cycle}: "
                f"{type(exc).__name__}: {exc}",
                file=sys.stderr,
                flush=True,
            )

        if stop_event.is_set():
            break

        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=interval_seconds,
            )
        except TimeoutError:
            pass

    print("PUBLISH_LOOP_STOPPED", flush=True)


def run_recover_failed(outbox_id: int, *, operator: str, reason: str) -> int:
    """Run an explicit local-only recovery of one failed Outbox row."""
    try:
        outbox = SQLiteEventOutbox(resolve_outbox_db_path())
        recovered = outbox.recover_failed(
            outbox_id,
            operator=operator,
            reason=reason,
        )
        print(
            "RECOVERY_RESULT="
            + ("requeued" if recovered else "not_recoverable")
        )
        return 0 if recovered else 3
    except (ValueError, OSError, sqlite3.Error) as exc:
        prefix = "SQLITE_ERROR" if isinstance(exc, sqlite3.Error) else "RECOVERY_ERROR"
        print(f"{prefix}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


async def run_once() -> int:
    if not publishing_enabled():
        print("PUBLISH_DISABLED: set IA_LAB_PUBLISH=true to enable publishing.")
        return 2

    try:
        ledger_url, auth_token, batch_size, timeout, lease, _ = publisher_configuration()

        outbox = SQLiteEventOutbox(resolve_outbox_db_path())

        async with httpx.AsyncClient(timeout=timeout) as client:
            publisher = LocalEventPublisher(
                outbox,
                ledger_url,
                client,
                batch_size=batch_size,
                lease_seconds=lease,
                timeout_seconds=timeout,
                auth_token=auth_token,
            )
            result = await publisher.publish_once()

        for key, value in result.items():
            print(f"{key.upper()}={value}")

        return 0

    except (ValueError, OSError, sqlite3.Error) as exc:
        prefix = "SQLITE_ERROR" if isinstance(exc, sqlite3.Error) else "CONFIG_OR_RUNTIME_ERROR"
        print(f"{prefix}: {type(exc).__name__}: {exc}")
        return 2


async def run_loop(stop_event: asyncio.Event) -> int:
    if not publishing_enabled():
        print("PUBLISH_DISABLED: set IA_LAB_PUBLISH=true to enable publishing.")
        return 2

    try:
        ledger_url, auth_token, batch_size, timeout, lease, interval = (
            publisher_configuration()
        )

        outbox = SQLiteEventOutbox(resolve_outbox_db_path())

        async with httpx.AsyncClient(timeout=timeout) as client:
            publisher = LocalEventPublisher(
                outbox,
                ledger_url,
                client,
                batch_size=batch_size,
                lease_seconds=lease,
                timeout_seconds=timeout,
                auth_token=auth_token,
            )

            print(
                "PUBLISH_LOOP_STARTED "
                f"interval_seconds={interval} "
                f"batch_size={batch_size}",
                flush=True,
            )

            await run_publisher_loop(
                publisher,
                stop_event,
                interval,
            )

        return 0

    except (ValueError, OSError, sqlite3.Error) as exc:
        prefix = "SQLITE_ERROR" if isinstance(exc, sqlite3.Error) else "CONFIG_OR_RUNTIME_ERROR"
        print(
            f"{prefix}: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 2


async def run_loop_with_signals() -> int:
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    installed_signals: list[signal.Signals] = []

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
            installed_signals.append(sig)
        except (NotImplementedError, RuntimeError):
            # Signal handlers may be unavailable in embedded/test loops.
            pass

    try:
        return await run_loop(stop_event)
    finally:
        for sig in installed_signals:
            loop.remove_signal_handler(sig)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Publish events from the IA-LAB local event outbox."
    )
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--once",
        action="store_true",
        help="Publish one batch and exit.",
    )
    modes.add_argument(
        "--loop",
        action="store_true",
        help="Run continuous publishing until SIGINT or SIGTERM.",
    )
    modes.add_argument(
        "--recover-failed",
        type=int,
        metavar="OUTBOX_ID",
        help="Explicitly requeue one failed Outbox row; does not publish it.",
    )
    parser.add_argument(
        "--operator",
        help="Required operator identifier for --recover-failed.",
    )
    parser.add_argument(
        "--reason",
        help="Required reason for --recover-failed; recorded in the local audit table.",
    )

    args = parser.parse_args()

    if args.recover_failed is not None:
        if not args.operator or not args.reason:
            parser.error("--recover-failed requires both --operator and --reason")
        result = run_recover_failed(
            args.recover_failed,
            operator=args.operator,
            reason=args.reason,
        )
    elif args.once:
        if args.operator is not None or args.reason is not None:
            parser.error("--operator and --reason are only valid with --recover-failed")
        result = asyncio.run(run_once())
    else:
        if args.operator is not None or args.reason is not None:
            parser.error("--operator and --reason are only valid with --recover-failed")
        result = asyncio.run(run_loop_with_signals())

    sys.exit(result)


if __name__ == "__main__":
    main()
