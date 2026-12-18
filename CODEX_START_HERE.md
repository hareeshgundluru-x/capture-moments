# Codex Task — Build CaptureMoments End to End

Read `AGENTS.md` first and obey it throughout. Then read all files under `docs/`.

## Objective
Turn this starter repository into a polished, complete, tested photographer booking web application. The user wants the product completed as early as possible and pushed to GitHub. **Do not host or provision AWS resources.**

## Execution instructions
1. Inspect repository state and produce a short implementation plan mapped to `docs/IMPLEMENTATION_PLAN.md`.
2. Implement M0 foundation first. Make sure `docker compose up -d dynamodb-local`, Flask startup, table initialization, and health check work on Windows PowerShell and macOS/Linux.
3. Continue through M1–M6 without waiting for user approval between normal engineering decisions.
4. Build a high-quality responsive photography marketplace UI, not just a dashboard. Seed convincing demo photographers and sample slots.
5. Implement server-side authorization, CSRF, secure password hashing, validation, and booking conflict prevention.
6. Use a real boto3 DynamoDB repository against DynamoDB Local. Provide an SNS adapter that really calls boto3 when `NOTIFICATION_BACKEND=sns`, and a console adapter for default local mode. Add tests for both adapters without sending real emails.
7. Implement and test all user journeys: client, photographer, admin.
8. Add useful tests and run the full suite. Fix all failures. Do not skip tests to make the build green.
9. Update docs with exact commands, demo accounts, data model, AWS integration configuration, IAM permissions, CloudWatch approach, and limitations.
10. Keep the application runnable locally without AWS credentials. No AWS hosting/provisioning.

## Product acceptance checklist
- [ ] Public landing page and photographer discovery
- [ ] Registration/login/logout
- [ ] Client booking and booking history
- [ ] Photographer profile and availability management
- [ ] Photographer accept/reject booking actions
- [ ] Admin dashboard and management actions
- [ ] Conflict-safe booking/slot reservation
- [ ] DynamoDB Local persistence through boto3
- [ ] AWS DynamoDB configuration path
- [ ] SNS publisher plus local console notification adapter
- [ ] IAM least-privilege policy documentation
- [ ] Structured logs and CloudWatch readiness documentation
- [ ] Automated tests for critical workflows and access control
- [ ] Complete README and manual demo checklist
- [ ] No AWS resources created and no AWS hosting

## Final report
When done, report the exact setup/run commands, demo credentials, test results, implemented requirements, and any remaining limitations. Do not say complete if any acceptance item is missing.
