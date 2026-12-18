# Architecture — CaptureMoments

## 1. High-level architecture

```text
Browser (Client / Photographer / Admin)
                 |
              Flask
     (Blueprints, auth, validation)
                 |
       Application / Domain Services
          /                 \
 DynamoDB Repository     Notification Service
       |                       |
 DynamoDB Local / AWS       Console / Amazon SNS

JSON stderr logs → optional Watchtower → CloudWatch Logs
```

## 2. Application layers
- **Presentation:** Jinja templates, static CSS/JS, Flask Blueprints.
- **Application services:** authentication, photographer discovery, availability, booking lifecycle, administration.
- **Persistence:** repository interfaces and a boto3 DynamoDB implementation. Local development points to DynamoDB Local.
- **Notifications:** interface with console and SNS implementations selected by configuration.
- **Observability:** structured logs with request IDs and domain event context; optional Watchtower log handler.

Routes should orchestrate services and responses only. AWS SDK calls belong in infrastructure adapters.

## 3. Storage and application boundaries

See [database design](DATABASE_DESIGN.md) for the single-table schema and transaction guarantees. The app factory in app/__init__.py loads environment settings, initializes extensions and registers CLI commands. app/web.py routes delegate validation, availability, booking and review rules to app/domain.py. app/store.py isolates the DynamoDB client and conditional writes. app/events.py configures JSON logs and console, test and SNS adapters. app/seed.py creates fictional local portfolios.

## 4. Booking flow

1. Browse a studio's published packages and choose an open date and time.
2. Review the server-generated quote and submit a signed request with CSRF protection.
3. Persist the reservation and booking atomically. Show the current status and history in both dashboards.
4. Accept or reject through the studio dashboard. Clients can cancel before start. Admin overrides are audited.
5. After the scheduled end, the studio or administrator can mark a confirmed booking completed. The client can leave one public review.
6. The transaction includes a lifecycle event. A worker publishes after commit. Delivery failures are logged and retried without rolling back a reservation. See [AWS operations](AWS_INTEGRATION.md).

## 5. Security

Flask-Login reloads the current account on each request. Password changes and suspension rotate the session token. Photographer approval precedes login. All mutations use POST and Flask-WTF CSRF checks. Booking reads and actions verify ownership or admin privileges. Login and registration are rate limited by source IP. The browser receives only template-selected fields. Public email is opt-in and confirmed parties can see their counterpart's contact address. HTTPS image links load in the viewer's browser with a no-referrer policy.


## 6. Read models and delivery

app/lists.py streams projected index pages for dashboards, account search and booking totals. app/outbox.py handles event creation, revision-checked delivery claims, terminal state and retry timing. app/events.py implements the adapters. An SNS publish is never required to return a booking confirmation. No additional database service is needed. The worker is a separate scheduled CLI command. [Database performance](DATABASE_PERFORMANCE.md) explains remaining partition costs.
