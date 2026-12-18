"""Read models. Stream projected rows to retain totals without retaining all records."""

from collections import Counter, defaultdict

from .domain import number
from .store import now

PAGE_SIZE = 10
BOOKING_FIELDS = (
    "id",
    "status",
    "start",
    "updated",
    "event",
    "customer",
    "photographer",
    "location",
    "price",
)


def window(args, name):
    page = number(args.get(name, 1), 1000000, 1)
    start = (page - 1) * PAGE_SIZE
    return range(start, start + PAGE_SIZE)


def bookings(db, user, args):
    admin = user["kind"] == "ADMIN"
    key = "client" if user["kind"] == "CLIENT" else "artist"
    source = ("BOOKING", "kind") if admin else (user["id"], key)
    q = args.get("q", "").casefold().strip()
    status = args.get("status")
    span = window(args, "page")
    stats = Counter()
    events = defaultdict(Counter)
    recent = []
    upcoming = []
    rows = []
    count = 0
    timestamp = now()
    for b in db.iter_rows(*source, fields=BOOKING_FIELDS):
        state = b["status"]
        stats["total"] += 1
        stats[state] += 1
        if admin:
            group = events[b["event"]]
            group["total"] += 1
            group[state] += 1
            if state == "COMPLETED":
                group["value"] += b["price"]
                stats["value"] += b["price"]
        else:
            recent = sorted([*recent, b], key=lambda x: x["updated"], reverse=True)[:3]
            if state == "CONFIRMED" and b["start"] > timestamp:
                upcoming.append(b)
        if status and status != state:
            continue
        if (
            q
            and q
            not in " ".join(
                b[k] for k in ("id", "customer", "photographer", "location", "event")
            ).casefold()
        ):
            continue
        if count in span:
            rows.append(b)
        count += 1
    return {
        "stats": stats,
        "events": events,
        "rows": rows,
        "recent": recent,
        "upcoming": sorted(upcoming, key=lambda b: b["start"]),
        "total": count,
    }


def accounts(db, args):
    span = window(args, "accounts")
    q = args.get("user", "").strip().casefold()
    totals = Counter()
    count = 0
    users = []
    for role in ("CLIENT", "PHOTOGRAPHER"):
        for row in db.iter_rows(
            role, fields=("id", "name", "email", "active", "suspended", "kind")
        ):
            totals[role] += 1
            if q not in (row["name"] + " " + row["email"]).casefold():
                continue
            if count in span:
                users.append(row)
            count += 1
    return {"accounts": users, "account_count": count, "totals": totals}
