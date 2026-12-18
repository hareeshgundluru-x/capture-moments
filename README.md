# CaptureMoments

**Find a photographer, reserve a time and track the session from request to review.** CaptureMoments brings portfolios, availability and bookings into one Flask application. It runs locally with DynamoDB Local and requires no AWS account.

[Windows setup](#windows-quick-start) · [Linux and macOS](#linux-and-macos) · [Testing](docs/TESTING.md) · [AWS guide](docs/AWS_INTEGRATION.md)

## Why CaptureMoments?

Booking by direct message leaves clients guessing about availability and photographers reconciling competing requests. CaptureMoments shows open sessions and reserves a time as soon as a client submits a request. The photographer can accept or decline it, and both parties see the same status history.

| Role | Features |
|---|---|
| Client | Search by name, city, category, price and availability. Compare galleries, review a quote, request or cancel a session and rate completed work. |
| Photographer | Publish a portfolio and packages, set weekly hours, block dates, accept or reject requests and mark sessions complete. |
| Administrator | Approve studios, manage accounts and bookings, inspect notification attempts and audit records, and compare completed booking value by specialty. |

## Screenshots

[Desktop homepage](docs/home-1440.jpg) · [Mobile homepage](docs/home-390.jpg) · [Image provenance](docs/photos.txt)

![CaptureMoments homepage](docs/home-1440.jpg)

## Architecture

![Browser, Flask services, DynamoDB transactions, notification worker and logging](docs/architecture.svg)

Python 3.12, Flask, Jinja, vanilla JavaScript and CSS power the application. Flask-Login manages sessions, Flask-WTF protects forms and Flask-Limiter limits authentication requests. The persistence layer uses boto3.

A single DynamoDB table stores accounts, normalized email pointers, studio calendars, bookings, audit records and notification events. Three secondary indexes support queries by record type, client and photographer. A transaction checks the calendar revision and writes the reservation, booking and notification event together. Replaying a signed submission returns its original booking. See the [schema and invariants](docs/DATABASE_DESIGN.md).

## Six project objectives

| Objective | Implementation and verification |
|---|---|
| Flask marketplace | Three role-specific workflows verified in Chromium on Linux |
| DynamoDB persistence | Local boto3 transactions verified with simultaneous requests and rollback tests |
| SNS notifications | Persistent worker with retries. Console delivery tested locally and SNS publishing mocked |
| IAM security | [Scoped runtime policy](infra/iam-policy.example.json) reviewed against SDK operations. Live permissions unverified |
| CloudWatch monitoring | Structured request and lifecycle logs verified locally. Watchtower configuration mock-tested |
| Booking analysis and deployment readiness | Dashboard summaries verified locally. [Future EC2 rollout](docs/AWS_INTEGRATION.md#future-ec2-rollout) documented |

## Get the code

```sh
git clone --branch main https://github.com/PalonexSolutions/capture-moments.git
cd capture-moments
```

For an existing clean checkout, run `git switch main` and `git pull --ff-only origin main` from the repository root.

## Windows quick start

These steps were reviewed for Windows 10/11 PowerShell. Runtime verification was on Linux only. Install Python 3.12 with the Windows launcher and Docker Desktop with Linux containers and Compose v2. Run PowerShell in the repository root. The commands use the virtual environment directly to avoid script execution policy changes.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
docker compose up -d --wait dynamodb-local
.\.venv\Scripts\python.exe -m flask --app run init-db
.\.venv\Scripts\python.exe -m flask --app run seed-demo
.\.venv\Scripts\python.exe -m flask --app run create-admin owner@example.com
.\.venv\Scripts\python.exe -m flask --app run run
```

Open http://127.0.0.1:5000 and check /health for database connectivity. Stop Flask with Ctrl+C. Run `docker compose stop` to retain the database. Restart Compose and Flask on subsequent visits. Run tests with `.\.venv\Scripts\python.exe -m pytest -q` while the database is up.

## Linux and macOS

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
docker compose up -d --wait dynamodb-local
flask --app run init-db
flask --app run seed-demo
flask --app run create-admin owner@example.com
flask --app run run
```

## Accounts and settings

Both account commands prompt for a password twice. Choose separate passwords of 10–128 characters. The demo password opens studio1@example.com through studio9@example.com. Seeding adds missing studios with eight weeks of sessions and preserves existing accounts. In a pre-seeded local workspace use `flask --app run seed-demo --reset-passwords` to choose your own demo password. Existing demo sessions are invalidated. Create the admin only once. Register a client on the site. New photographers need admin approval and a completed studio profile to appear in search. For local images, try /static/11.jpg for a portrait and /static/1.jpg for a portfolio.

Keep .env private. For a stable local SECRET_KEY generate a value with `python -c "import secrets; print(secrets.token_hex(32))"` and replace the sample locally. Otherwise a temporary key signs sessions until the process restarts. Local defaults use Asia/Kolkata, INR, console notifications and loopback DynamoDB. Set APP_TIMEZONE before creating schedules and keep it fixed. DYNAMODB_TABLE_PREFIX isolates datasets. AWS_DEFAULT_REGION selects the SDK region. SESSION_COOKIE_SECURE is false for local HTTP. LOG_LEVEL defaults to INFO. RATELIMIT_STORAGE_URI defaults to process memory. See [.env.example](.env.example) and [AWS integration](docs/AWS_INTEGRATION.md) for production settings.

## Without Docker

Download the [DynamoDB Local distribution](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBLocal.DownloadingAndRunning.html) from AWS and verify its published checksum. With Java 17+ and the extracted distribution in a separate writable directory, run the following there in another terminal, replacing only the Compose step. Use development data only and keep port 8000 private.

```sh
java "-Djava.library.path=./DynamoDBLocal_lib" -jar DynamoDBLocal.jar -sharedDb -port 8000
```

## Verification and integration guides

**35 pytest cases passed** on Linux with Python 3.12 and DynamoDB Local 3.3.2. Run `python -m pytest -q` with the virtual environment active and port 8000 serving DynamoDB Local. The separate Chromium workflow previously passed at 320, 390, 768 and 1440 pixels. The CLI command `flask --app run reminders` checks confirmed sessions in the next 24 hours. Schedule it hourly if reminders are needed. The default console adapter never sends email.

- [Architecture](docs/ARCHITECTURE.md) and [database design](docs/DATABASE_DESIGN.md)
- [Requirements](docs/PRODUCT_REQUIREMENTS.md) and [tracker](docs/IMPLEMENTATION_PLAN.md)
- [Tests and walkthrough](docs/TESTING.md)
- [Future EC2, SNS, IAM and CloudWatch steps](docs/AWS_INTEGRATION.md) and [runtime policy](infra/iam-policy.example.json)

No AWS resources are needed for development. Payments are recorded as unpaid. No payment processing or live AWS delivery is included.

## Local operations

For optional local pagination fixtures run `flask --app run seed-demo --sample-bookings` on a fresh demo table. This creates 12 fictional clients and 24 historical bookings for guest1@example.com and studio1@example.com using the prompted password for newly created accounts. Existing passwords stay unchanged. The synthetic history does not emit notifications.

From a second PowerShell window in the repository root, run the maintenance jobs as needed.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m flask --app run expire-requests
& $python -m flask --app run reminders
& $python -m flask --app run process-notifications --limit 100
& $python -m pytest -q
& $python -m tests.load_market
```

The web server does not run a background scheduler. The console adapter tries local events immediately. Production SNS requires a scheduled worker. See [worker settings](docs/AWS_INTEGRATION.md), [audit and objectives](docs/ENGINEERING_AUDIT.md), [security](docs/SECURITY.md) and [local load results](docs/DATABASE_PERFORMANCE.md). Native Windows and live AWS services remain unverified.


### Inspect delivery and plan a future deployment

Open a booking as an administrator to see notification history, or run `flask --app run notification-history BOOKING_ID`. Each event records attempts and outcomes. An SNS acceptance confirms publication only. A worker crash can cause duplicate delivery.

For a future EC2 environment, use an instance role with the supplied policy, a private production table, an empty `DYNAMODB_ENDPOINT_URL`, a strong `SECRET_KEY` and a dedicated table prefix. Configure `AWS_DEFAULT_REGION`, `NOTIFICATION_BACKEND=sns`, `SNS_TOPIC_ARN` and optionally `CLOUDWATCH_GROUP`. Serve Gunicorn behind HTTPS and schedule the CLI jobs. Follow the [deployment guide](docs/AWS_INTEGRATION.md) before enabling live services. No EC2, IAM, managed DynamoDB, SNS or CloudWatch resources were provisioned or live-tested.

Numbered lists still read matching index partitions for totals. Benchmark larger datasets and configure shared rate limiting before public deployment.
