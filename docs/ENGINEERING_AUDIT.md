# CaptureMoments engineering audit

## Scope and evidence

The starting branch was work at 3efa288 with the Milestone 1 application in the working tree. The audit covered the factory, Blueprint, domain, DynamoDB repository, adapters, CLI, template and asset paths, tests, Compose, policy, settings example and project guides. The original 21 tests passed on the restored environment. The final suite passed 35 cases. A separate CSRF-enabled Chromium journey and a local read workload passed. The Milestone 2 audit preceded the GitHub release. No AWS resources were deployed.

## Findings and remediation

| Area | Observed issue | Change and verification |
|---|---|---|
| Reservation identity | A valid quote could be replayed after cancellation | Signed random booking ID per review. Replays return the same record. A new review can reserve a released slot. Tested both paths. |
| Concurrent writes | Original whole-studio version checks prevented same-slot races but had limited rollback coverage. The repository advanced in-memory revisions before a transaction succeeded. | Kept atomic revision checks and applied metadata after success. Tested stale overlapping schedules, separate studios, two contenders, rejected writes and outbox collision rollback. Discard stale domain objects and reload before retrying. |
| Stale holds | Unanswered past bookings held slots indefinitely | expire-requests rejects elapsed pending requests with matching holds. Mismatches log an error and require investigation. Confirmed bookings remain until completion or administrative action. |
| Delivery | A post-commit publish failure was logged and dropped. Reminders could be marked sent before the attempt. | Atomic outbox, worker leases, bounded exponential retry, terminal failure history and obsolete reminder suppression. Tested competing workers, stale leases, adapter failure and CLI processing. |
| Authorization | Default cookie lifetime was long. Logout cleared one browser but left copied cookies usable. | Eight-hour signed session lifetime, logout token rotation across sessions and minimum AWS-mode secret length. Tested replay, expiry, roles, CSRF, account suspension, owner isolation and ignored redirect targets. |
| Data access | Full account rows, including hashes, were loaded for dashboards. Account filtering only worked in the browser. Histories rendered all matches. | Projected Query reads, streamed totals, independent numbered pages, server-side filters and a bounded audit query. Tested page separation, counts and filtering. Full matching partitions are still read for global counts. |
| Logs and errors | No duration field. Raw development access logs exposed search strings. A database outage could re-enter user loading while rendering an error. | Safe structured status, timing and correlation fields, suppressed development access logs, a standalone 503 response and redaction tests. |
| Interface | Keyboard focus was hard to follow. Small headers wrapped and a template lookup collided with Counter.total during the dashboard change. | Added skip navigation, Escape handling, focus rings, status text, responsive spacing, explicit counter keys, labels and rendered-value assertions. Reviewed mobile and desktop screenshots. |
| Tooling | The initial report had no native Windows or live AWS evidence | Reviewed the PowerShell path, added Compose validation and operational commands, separated local evidence from future checks. |
| Repository hygiene | Prior uncommitted work included local runtime state outside Git | Checked ignored paths and candidate files for common AWS access-key and private-key signatures. No matching key material found. Keep local state excluded and scan again before publication. |

## Traceability to the six project objectives

The repository requirements group the six objectives as follows. The final row includes the deployment readiness work associated with operational analysis.

| Objective | Functionality and source | Evidence | Remaining scope |
|---|---|---|---|
| Flask marketplace | app/__init__.py, app/web.py, app/domain.py, templates and static assets implement the three roles, discovery, calendars, booking and reviews | test_booking_lifecycle, test_roles, test_completion_review_and_reminder and tests/browser_journey.py passed locally | Windows, screen readers and other browser engines |
| DynamoDB persistence | app/store.py, app/lists.py and app/domain.py implement consistent point reads, index projections, transactions and booking holds | test_concurrent_reservations, test_parallel_overlap_and_rollback, test_transaction_failure_outbox_collision, test_dashboard_pages and tests/load_market.py passed on DynamoDB Local | Real capacity, propagation, throttling and large partitions |
| SNS | app/events.py and app/outbox.py implement publish, retries, leases and terminal history | test_notifications uses a mocked SDK. test_worker_retries_and_claims and test_sns_deferred_failure use local storage and controlled adapters | Real subscription receipt, worker scheduling, duplicate-tolerant consumers and failed-event recovery |
| IAM | infra/iam-policy.example.json and docs/AWS_INTEGRATION.md restrict data, publish and stream access to listed resources | JSON parsed and actions reviewed against repository calls. No live IAM test | Access Analyzer, policy simulation, approved instance profile and deny tests |
| CloudWatch | app/events.py and app/__init__.py emit JSON and optionally configure Watchtower | test_cloudwatch_configuration mocked the handler. test_log_redaction_session_and_redirect and test_database_outage_is_safe exercised logging and errors locally | Live streams, retention and alarm delivery |
| Booking analysis and deployment readiness | app/lists.py and dashboard.html provide totals, specialty breakdown, cancellations and completed value. run.py, Compose and AWS guide describe startup and future EC2 operation | Dashboard pages, local health, browser roles and repeatable load test passed | Actual payment collection, production sizing and rollout rehearsal |

## Release assessment

Suitable for local demonstration and further engineering. No managed resources were provisioned. Real infrastructure, worker scheduling, native Windows and formal accessibility verification remain separate release gates. See [security](SECURITY.md), [database performance](DATABASE_PERFORMANCE.md), [testing](TESTING.md) and [worker operations](AWS_INTEGRATION.md).
