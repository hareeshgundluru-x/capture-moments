# Verification

Start DynamoDB Local on loopback port 8000 and activate the Python environment. Tests create randomly named test tables and delete those tables afterward. The application database is separate. Never expose the local emulator to the internet.

```sh
python -m pytest -q
python -m compileall -q app tests run.py
python -m pip check
python -m pip install "ruff>=0.12,<1"
ruff check app tests run.py
ruff format --check app tests run.py
```

The suite uses Flask clients and real boto3 calls against DynamoDB Local. It tests duplicate email transactions, password hashing and session invalidation, rate limits, roles, suspended accounts, search, profile ownership, hours, DST, blocking, stale quotes, booking transitions, reviews, reminders, CLI setup, logging and notification selection. Two worker threads read the same available revision before a barrier releases both transactions. Only one reservation, booking and notification may remain. Most route tests turn CSRF off for fixture convenience. A focused test exercises CSRF and the browser journey leaves it enabled. SNS and Watchtower calls use mocks.

## Optional Chromium journey

From the root, with port 5055 free, install Playwright and a local browser. To reuse an installed Chromium set CHROMIUM_PATH to its executable and omit the browser download.

```sh
python -m pip install "playwright>=1.50,<2"
python -m playwright install chromium
python -m tests.browser_journey
```

The journey runs its own server and table, registers a client, requests and confirms a session, exercises admin suspension, adds a calendar session, checks the three dashboards at 320, 390, 768 and 1440 pixels and cancels the booking. It also checks reactivation, profile editing, rejection, completion and review posting. Completion advances the domain clock only in the disposable test process. Browser errors and failed HTTP responses fail the run. Console notifications contain event IDs only.

## Manual acceptance

1. Seed the local studios and create an administrator. Register a client. Check the homepage, mobile menu, empty searches, price and category filters, second page and profile gallery.
2. Apply as a new photographer in a separate browser. Verify login is denied until the admin approves the account. Publish a portfolio, two packages and repeated weekly sessions. Block and unblock an open day.
3. Request a future session as the client. Check the price, time zone, booking ID and pending timeline. A second client should no longer see the slot. Verify rejection restores availability.
4. Request again, accept as the studio, verify contact visibility, then cancel as the client. Compare both histories and console events. For a short elapsed confirmed session, mark complete and submit a review.
5. Filter bookings as admin. Verify completed value and audit history. Suspend an account and verify the old session loses access. Re-enable and sign in again.
6. Check direct cross-role URLs, invalid input and stale form submissions. Verify /health and repeat after restarting Flask and Compose.

No Windows host or live AWS account was used in cloud verification. Run the PowerShell quick start on Windows before release.

## Milestone 2 verification record

Linux x86-64, Python 3.12.14, Chromium 156, Docker Compose 2.40.3 and DynamoDB Local 3.3.2. The baseline passed 21 cases. The full suite passed 35 cases with zero failures or skips. The browser script passed separately with CSRF, form-label checks, overflow checks, a heading check and console monitoring. Set CAPTURE_SCREENS to an existing private directory for optional screenshots of the test fixtures. The command `python -m tests.load_market` runs the [local workload](DATABASE_PERFORMANCE.md).

Python compilation, pip check, Ruff, Compose configuration, policy JSON parsing and /health passed. The expanded tests use isolated emulator tables and mock AWS calls. The PowerShell quick start was reviewed only. No AWS operations or real emails were used. For a Windows acceptance run follow README.md from a fresh checkout, use the virtual environment Python for pytest and Playwright, and repeat the manual steps above.
