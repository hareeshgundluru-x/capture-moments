from datetime import datetime, timedelta

from .domain import CATEGORIES, email_key, password, register, schedule, uid


def seed(db, raw, zone, reset=False):
    for i, (name, city, style) in enumerate(
        [
            (
                "Mira Kapoor",
                "Jaipur",
                "Quiet glances and joyful wedding rituals in the soft light of Rajasthan.",
            ),
            (
                "Arjun Rao",
                "Mumbai",
                "Relaxed editorial portraits, from a sunlit studio to the streets of Bandra.",
            ),
            (
                "Tara Sen",
                "Manali",
                "Mountain elopements and adventurous stories in the Himalayas.",
            ),
            (
                "Dev Mehta",
                "Delhi",
                "Bold silhouettes and colour for independent designers.",
            ),
            (
                "Kabir Shah",
                "Pune",
                "Live music, gatherings and candid moments after dark.",
            ),
            (
                "Leela Roy",
                "Bengaluru",
                "Clean still life and tactile details for thoughtful brands.",
            ),
            (
                "Nina Das",
                "Kolkata",
                "Playful celebrations and candid family portraits.",
            ),
            (
                "Rohan Nair",
                "Kochi",
                "Spaces and people behind modern Indian businesses.",
            ),
            (
                "Sara Ali",
                "Goa",
                "Barefoot family adventures and golden afternoons by the sea.",
            ),
        ]
    ):
        email = f"studio{i + 1}@example.com"
        existing = db.get(email_key(email))
        if existing:
            if reset:
                u = db.get(existing["user"])
                if u.get("demo"):
                    u.update(hash=password(raw), session=uid())
                    db.save(u)
            continue
        u = register(db, name, email, raw, "PHOTOGRAPHER", demo=True)
        u.update(
            active=True,
            avatar=f"/static/{[11, 10, 13, 12, 14, 15, 17, 18, 16][i]}.jpg",
            photos=[f"/static/{n + 1}.jpg" for n in (i, (i + 2) % 9, (i + 4) % 9)],
            categories=[CATEGORIES[i % 8], CATEGORIES[(i + 2) % 8]],
            experience=i + 4,
            price=5000 + 500 * i,
            location=city,
            bio=style,
            rating=5,
            reviews=["Demo review · A calm presence and stunning photographs."],
            packages={
                "1": {"name": "Essentials · 20 edits", "price": 5000 + 500 * i},
                "2": {"name": "Signature · 50 edits", "price": 9500 + 500 * i},
            },
        )
        for n in (1, 3, 5):
            schedule(
                u,
                {
                    "day": (datetime.now(zone).date() + timedelta(days=n)).isoformat(),
                    "start": "16:00",
                    "end": "18:00",
                    "weeks": "8",
                },
                zone.key,
            )
        db.save(u)


def seed_history(db, raw):
    """Local-only historical fixtures. Never modify a non-demo account."""
    from datetime import UTC

    studio = db.get(db.get(email_key("studio1@example.com"))["user"])
    if not studio.get("demo"):
        return
    for index in range(12):
        email = f"guest{index + 1}@example.com"
        pointer = db.get(email_key(email))
        guest = (
            db.get(pointer["user"])
            if pointer
            else register(db, f"Guest {index + 1}", email, raw, "CLIENT", demo=True)
        )
        if index or not guest.get("demo"):
            continue
        for day in range(1, 25):
            key = f"sample-{day}"
            if db.get(key):
                continue
            start = datetime.now(UTC) - timedelta(days=day)
            created = (start - timedelta(days=3)).isoformat()
            status = ("CANCELLED", "REJECTED", "COMPLETED")[day % 3]
            history = [["PENDING", created]]
            if status == "COMPLETED":
                history.append(["CONFIRMED", (start - timedelta(days=2)).isoformat()])
            history.append(
                [
                    status,
                    (start + timedelta(hours=2)).isoformat()
                    if status == "COMPLETED"
                    else (start - timedelta(days=1)).isoformat(),
                ]
            )
            db.save(
                {
                    "id": key,
                    "kind": "BOOKING",
                    "demo": True,
                    "created": created,
                    "client": guest["id"],
                    "artist": studio["id"],
                    "customer": guest["name"],
                    "photographer": studio["name"],
                    "event": "Wedding",
                    "location": "Jaipur",
                    "notes": "Demonstration history",
                    "start": start.isoformat(),
                    "end": (start + timedelta(hours=2)).isoformat(),
                    "day": start.date().isoformat(),
                    "name": "Essentials",
                    "package": "1",
                    "price": 5000,
                    "payment": "UNPAID",
                    "status": status,
                    "history": history,
                }
            )
