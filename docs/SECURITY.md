# Security boundaries

Only local development has been exercised. Protect the emulator like a database with no access controls. Compose binds port 8000 to loopback. The volume initializer changes ownership of the dedicated volume and exits. The service uses the image's non-root account.

## Accounts

- Registration normalizes email and atomically reserves it. Clients cannot register as admin. New studios start inactive. Use the password-prompting create-admin CLI from a trusted shell. Use unique passwords and never reuse demo passwords.
- Werkzeug salted hashing protects passwords. Login accepts only active users. The limits per source IP are six login and ten registration POSTs per minute. The local memory backend is per process. Configure a shared backend and trusted proxy addressing for multiple workers.
- Login clears prior session state. Cookies are signed, HTTP-only and SameSite Lax. Permanent sessions have an eight-hour lifetime from signing with refresh on each request disabled. Session mutations can reissue a cookie. Logout, password change and suspension rotate a server-side account token, invalidating other sessions. AWS mode forces Secure cookies and requires a configured secret of at least 32 characters. Use a generated random secret, rotate after exposure and enforce HTTPS.
- Flask-WTF validates state-changing forms. Role checks cover protected endpoints. Booking access uses client and photographer IDs from stored records. Schedule and profile mutations target the signed-in user. Admin changes write audit entries in the same transaction. Redirect destinations are local and do not trust next.
- The signed 15-minute review token includes the quoted details. Signing provides integrity but no confidentiality. It travels in a POST form. Avoid logging request bodies. Contact sharing is opt-in on profiles or limited to confirmed bookings and admin access.

## Browser and operations

Jinja escapes user content. CSP restricts scripts, framing and forms. Inputs are bounded, including a 64 KiB request ceiling. There is no file upload handler. Images are limited to local demo paths and HTTPS links. The browser fetches remote URLs directly, so remote hosts can see viewer IPs. Use controlled storage or an allowlist for a public release. Only publish material you have rights to use.

JSON logs contain endpoint names, request IDs, durations, event identifiers and exception types. Flask development access logging is suppressed to avoid recording query parameters. Restrict reverse proxy logs as well. Keep debugging disabled in shared environments. Support staff should request the correlation ID instead of passwords or screenshots of private records.

The repository ignores .env, .venv, instance data and cache files. The tracked example contains no working secrets. The local SDK signing strings are non-secret emulator inputs. Review staged files and use secret scanning before publication. If credentials leak, revoke them and rotate affected sessions immediately.

## Remaining release gates

Use verified email and recovery flows, admin MFA, shared throttling, TLS, access logs with redaction, retention rules and backups. Duplicate registration can reveal address availability. No formal penetration test or external security certification was performed. See [tests](TESTING.md) for local defensive coverage.
