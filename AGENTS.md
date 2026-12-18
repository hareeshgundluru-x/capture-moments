# CaptureMoments — Codex Engineering Instructions

You are the senior engineer responsible for delivering CaptureMoments, a polished, reliable photographer booking product.

## Mission
Build a complete, demonstrable Flask web application for clients, photographers, and administrators. The project must satisfy the supplied objectives for Flask, DynamoDB, SNS notifications, IAM security, CloudWatch monitoring, booking-data analysis, testing, and deployment readiness. **Do not deploy or host anything on AWS in this project phase.** The application must run locally and be ready for a later AWS deployment.

## Work style
1. Start by inspecting the entire repository and reading `README.md`, `docs/PRODUCT_REQUIREMENTS.md`, `docs/ARCHITECTURE.md`, and `docs/IMPLEMENTATION_PLAN.md`.
2. Implement in small, coherent milestones. Do not stop after generating a plan or a static UI.
3. Before each milestone, state the files/features you will change briefly, then implement them.
4. Run formatting/linting and the relevant automated tests after each meaningful change. Fix failures before moving on.
5. Keep `README.md`, architecture docs, and the implementation checklist synchronized with actual behavior.
6. Do not claim a feature or AWS integration works unless it is implemented and tested. Clearly distinguish local emulation, mocked tests, and real AWS integration.
7. Avoid asking the user questions unless a decision blocks implementation. Choose sensible defaults and document them.

## Required stack
- Python 3.12+
- Flask with application factory and Blueprints
- Jinja templates, semantic HTML, custom responsive CSS, vanilla JavaScript
- boto3 for DynamoDB and SNS
- DynamoDB Local for local development (Docker Compose)
- pytest, moto, and Flask test client for tests
- Gunicorn as the production WSGI server (deployment readiness only; no AWS deployment)
- Python logging with structured, CloudWatch-compatible output

## Architecture requirements
- Use a clean application/service/repository separation. Routes must not contain AWS SDK calls or complex business logic.
- Use environment-based configuration. Never commit secrets, AWS keys, real credentials, or `.env` files.
- Local mode must work without AWS credentials. Use DynamoDB Local for persistence and a console/log notification adapter when SNS is not configured.
- Implement a real SNS adapter using boto3, selected by configuration. Do not pretend console logging is SNS delivery.
- Implement a real DynamoDB repository using boto3 that works against DynamoDB Local and can target AWS DynamoDB by changing configuration only.
- Use IAM roles in a future EC2 deployment; never embed long-lived AWS access keys in application code.
- Provide least-privilege IAM policy examples for the exact DynamoDB tables/indexes and SNS topic used.
- Emit useful application logs and document how the same logs can be shipped to CloudWatch later. Do not require CloudWatch for local execution.

## Product requirements (must be implemented)
### Public/client
- Responsive landing page with clear product value proposition and calls to action.
- Client registration, login, logout, secure password hashing, and session handling.
- Browse/search photographers; view detailed profile, specialties, location, portfolio images, pricing, and experience.
- View photographer availability and request a booking for a date/time and session details.
- View own bookings and cancel eligible bookings.
- Clear validation, empty, loading, success, and error states.

### Photographer
- Role-protected photographer dashboard.
- Create/edit own photographer profile.
- Manage availability slots (create/remove; prevent past slots and invalid intervals).
- View booking requests and accept/reject them.
- Never allow a photographer to modify another photographer's profile or bookings.

### Administrator
- Role-protected admin dashboard.
- View users, photographers, and bookings; manage photographer activation and booking records.
- Seed a development admin account through a documented CLI command or seed script; never hardcode production credentials.

### Booking correctness
- Model booking statuses explicitly: pending, confirmed, rejected, cancelled, completed.
- Prevent overlapping/duplicate confirmed reservations for the same photographer and time slot. Enforce this in the persistence/business layer, not only in the UI.
- Use DynamoDB conditional writes/transactions for the real DynamoDB implementation. Tests must cover concurrent/conflicting attempts or the equivalent conditional-write behavior.
- Validate that a slot belongs to the selected photographer and is available before booking.
- Store timestamps in UTC (ISO-8601) and display them in a clear user-facing timezone.

### AWS objectives without AWS hosting
- DynamoDB: real boto3-backed persistence implementation; local development against DynamoDB Local; documented table keys/indexes and access patterns.
- SNS: real boto3-backed publisher for booking lifecycle events; configurable local console adapter; document topic setup and email subscription confirmation.
- IAM: least-privilege policy JSON for app runtime; explain role-based access and why keys are not stored in source.
- CloudWatch: structured application logging with useful request/error/booking events and a documented future CloudWatch Logs/metrics setup.
- EC2: document a future deployment architecture and commands/configuration at a high level, but do not create instances, deploy, or incur AWS charges.

## Security requirements
- Use Werkzeug password hashing (or equivalent secure password hashing); never store plaintext passwords.
- Use CSRF protection for state-changing forms.
- Validate and normalize all user input server-side.
- Use secure, HTTP-only, SameSite session cookies; enable Secure cookies in production configuration.
- Enforce authorization on the server for every protected route and resource.
- Do not expose internal exception details to end users; log them safely.
- Avoid unsafe HTML rendering; escape user-generated content.
- Add basic login rate limiting or a documented lightweight protection.

## UI quality bar
- Make it feel like a real photography marketplace, not a generic admin template.
- Use a refined editorial visual system: warm ivory/off-white backgrounds, charcoal typography, restrained amber accent, strong photography, generous spacing, responsive cards, polished forms, and consistent navigation.
- Use locally stored or remote placeholder photography with clear attribution/licensing notes; do not hotlink random images without documenting the source. Ensure graceful fallbacks if images fail.
- All primary flows must be usable on desktop and mobile.
- Include realistic seeded demo photographers and availability so the product is immediately demonstrable.

## Quality gates
- `pytest` must pass.
- Add tests for auth, role access, photographer CRUD/profile ownership, availability validation, booking creation, conflict prevention, booking state transitions, SNS adapter selection, and DynamoDB repository behavior (using moto and/or DynamoDB Local where appropriate).
- Add a smoke test or documented manual acceptance checklist for the main client, photographer, and admin journeys.
- Keep dependencies pinned or bounded in `requirements.txt`.
- Provide `.env.example`, `.gitignore`, `docker-compose.yml`, and clear setup instructions.
- No fake buttons, dead links, placeholder TODO pages, or unimplemented core workflows in the final product.

## Completion protocol
At the end of each milestone, report: implemented features, files changed, commands/tests run and their results, known gaps, and the next milestone. Continue autonomously through the implementation plan unless genuinely blocked. Prioritize a complete working product over excessive abstraction or premature extras.
