from __future__ import annotations

import asyncio

import email.utils
import math
import time
from datetime import timezone
from urllib.parse import urlsplit
from typing import Any

import httpx


LEDGER_ENDPOINT = "/api/project-memory/activity-events"


class LocalEventPublisher:
    """Publish leased local outbox events to the central Activity Ledger."""

    def __init__(
        self,
        outbox: Any,
        ledger_url: str,
        client: httpx.AsyncClient,
        *,
        batch_size: int = 25,
        lease_seconds: int = 60,
        timeout_seconds: float = 20,
        auth_token: str | None = None,
    ) -> None:
        if not isinstance(ledger_url, str) or not ledger_url.strip():
            raise ValueError("ledger_url is required")
        parsed_url = urlsplit(ledger_url)
        if (
            parsed_url.scheme not in {"http", "https"}
            or not parsed_url.hostname
            or parsed_url.username is not None
            or parsed_url.password is not None
            or parsed_url.query
            or parsed_url.fragment
        ):
            raise ValueError("ledger_url must be a valid HTTP(S) origin without credentials, query, or fragment")
        if parsed_url.scheme == "http" and parsed_url.hostname.lower() not in {
            "localhost", "127.0.0.1", "::1"
        }:
            raise ValueError("ledger_url must use HTTPS for non-loopback destinations")
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or not 1 <= batch_size <= 1000:
            raise ValueError("batch_size must be between 1 and 1000")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 1 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 1 and 3600")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
            or lease_seconds <= timeout_seconds
        ):
            raise ValueError(
                "timeout_seconds must be finite and positive, "
                "and lease_seconds must be greater than timeout_seconds"
            )

        self.outbox = outbox
        self.endpoint = ledger_url.rstrip("/") + LEDGER_ENDPOINT
        self.client = client
        self.batch_size = batch_size
        self.lease_seconds = lease_seconds
        self.timeout_seconds = float(timeout_seconds)
        if auth_token is not None and (not isinstance(auth_token, str) or len(auth_token) < 32):
            raise ValueError('auth_token must contain at least 32 characters')
        self.auth_token = auth_token

    @staticmethod
    def _retry_after(response: httpx.Response) -> float:
        value = response.headers.get("Retry-After")
        if not value:
            return 0.0

        try:
            delay = float(value)
            return max(0.0, delay) if math.isfinite(delay) else 0.0
        except (TypeError, ValueError, OverflowError):
            pass

        try:
            parsed = email.utils.parsedate_to_datetime(value)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return max(0.0, parsed.timestamp() - time.time())
        except (TypeError, ValueError, OverflowError):
            return 0.0

    @staticmethod
    def _identity(event: dict[str, Any]) -> tuple[str, str]:
        producer_id = event.get("producer_id")
        idempotency_key = event.get("idempotency_key")

        if (
            not isinstance(producer_id, str)
            or not producer_id.strip()
            or not isinstance(idempotency_key, str)
            or not idempotency_key.strip()
        ):
            raise ValueError("event identity is invalid")

        return producer_id, idempotency_key

    @staticmethod
    def _valid_ack(response: httpx.Response) -> str | None:
        try:
            body = response.json()
        except (ValueError, TypeError):
            return None

        if not isinstance(body, dict):
            return None
        if body.get("recorded") is not True:
            return None

        event_id = body.get("event_id")
        if (
            not isinstance(event_id, str)
            or not event_id
            or event_id != event_id.strip()
        ):
            return None

        if "duplicate" in body and not isinstance(body["duplicate"], bool):
            return None

        return event_id

    async def publish_once(self) -> dict[str, int]:
        result = {
            "claimed": 0,
            "delivered": 0,
            "retryable": 0,
            "failed": 0,
            "conflict": 0,
            "lease_lost": 0,
        }

        claimed = self.outbox.claim_pending(
            self.batch_size,
            lease_seconds=self.lease_seconds,
        )
        result["claimed"] = len(claimed)

        for item in claimed:
            event = item.get("event")
            token = item.get("lease_token")

            if not isinstance(event, dict) or not isinstance(token, str) or not token:
                result["lease_lost"] += 1
                continue

            row_producer_id = item.get("producer_id")
            row_idempotency_key = item.get("idempotency_key")

            try:
                producer_id, idempotency_key = self._identity(event)

                if (
                    producer_id != row_producer_id
                    or idempotency_key != row_idempotency_key
                ):
                    raise ValueError(
                        "Stored event identity does not match outbox row"
                    )

            except ValueError:
                if (
                    not isinstance(row_producer_id, str)
                    or not row_producer_id.strip()
                    or not isinstance(row_idempotency_key, str)
                    or not row_idempotency_key.strip()
                ):
                    result["lease_lost"] += 1
                    continue

                changed = self.outbox.mark_failed(
                    row_producer_id,
                    row_idempotency_key,
                    "Invalid or mismatched event identity in stored payload",
                    retryable=False,
                    lease_token=token,
                )
                result["failed" if changed else "lease_lost"] += 1
                continue

            renewed = self.outbox.renew_lease(
                producer_id,
                idempotency_key,
                token,
                lease_seconds=self.lease_seconds,
            )
            if not renewed:
                result["lease_lost"] += 1
                continue

            try:
                async with asyncio.timeout(self.timeout_seconds):
                    response = await self.client.post(
                        self.endpoint,
                        json=event,
                        headers={
                            "Content-Type": "application/json",
                            "Idempotency-Key": idempotency_key,
                            **({"Authorization": f"Bearer {self.auth_token}"} if self.auth_token is not None else {}),
                        },
                    )
            except (
                TimeoutError,
                httpx.TimeoutException,
                httpx.RequestError,
            ) as exc:
                changed = self.outbox.mark_failed(
                    producer_id,
                    idempotency_key,
                    f"Transport error: {type(exc).__name__}",
                    retryable=True,
                    lease_token=token,
                )
                result["retryable" if changed else "lease_lost"] += 1
                continue

            status = response.status_code

            if status == 200:
                ledger_event_id = self._valid_ack(response)
                if ledger_event_id is None:
                    changed = self.outbox.mark_failed(
                        producer_id,
                        idempotency_key,
                        "Invalid Activity Ledger ACK",
                        retryable=True,
                        lease_token=token,
                    )
                    result["retryable" if changed else "lease_lost"] += 1
                    continue

                changed = self.outbox.mark_delivered(
                    producer_id,
                    idempotency_key,
                    ledger_event_id,
                    lease_token=token,
                )
                result["delivered" if changed else "lease_lost"] += 1
                continue

            if status == 409:
                changed = self.outbox.mark_conflict(
                    producer_id,
                    idempotency_key,
                    "Activity Ledger idempotency conflict (HTTP 409)",
                    lease_token=token,
                )
                result["conflict" if changed else "lease_lost"] += 1
                continue

            if status in (404, 413, 422):
                changed = self.outbox.mark_failed(
                    producer_id,
                    idempotency_key,
                    f"Permanent Activity Ledger rejection (HTTP {status})",
                    retryable=False,
                    lease_token=token,
                )
                result["failed" if changed else "lease_lost"] += 1
                continue

            if status == 429:
                delay = self._retry_after(response)
                changed = self.outbox.mark_failed(
                    producer_id,
                    idempotency_key,
                    "Activity Ledger rate limit (HTTP 429)",
                    retryable=True,
                    lease_token=token,
                    retry_after_seconds=delay,
                )
                result["retryable" if changed else "lease_lost"] += 1
                continue

            if 500 <= status <= 599:
                changed = self.outbox.mark_failed(
                    producer_id,
                    idempotency_key,
                    f"Activity Ledger server error (HTTP {status})",
                    retryable=True,
                    lease_token=token,
                )
                result["retryable" if changed else "lease_lost"] += 1
                continue

            # Unexpected HTTP statuses are treated as permanent rejection.
            changed = self.outbox.mark_failed(
                producer_id,
                idempotency_key,
                f"Unexpected Activity Ledger response (HTTP {status})",
                retryable=False,
                lease_token=token,
            )
            result["failed" if changed else "lease_lost"] += 1

        return result
