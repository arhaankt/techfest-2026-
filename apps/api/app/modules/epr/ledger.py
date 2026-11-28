"""SHA-256 hash-chained append-only audit ledger and verification."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.epr.models import EprLedgerEventRecord
from app.modules.epr.schemas import EprLedgerEventView, EprLedgerVerificationResult


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_json(payload: dict[str, Any]) -> str:
    """Serialize payload deterministically for reproducible SHA-256 hashing."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def compute_ledger_hash(
    *,
    seq: int,
    event_timestamp: str,
    event_type: str,
    batch_id: str,
    actor: str | None,
    previous_hash: str,
    payload_json: str,
) -> str:
    """Compute SHA-256 digest binding sequence, event metadata, previous hash, and canonical payload."""
    material = "|".join(
        [
            str(seq),
            event_timestamp,
            event_type,
            batch_id,
            actor or "",
            previous_hash,
            payload_json,
        ]
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def append_ledger_event(
    db: Session,
    *,
    batch_id: str,
    event_type: str,
    payload: dict[str, Any],
    actor: str | None = None,
) -> EprLedgerEventRecord:
    """Append a new immutable SHA-256 chained event to the EPR ledger."""
    last = db.scalar(
        select(EprLedgerEventRecord).order_by(EprLedgerEventRecord.seq.desc()).limit(1)
    )
    next_seq = (last.seq + 1) if last is not None else 1
    prev_hash = last.event_hash if last is not None else "GENESIS"
    now_iso = _utc_now_iso()
    cleaned_actor = actor.strip() if (actor and actor.strip()) else None
    payload_str = canonical_json(payload)

    ev_hash = compute_ledger_hash(
        seq=next_seq,
        event_timestamp=now_iso,
        event_type=event_type,
        batch_id=batch_id,
        actor=cleaned_actor,
        previous_hash=prev_hash,
        payload_json=payload_str,
    )

    row = EprLedgerEventRecord(
        seq=next_seq,
        id=f"LED-{uuid.uuid4().hex[:10].upper()}",
        batch_id=batch_id,
        event_type=event_type,
        actor=cleaned_actor,
        payload_json=payload_str,
        previous_hash=prev_hash,
        event_hash=ev_hash,
        event_timestamp=now_iso,
    )
    db.add(row)
    db.flush()
    return row


def verify_entire_ledger(db: Session) -> EprLedgerVerificationResult:
    """Recompute every SHA-256 hash in order and verify previous-hash links."""
    rows = db.scalars(
        select(EprLedgerEventRecord).order_by(EprLedgerEventRecord.seq.asc())
    ).all()
    now_iso = _utc_now_iso()

    if not rows:
        return EprLedgerVerificationResult(
            integrity_status="EMPTY",
            total_records_checked=0,
            valid_records=0,
            invalid_records=0,
            corrupted_event_ids=[],
            verified_at=now_iso,
            summary="No ledger events recorded yet.",
        )

    corrupted_ids: list[str] = []
    expected_prev = "GENESIS"

    for idx, row in enumerate(rows, start=1):
        link_ok = row.previous_hash == expected_prev and row.seq == idx
        recomputed = compute_ledger_hash(
            seq=row.seq,
            event_timestamp=row.event_timestamp,
            event_type=row.event_type,
            batch_id=row.batch_id,
            actor=row.actor,
            previous_hash=row.previous_hash,
            payload_json=row.payload_json,
        )
        hash_ok = row.event_hash == recomputed

        if not (link_ok and hash_ok):
            corrupted_ids.append(row.id)

        expected_prev = row.event_hash

    total = len(rows)
    invalid_count = len(corrupted_ids)
    valid_count = total - invalid_count
    status = "VALID" if invalid_count == 0 else "TAMPER_DETECTED"
    summary = (
        f"Verified {total} ledger record(s): all SHA-256 hashes and chain links match."
        if invalid_count == 0
        else f"TAMPER DETECTED: {invalid_count} of {total} ledger record(s) failed hash-chain verification."
    )

    return EprLedgerVerificationResult(
        integrity_status=status,
        total_records_checked=total,
        valid_records=valid_count,
        invalid_records=invalid_count,
        corrupted_event_ids=corrupted_ids,
        verified_at=now_iso,
        summary=summary,
    )


def list_ledger_events_for_batch(db: Session, batch_id: str) -> list[EprLedgerEventView]:
    rows = db.scalars(
        select(EprLedgerEventRecord)
        .where(EprLedgerEventRecord.batch_id == batch_id)
        .order_by(EprLedgerEventRecord.seq.asc())
    ).all()
    return [
        EprLedgerEventView(
            seq=r.seq,
            id=r.id,
            batch_id=r.batch_id,
            event_type=r.event_type,
            actor=r.actor,
            payload_json=r.payload_json,
            previous_hash=r.previous_hash,
            event_hash=r.event_hash,
            event_timestamp=r.event_timestamp,
        )
        for r in rows
    ]
