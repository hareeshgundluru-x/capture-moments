# DynamoDB design

One on-demand table named DYNAMODB_TABLE_PREFIX plus `_market`. All key attributes are strings. The base partition key is id with no sort key. User, booking and audit IDs are random UUID hex. Creation and update instants use ISO UTC. The CLI creates the table and indexes once and waits for availability. Changes to an existing schema require a separate migration.

| Access | Operation |
|---|---|
| Sign in | Strong GetItem on email:normalized-address then user UUID |
| Session, public profile, slots or booking | Strong GetItem by UUID |
| Studios, users, all bookings or audit | Query kind-index on PHOTOGRAPHER, CLIENT, ADMIN, BOOKING or AUDIT |
| Client history | Query client-index on client UUID |
| Photographer history | Query artist-index on photographer UUID |

All three GSIs project all fields with created as descending query sort key. Email pointers omit kind. Only bookings have client and artist. Index queries follow LastEvaluatedKey. Lists can lag after writes. Direct detail reads and mutation checks use the base table. Search and totals process matching partitions in memory, with six results per discovery page. This suits the local dataset. At larger scale use dedicated public projections, partitioned indexes, cursor pagination and incremental aggregates.

## Invariants

- Registration atomically inserts the account and email pointer with attribute_not_exists(id). Full email normalization includes case folding.
- Each write replaces a row with a fresh random rev after checking the previous rev. A photographer owns the slot map keyed by UTC start. Intervals are half-open. Publishing requires every interval to be disjoint and every date to be open. A concurrent calendar change invalidates the writer's revision. One editor can conflict with another even on different dates.
- Request review signs the server-derived quote for 15 minutes. Submission recomputes the quote and checks identity, price, category, future availability and ownership. TransactWriteItems checks the client version, replaces the photographer with the chosen slot held by booking ID and inserts the pending booking. A concurrent contender cannot commit against the old revision. Transaction cancellation leaves no partial hold or booking.
- A pending hold survives confirmation. Rejection, cancellation or completion clears only a matching booking's hold in the same transaction as status history. Ended slots cannot be rebooked. Admin changes include an audit item. Reviews atomically mark a completed booking reviewed and update the photographer's average and latest 20 review texts.
- A studio has at most 500 slots, 12 portfolio links and three packages. Remove old unreserved slots as needed. Keep aggregates below the DynamoDB 400 KB limit. Split calendars by date before increasing capacity.

## Milestone 2 additions

The signed quote carries a fresh booking UUID. Replaying a valid signed submission returns that booking even after cancellation. A new quote is needed to book again. The booking transaction also inserts an event with id event:BOOKING_ID:ACTION. The existing kind-index covers OUTBOX, DELIVERED, FAILED and SKIPPED states. Each event stores its due instant, attempt count, current state and outcome history. Lease acquisition and finalization use the same revision checks as reservations. No index migration is required. Pre-upgrade events are not reconstructed. See [performance](DATABASE_PERFORMANCE.md) and [worker operations](AWS_INTEGRATION.md).
