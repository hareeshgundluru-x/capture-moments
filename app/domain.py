import re
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from email_validator import EmailNotValidError, validate_email
from werkzeug.security import generate_password_hash

from .outbox import commit
from .store import now, uid

CATEGORIES = [
    "Wedding",
    "Portrait",
    "Travel",
    "Fashion",
    "Events",
    "Product",
    "Birthday",
    "Commercial",
]
ROLES = ["CLIENT", "PHOTOGRAPHER", "ADMIN"]


class ValidationError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise ValidationError(message)


def field(form, k, limit=100, optional=False):
    value = form.get(k, "").strip()
    require(
        (value or optional) and len(value) <= limit,
        f"Check {k.replace('_', ' ')} (maximum {limit} characters).",
    )
    return value


def number(value, maximum=10000000, minimum=0):
    require(
        str(value).isascii()
        and str(value).isdigit()
        and len(str(value)) <= 9
        and minimum <= int(value) <= maximum,
        f"Enter a number between {minimum} and {maximum}.",
    )
    return int(value)


def email_key(email):
    try:
        return (
            "email:"
            + validate_email(
                email.strip(), check_deliverability=False
            ).normalized.casefold()
        )
    except EmailNotValidError:
        raise ValidationError("Enter a valid email address.") from None


def password(raw):
    require(10 <= len(raw) <= 128, "Use a password with 10–128 characters.")
    return generate_password_hash(raw)


def register(db, name, email, raw, role, **extra):
    key = email_key(email)
    require(
        role in ROLES and 1 < len(name.strip()) <= 70,
        "Check your name and account type.",
    )
    u = dict(
        id=uid(),
        kind=role,
        name=name.strip(),
        email=key[6:],
        hash=password(raw),
        active=role != "PHOTOGRAPHER",
        session=uid(),
        slots={},
        blocked=[],
        packages={},
        photos=[],
        categories=[],
        reviews=[],
        **extra,
    )
    db.save(u, {"id": key, "user": u["id"]})
    return u


def image_url(url):
    url = url.strip()
    try:
        host = urlsplit(url).hostname
    except ValueError:
        host = None
    require(
        len(url) <= 500
        and (
            re.fullmatch(r"/static/(?:[1-9]|1[0-8])\.jpg", url)
            or (url.startswith("https://") and host)
        ),
        "Use HTTPS image links, one per line.",
    )
    return url


def profile(u, f):
    categories = f.getlist("categories")
    require(
        0 < len(categories) <= 8 and set(categories) <= set(CATEGORIES),
        "Select your specialties.",
    )
    photos = field(f, "portfolio", 6000).splitlines()
    require(len(photos) <= 12, "Choose up to 12 images.")
    packages = {}
    for i in ("1", "2", "3"):
        if i == "1" or f.get("package" + i):
            packages[i] = {
                "name": field(f, "package" + i, 50),
                "price": number(f.get("price" + i), minimum=1),
            }
    u.update(
        bio=field(f, "bio", 1200),
        location=field(f, "location"),
        experience=number(f.get("experience"), 80),
        avatar=image_url(field(f, "avatar", 500)),
        photos=list(map(image_url, photos)),
        categories=categories,
        packages=packages,
        price=min(x["price"] for x in packages.values()),
        public_email=bool(f.get("public_email")),
        hidden=bool(f.get("hidden")),
    )


def visible(u):
    return (
        u.get("kind") == "PHOTOGRAPHER"
        and u["active"]
        and not u.get("hidden")
        and bool(u["packages"])
    )


def available(u):
    t = now()
    return {
        k: s
        for k, s in sorted(u["slots"].items())
        if k > t and not s.get("held") and s["day"] not in u["blocked"]
    }


def discover(db, f):
    rows = []
    q = f.get("q", "").strip().casefold()
    low = number(f.get("min") or 0)
    high = number(f.get("max") or 10000000)
    require(low <= high, "Check the price range.")
    for u in db.iter_rows(
        "PHOTOGRAPHER",
        fields=(
            "id",
            "kind",
            "name",
            "active",
            "hidden",
            "price",
            "packages",
            "photos",
            "avatar",
            "categories",
            "location",
            "slots",
            "blocked",
            "rating",
        ),
    ):
        if not visible(u) or not low <= u["price"] <= high:
            continue
        if q not in (u["name"] + " " + u["location"]).casefold():
            continue
        if f.get("category") and f["category"] not in u["categories"]:
            continue
        u["open"] = bool(available(u))
        del u["slots"], u["blocked"]
        if not f.get("available") or u["open"]:
            rows.append(u)
    return sorted(
        rows,
        key={
            "price": lambda u: u["price"],
            "name": lambda u: u["name"],
            "rating": lambda u: -u.get("rating", 0),
        }.get(f.get("sort"), lambda u: not u["open"]),
    )


def local_time(day, value, zone):
    try:
        dt = datetime.strptime(day + " " + value, "%Y-%m-%d %H:%M").replace(
            tzinfo=ZoneInfo(zone)
        )
        utc = dt.astimezone(UTC)
        require(
            dt.utcoffset() == dt.replace(fold=1).utcoffset()
            and utc.astimezone(dt.tzinfo) == dt,
            "Invalid local time",
        )
        return utc.isoformat()
    except (ValueError, OverflowError):
        raise ValidationError("Choose a valid, unambiguous date and time.") from None


def schedule(u, f, zone):
    slots = u["slots"]
    action = f.get("action")
    if action == "remove":
        key = field(f, "start")
        require(
            key in slots and not slots[key].get("held"), "Reserved or missing slot."
        )
        del slots[key]
        return
    try:
        day = date.fromisoformat(field(f, "day"))
    except ValueError:
        raise ValidationError("Enter a valid date.") from None
    today = datetime.now(ZoneInfo(zone)).date()
    require(
        today <= day <= today + timedelta(days=730),
        "Choose a date within the next two years.",
    )
    if action == "block":
        key = day.isoformat()
        if key in u["blocked"]:
            u["blocked"].remove(key)
        else:
            require(
                not any(s["day"] == key and s.get("held") for s in slots.values()),
                "Resolve reservations first.",
            )
            u["blocked"].append(key)
        return
    for week in range(number(f.get("weeks", "1"), 12, 1)):
        require(
            day + timedelta(weeks=week) <= today + timedelta(days=730),
            "All dates must be within two years.",
        )
        d = (day + timedelta(weeks=week)).isoformat()
        a, b = [local_time(d, field(f, k), zone) for k in ("start", "end")]
        require(
            now() < a < b and d not in u["blocked"],
            "Choose future hours in order on an unblocked day.",
        )
        require(
            all(b <= start or a >= s["end"] for start, s in slots.items()),
            "Sessions cannot overlap.",
        )
        require(len(slots) < 500, "Remove old slots first (500 maximum).")
        slots[a] = {"end": b, "day": d}


def quote(u, client, f):
    start = field(f, "start")
    key = field(f, "package")
    require(
        visible(u) and start in available(u) and key in u["packages"],
        "Session unavailable. Choose another time.",
    )
    s = u["slots"][start]
    event = field(f, "event")
    require(event in u["categories"], "Choose a listed specialty.")
    return dict(
        kind="BOOKING",
        client=client["id"],
        artist=u["id"],
        customer=client["name"],
        photographer=u["name"],
        package=key,
        **u["packages"][key],
        event=event,
        day=s["day"],
        start=start,
        end=s["end"],
        location=field(f, "location", 200),
        notes=field(f, "notes", 1000, True),
        status="PENDING",
        payment="UNPAID",
    )


def reserve(db, notify, u, client, b, booking_id=None):
    require(
        visible(u)
        and client["kind"] == "CLIENT"
        and client["active"]
        and b["client"] == client["id"]
        and b["artist"] == u["id"]
        and b["start"] in available(u),
        "Session unavailable.",
    )
    b.update(id=booking_id or uid(), history=[["PENDING", now()]])
    u["slots"][b["start"]]["held"] = b["id"]
    commit(db, notify, b, "requested", u, guards=[client])
    return b


def actions(b, user):
    role = user["kind"]
    admin = role == "ADMIN"
    upcoming = b["start"] > now()
    result = []
    if b["status"] == "PENDING" and (admin or role == "PHOTOGRAPHER"):
        if upcoming:
            result.append("CONFIRMED")
        result.append("REJECTED")
    if b["status"] in ("PENDING", "CONFIRMED") and (
        admin or role == "CLIENT" and upcoming
    ):
        result.append("CANCELLED")
    if (
        b["status"] == "CONFIRMED"
        and b["end"] <= now()
        and (admin or role == "PHOTOGRAPHER")
    ):
        result.append("COMPLETED")
    return result


def audit(user, target, action):
    return {
        "id": uid(),
        "kind": "AUDIT",
        "actor": user["id"],
        "target": target,
        "action": action,
    }


def transition(db, notify, b, user, status):
    require(
        user["active"]
        and (user["kind"] == "ADMIN" or user["id"] in (b["artist"], b["client"]))
        and status in actions(b, user),
        "Invalid booking action.",
    )
    u = db.get(b["artist"])
    slot = u["slots"].get(b["start"], {})
    require(slot.get("held") == b["id"], "Reservation changed.")
    guards = [] if user["id"] == u["id"] else [user]
    if user["id"] == u["id"]:
        require(user["session"] == u["session"] and u["active"], "Sign in again.")
    if status == "CONFIRMED":
        client = db.get(b["client"])
        require(u["active"] and client["active"], "Account suspended.")
        guards.append(client)
    if status != "CONFIRMED":
        del slot["held"]
    b["status"] = status
    b["history"].append([status, now()])
    extra = [audit(user, b["id"], status)] if user["kind"] == "ADMIN" else []
    commit(db, notify, b, status.lower(), u, *extra, guards=guards)


def review(db, b, user, form):
    from decimal import Decimal

    require(
        user["kind"] == "CLIENT"
        and b["client"] == user["id"]
        and b["status"] == "COMPLETED"
        and "review" not in b,
        "Only completed sessions can be reviewed once.",
    )
    stars = number(form.get("stars"), 5, 1)
    text = field(form, "review", 500)
    p = db.get(b["artist"])
    b["review"] = {"stars": stars, "text": text}
    count = p.get("review_count", len(p["reviews"]))
    total = p.get("rating_total", p.get("rating", 0) * count) + stars
    p.update(
        rating_total=total,
        review_count=count + 1,
        rating=round(Decimal(total) / (count + 1), 1),
        reviews=([f"{stars} ★ · {text}"] + p["reviews"])[:20],
    )
    db.save(p, b, guards=[user])


def expire_requests(db, notify):
    """Reject unanswered requests at start time, preserving confirmed bookings."""
    from .store import Conflict

    count = 0
    for b in db.iter_rows("BOOKING"):
        if b["status"] != "PENDING" or b["start"] > now():
            continue
        u = db.get(b["artist"])
        slot = u["slots"].get(b["start"], {})
        if slot.get("held") != b["id"]:
            from .events import log

            log.error("booking.inconsistent %s", b["id"])
            continue
        del slot["held"]
        b["status"] = "REJECTED"
        b["history"].append(["REJECTED", now()])
        b["reason"] = "Request expired at session start"
        try:
            commit(db, notify, b, "rejected", u)
        except Conflict:
            continue
        count += 1
    return count
