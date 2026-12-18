# AWS integration and future operations

Local development uses DynamoDB Local with dummy SDK signing values, console events and JSON stderr logs. A nonempty endpoint prevents enabling SNS or Watchtower. No infrastructure is created by starting Flask. The following steps are for a future approved deployment only.

## Identity and storage

1. Choose a region. Substitute REGION and ACCOUNT_ID in [the policy](../infra/iam-policy.example.json) and verify resource names. Provision the table and three indexes described in [database design](DATABASE_DESIGN.md) with a separate provisioning identity. The init-db command needs CreateTable and DescribeTable. The runtime role deliberately lacks them. Enable point-in-time recovery and encryption.
2. Create a role trusted by the EC2 service principal ec2.amazonaws.com for sts:AssumeRole. Attach only the runtime policy. Transaction operations are authorized by PutItem and ConditionCheckItem. Use a permissions boundary to cap the role to these resources and operations. A boundary grants no access by itself. Restrict iam:PassRole to the deployment identity. Validate with IAM Access Analyzer and simulate both allowed and denied requests before use.
3. Place the role in an EC2 instance profile. Require IMDSv2. Leave AWS key variables and credential files absent so the SDK credential chain uses rotating instance credentials. Supply SECRET_KEY through a secure deployment mechanism. Avoid putting secrets into user data or logs.
4. Set DYNAMODB_ENDPOINT_URL to the empty string, DYNAMODB_TABLE_PREFIX to capture_moments_prod and AWS_DEFAULT_REGION to the chosen region. AWS mode forces secure cookies. Use a strong stable SECRET_KEY. Never seed production.

## Notifications

Create a standard SNS topic named capture-moments-booking-notifications in the same region. Allow publishing only by the runtime role. Subscribe authorized operators with the email protocol. Each recipient must follow the confirmation link and verify the subscription leaves PendingConfirmation. Set NOTIFICATION_BACKEND=sns and SNS_TOPIC_ARN to the exact ARN. Remove unused permissions when adapters are disabled.

Messages contain the event name and booking ID only. This is a shared operational topic. Never subscribe clients to a shared feed. Clients see their updates in the authenticated dashboard. A publish response confirms SNS accepted the event. Confirm downstream delivery separately through a controlled subscription and failure metrics. Console events make no network calls.

### Worker operations

Each reservation, state transition or reminder transaction creates a unique event row. Console and test adapters also try immediate local processing. SNS always waits for a worker. With the same table, region and backend as the web process, schedule the following finite CLI jobs with a task scheduler or timer.

| Command | Suggested frequency | Purpose |
|---|---|---|
| `flask --app run expire-requests` | Every minute | Reject overdue pending bookings and release matching holds |
| `flask --app run reminders` | Hourly | Enqueue confirmed sessions starting in the next 24 hours once |
| `flask --app run process-notifications --limit 100` | Every minute | Claim and attempt up to 100 due events |
| `flask --app run notification-history BOOKING_ID` | On demand | Inspect state, attempt times, adapter and outcomes |

The worker uses the existing kind-index and a conditional 180-second lease. A stale read cannot replace another worker's claim. An interrupted claim becomes eligible after its lease expires. An obsolete reminder is skipped. The SNS client has 5-second connect and 15-second read timeouts and one SDK attempt per worker attempt. NOTIFICATION_MAX_ATTEMPTS defaults to 5 (1–20) and NOTIFICATION_RETRY_SECONDS to 30 (1–86400). The delay doubles after each failure up to one day. A worker only starts a retry on a subsequent run. Processed counts include failed attempts. After exhaustion the item moves to FAILED and retains history. Investigate the configuration and confirm downstream receipt before arranging a manual recovery. No automatic redrive of FAILED events is enabled.

Delivery is at least once within the retry policy. A crash between SNS acceptance and the final DynamoDB write can cause a duplicate. Consumers should deduplicate by event name and booking ID. Standard SNS does not guarantee ordering. Check current booking state before acting. Keep the backend stable for a dataset and use separate tables for local and production operations. Old pre-outbox bookings have no reconstructed notification history.

## Observability

Create /capture-moments/prod in CloudWatch Logs with retention and restricted access. Set CLOUDWATCH_GROUP to that name for Watchtower to create per-process streams and put log events. Alternatively ship JSON stderr with the CloudWatch agent under separate permissions. Avoid duplicate ingestion. The app logs endpoint names, status, request_id and safe event identifiers. Correlate X-Request-ID with request_id.

Suggested Logs Insights query

```
fields @timestamp, request_id, status, duration_ms, event, error
| filter level = "ERROR" or event like /database\.|notification.failed|auth.denied/
| sort @timestamp desc
| limit 100
```

Start with a metric filter `{ $.level = "ERROR" }` and alarm on five errors in five minutes. Track notification.exhausted, aged OUTBOX records, p95 duration_ms, notification failures, login denials, HTTP 5xx and DynamoDB throttling separately. Alarm on EC2 CPUUtilization above 80% over three five-minute periods, StatusCheckFailed above zero, and unhealthy load balancer targets. Route alerts to a separate confirmed operations subscription and test recovery.

## Future EC2 rollout

Use a patched Linux image, private instances behind an HTTPS load balancer, security groups allowing application traffic only from that balancer and managed administrative access. Install requirements in a virtual environment. Run `gunicorn --workers 2 --bind 127.0.0.1:5000 run:app` as a non-root systemd service behind Nginx. Enforce HTTPS, trusted proxy address handling, secure cookies, origin checks and a shared rate limiter backend before multi-worker rollout. Install the corresponding limits storage driver and set RATELIMIT_STORAGE_URI. Confirm /health, access denial paths, a staging reservation race, SNS subscription receipt and log ingestion. Monitor alarms and retain the prior application release for rollback. No EC2 instances, AWS tables, topics or log groups were provisioned for this milestone.
