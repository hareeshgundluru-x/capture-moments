# Database performance and reliability

## Access paths

See [schema and invariants](DATABASE_DESIGN.md). All point reads use strongly consistent GetItem. Lists use Query against kind-index, artist-index or client-index with created as the sort key. No Scan is used. Indexes can lag. Every write checks base-table revisions or absence. Projected reads should never be written back as full records.

Discovery returns six profiles per page, ordered by availability, price, name or rating. Booking history returns ten rows per page for all roles. Admin accounts have an independent ten-row page and a server-side name/email filter. Audit history stops at 30. The iterator follows LastEvaluatedKey. Booking dashboards compute counts while streaming projected fields and keep a page, the latest three updates and upcoming sessions. Admin account projections exclude hashes, tokens, schedules and portfolios.

These are numbered application pages. Exact totals and arbitrary filters still traverse the matching index partition. Global discovery sorting materializes matching summaries. Projection expressions reduce network transfer and decoding, not billed index reads. GSI projections remain ALL. Numbered pages can shift on concurrent inserts. For higher traffic, use a stable time-plus-ID cursor, public projections, incremental counters and sharded search or time buckets. Measure consumed capacity under representative traffic first.

## Limits and contention

A booking creation uses four distinct transaction entries including the client condition and outbox event. Confirmation can also check the client and admin revisions and insert audit history. These fit the DynamoDB limit of 100 operations and 4 MB per transaction. The 400 KB item limit still applies. Studios cap sessions at 500, reviews at 20 displayed texts and portfolios at 12 links. Calendar writes replace the studio aggregate. Competing edits can conflict even for disjoint slots. Split by studio and date before increasing these limits. The outbox uses a sparse logical queue on kind-index. A worker skips future due times in memory. Add a partitioned due-time index if delayed queues grow.

## Reproducible local measurement

With DynamoDB Local running, execute `python -m tests.load_market`. This uses a random isolated table with nine studios, twelve client accounts and 24 historical bookings. It warms four paths, then uses four threads for 100 Flask test-client requests, equally divided among home, page two of discovery, a city filter and studio detail. It checks status and expected content for each request and deletes the table afterward.

One Linux x86-64 run with Python 3.12.14 and DynamoDB Local 3.3.2 completed **100/100** requests in **0.73 s**, **136.7 requests/s**, median **25.4 ms**, nearest-rank p95 **54.7 ms**. This excludes seed time, network ingress, TLS, external services and browser rendering. This measures a small local read workload. Write races are tested separately with the pytest concurrency and rollback cases. No AWS capacity or production latency is inferred.

A second run of the same command completed 100/100 in 0.88 s, 114.0 requests/s, median 27.4 ms and p95 87.6 ms. The variation illustrates why neither run should be used for sizing or a service-level target.
