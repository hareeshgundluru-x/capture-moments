"""One immutable event identity per booking transition, with leased delivery."""

from datetime import UTC, datetime, timedelta

from .events import log
from .store import Conflict, now


def after(seconds):
    return (datetime.now(UTC) + timedelta(seconds=seconds)).isoformat()


def commit(db, adapter, booking, event, *related, guards=()):
    item = {
        "id": f"event:{booking['id']}:{event}",
        "kind": "OUTBOX",
        "booking": booking["id"],
        "event": event,
        "attempts": 0,
        "due": now(),
        "state": "pending",
        "history": [],
    }
    db.save(booking, *related, item, guards=guards)
    log.info("booking.%s %s committed", event, booking["id"])
    # Never put a remote publish on the HTTP path.
    if adapter.mode != "sns":
        try:
            deliver(db, adapter, item)
        except Exception:  # noqa: BLE001 - isolate external delivery after commit
            log.exception("notification.deferred")


def deliver(db, adapter, item):
    if item["kind"] != "OUTBOX" or item["due"] > now():
        return False
    # Compare-and-swap prevents competing workers or stale GSI reads winning.
    item.update(state="leased", due=after(180))
    try:
        db.save(item)
    except Conflict:
        return False
    item["attempts"] += 1
    if item["event"] == "reminder":
        b = db.get(item["booking"])
        if b["status"] != "CONFIRMED" or b["start"] <= now():
            item.update(kind="SKIPPED", state="obsolete")
            db.save(item)
            return True
    try:
        success = adapter.send({"id": item["booking"]}, item["event"])
    except Exception:  # noqa: BLE001 - isolate external delivery after commit
        log.exception("notification.failed")
        success = False
    if success:
        item.update(
            kind="DELIVERED",
            state="accepted" if adapter.mode == "sns" else adapter.mode,
        )
    elif item["attempts"] >= adapter.max_attempts:
        item.update(kind="FAILED", state="exhausted")
        log.error("notification.exhausted %s", item["id"])
    else:
        delay = min(86400, adapter.retry_seconds * 2 ** (int(item["attempts"]) - 1))
        item.update(state="retry", due=after(delay))
    item["history"].append([now(), adapter.mode, item["state"]])
    db.save(item)
    log.info("notification.%s %s", item["state"], item["id"])
    return True


def process(db, adapter, limit):
    count = 0
    for item in db.iter_rows("OUTBOX", ascending=True):
        if deliver(db, adapter, item):
            count += 1
            if count >= limit:
                break
    return count


def history(db, booking_id):
    """Load the bounded set of lifecycle events without a table scan."""
    rows = []
    for event in (
        "requested",
        "confirmed",
        "cancelled",
        "rejected",
        "completed",
        "reminder",
    ):
        row = db.get(f"event:{booking_id}:{event}")
        if row:
            rows.append(row)
    return sorted(rows, key=lambda item: item["created"])
