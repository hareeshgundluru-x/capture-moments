"""Small repeatable HTTP read workload using isolated loopback DynamoDB data."""

from concurrent.futures import ThreadPoolExecutor
from statistics import median
from time import perf_counter
from zoneinfo import ZoneInfo

from app import create_app
from app.seed import seed, seed_history
from app.store import uid


def run():
    app = create_app(
        {
            "DYNAMODB_ENDPOINT_URL": "http://127.0.0.1:8000",
            "DYNAMODB_TABLE_PREFIX": "load_" + uid(),
            "NOTIFICATION_BACKEND": "test",
            "CLOUDWATCH_GROUP": "",
            "LOG_LEVEL": "ERROR",
        }
    )
    db = app.db
    db.init()
    try:
        secret = uid()
        seed(db, secret, ZoneInfo("Asia/Kolkata"))
        seed_history(db, secret)
        studio = db.query("PHOTOGRAPHER", limit=1)[0]["id"]

        def read(i):
            path, marker = [
                ("/photographers?page=2", "Page 2"),
                ("/photographers?q=Jaipur", "Mira Kapoor"),
                ("/photographers/" + studio, "Book a session"),
                ("/", "Featured photographers"),
            ][i % 4]
            with app.test_client() as c:
                start = perf_counter()
                r = c.get(path)
                assert r.status_code == 200 and marker in r.text
                return (perf_counter() - start) * 1000

        for i in range(4):
            read(i)
        start = perf_counter()
        with ThreadPoolExecutor(4) as pool:
            times = sorted(pool.map(read, range(100)))
        elapsed = perf_counter() - start
        print(
            f"100 requests in {elapsed:.2f}s, {100 / elapsed:.1f} req/s, median {median(times):.1f}ms, p95 {times[94]:.1f}ms"
        )
    finally:
        db.db.delete_table(TableName=db.table)


if __name__ == "__main__":
    run()
