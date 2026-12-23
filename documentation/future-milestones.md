# Future M4–M6 expansion plan

This repository intentionally implements only M1–M3. The directories `backup/`, `recovery/`, and `monitoring/` are reserved for later work.

- **M4 — Backup automation:** define data scope, RPO/RTO, retention and lifecycle rules; implement encrypted/versioned S3 backup workflows, least-privilege roles, scheduling, and restore validation.
- **M5 — Recovery orchestration:** document recovery runbooks, dependency ordering, idempotency, approval gates, and regional strategy; implement recovery only after backup artifacts and target environment are defined.
- **M6 — Monitoring and operations:** add alarms, actionable event history, operational dashboards, audit, runbooks, and cost/security review.

Before any later milestone, specify data classification, retention obligations, allowed regions, recovery objectives, ownership, budget, identity model, and a test environment. Do not infer a production recovery policy from the sample web health service.
