# Product Requirements — CaptureMoments

## 1. Problem
Manual photographer booking creates scheduling conflicts, fragmented customer/profile records, and delayed communication. CaptureMoments centralizes photographer discovery, availability, reservations, and booking notifications.

## 2. Users and roles
- **Client:** discovers photographers and manages their own reservations.
- **Photographer:** maintains their profile/availability and responds to booking requests.
- **Administrator:** oversees users, photographer listings, and reservations.

## 3. Functional scope
### Client
1. Register, sign in, and sign out.
2. Search and browse active photographer profiles.
3. Inspect portfolio, specialties, service area, experience, and session price.
4. View available appointment slots.
5. Submit a booking request with event type, date/time, location, and notes.
6. View booking history/status and cancel eligible bookings.

### Photographer
1. Sign in to a protected dashboard.
2. Create/update own profile and portfolio details.
3. Add/remove future availability slots.
4. Review incoming requests and accept/reject them.
5. View schedule and booking details.

### Administrator
1. Access a protected admin dashboard.
2. View and search users, photographers, and bookings.
3. Activate/deactivate photographer listings.
4. Review and manage booking records where operationally necessary.

## 4. Booking lifecycle
`PENDING → CONFIRMED → COMPLETED`

Pending requests can also be rejected. A client may cancel a pending booking and, a confirmed booking before its start time. A photographer may accept or reject pending requests. A booking cannot be confirmed if its photographer/time slot is no longer available. All transitions are validated on the server.

## 5. Data requirements
- Users: identity, normalized email, password hash, role, account status, created/updated timestamps.
- Photographer profiles: owner user ID, display name, biography, location/service area, specialties, experience, price, portfolio references, active status.
- Availability: photographer ID, start/end UTC timestamps, status.
- Bookings: booking ID, client ID, photographer ID, slot/date/time, event details, price snapshot, status, timestamps, transition history.

## 6. Non-functional requirements
- Responsive, accessible, intuitive UI.
- Secure authentication and role-based authorization.
- Server-side validation and CSRF protection.
- Consistent UTC storage and clear display timezone.
- No double booking under concurrent requests.
- Useful application logs and actionable errors.
- Automated tests for critical business rules.
- Local-first operation; AWS hosting excluded from this phase.

## 7. Acceptance criteria
- A new client can register, log in, discover a photographer, see availability, submit a booking, and view its status.
- A photographer can create a profile, publish slots, and accept/reject requests.
- An administrator can inspect users, photographers, and reservations and deactivate a listing.
- Conflicting reservations are rejected by persistence/business logic, not merely hidden in the UI.
- Booking lifecycle events invoke the notification abstraction; local mode logs notifications and AWS mode publishes to SNS.
- DynamoDB persistence works against DynamoDB Local and is configured to target AWS DynamoDB without application rewrites.
- IAM least-privilege permissions and CloudWatch logging/monitoring approach are documented.
- Tests cover the critical workflows and security boundaries.
- The app starts locally from documented commands and is distributed through the main branch.

## 8. Local product decisions

Packages apply to the full selected slot. Prices are whole rupees. The eight categories are fixed. Completed booking totals measure booked value, independent of payment collection. Reviews require a completed booking. Weekly schedules generate up to twelve specific sessions at a time. Blocking a date hides open sessions and requires resolving existing holds first.
