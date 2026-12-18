# Implementation Plan and Acceptance Tracker

## M0 — Foundation
- [x] Flask application factory and configuration
- [x] Blueprints, base layout, responsive design system
- [x] Docker Compose DynamoDB Local
- [x] Dependency setup, environment example, logging
- [x] Health check and CLI commands

## M1 — Authentication and roles
- [x] Registration/login/logout
- [x] Secure password hashing and CSRF
- [x] Client/photographer/admin role authorization
- [x] Development admin seed command
- [x] Auth and access-control tests

## M2 — Photographer marketplace
- [x] Photographer profile repository and service
- [x] Browse/search/detail pages
- [x] Photographer profile management
- [x] Seed realistic demo photographers
- [x] Marketplace tests

## M3 — Availability and booking engine
- [x] Availability CRUD and validation
- [x] Client booking creation/history/cancellation
- [x] Photographer accept/reject workflow
- [x] Conditional slot claim / conflict prevention
- [x] Booking state transition and concurrency tests

## M4 — AWS integrations
- [x] boto3 DynamoDB repository
- [x] DynamoDB Local initialization and seed support
- [x] SNS notification adapter and console adapter
- [x] Booking lifecycle notification events
- [x] Least-privilege IAM policy example
- [x] CloudWatch-compatible structured logs and guide

## M5 — Admin and product polish
- [x] Admin overview and management screens
- [x] Search, filters, pagination where useful
- [x] Responsive and accessible UI pass
- [x] Empty/error/success states
- [x] Demo data and end-to-end acceptance checklist

## M6 — Verification and GitHub handoff
- [x] Full pytest suite passes
- [x] Chromium client journey verified
- [x] Chromium photographer journey verified
- [x] Chromium admin journey verified
- [x] README and architecture reflect actual implementation
- [x] No secrets or local data committed
- [x] Release prepared for main with application code, documentation and local assets.

## Explicitly out of scope for this phase
- Creating AWS accounts/resources
- Launching EC2 or hosting the application on AWS
- Creating live SNS topics or sending real customer emails
- Provisioning production infrastructure or incurring AWS charges

The code must remain AWS-ready so these can be completed in a later deployment phase.

## Milestone 2 verification

- [x] Reproduced the 21-case baseline before changes.
- [x] Tested quote replay, concurrent holds, expired requests and rollback.
- [x] Implemented transactional events, leased delivery, history and retry CLI.
- [x] Added projected lists, dashboard pagination, server account search and historical fixtures.
- [x] Verified session rotation, role boundaries, request timing and error redaction.
- [x] Ran 35 pytest cases and a CSRF-enabled Chromium journey at four widths.
- [x] Ran the local read workload and documented the six objectives.
- [ ] Native Windows, managed AWS integration and production load tests remain outside local verification.

See the [audit and objective matrix](ENGINEERING_AUDIT.md). Next milestone should verify Windows, introduce shared throttling, automate worker scheduling and redrive, and benchmark cursor-based reads on larger partitions. Obtain separate authorization for live infrastructure.
