# Notification delivery and Redis

```mermaid
sequenceDiagram
    participant API as FastAPI workflow
    participant DB as PostgreSQL
    participant Dispatcher as Dispatcher in worker process
    participant Queue as Redis and RQ
    participant Consumer as RQ worker
    participant SMTP as SMTP or local log
    API->>DB: Commit workflow and notification row
    Dispatcher->>DB: Scan SLA deadlines and poll due notifications
    Dispatcher->>Queue: Enqueue notification ID with unique job ID
    Consumer->>Queue: Consume queued ID
    Consumer->>DB: Reload and lock notification
    Consumer->>SMTP: Attempt delivery
    alt Delivery succeeds or local mode logs it
        Consumer->>DB: Record sent or logged
    else Delivery fails
        Consumer->>DB: Schedule retry or mark failed
    end
```

The API produces durable notification records for workflow events. The Python worker scans SLA deadlines and can create notifications itself. Its dispatcher reads pending and due retry records, enqueues their IDs via RQ with JSON serialization, and drains the queue using a local worker. Each job reloads its record from PostgreSQL and checks eligibility under a row lock.

| Outcome | Behavior |
| --- | --- |
| SMTP accepts the message | Store `sent` and record the attempt timestamp. |
| SMTP host is unset | Log the attempt and store `logged`. |
| Delivery raises a handled error | Store the exception type and schedule retries after 30 seconds, 2 minutes, and 5 minutes. |
| Retry budget is exhausted | Store `failed`. Administrators can inspect delivery state and attempts. |
| Redis is unavailable | Pending rows stay in PostgreSQL. The dispatcher retries when the queue is reachable. API commits do not depend on email delivery. |

RQ uses a unique job ID per notification. PostgreSQL is the source of truth for attempts and retries and lets the dispatcher rebuild eligible work after a queue interruption. Redis has append-only persistence enabled for the local environment. If the worker exits after SMTP accepts an email and before the database commit, it can send the notification again. The delivery path provides no exactly-once guarantee.

Redis also holds administrator dashboard aggregates under a 30-second TTL. Successful ticket and user writes trigger best-effort cache invalidation. Reads fall back to PostgreSQL when Redis is unavailable. Login state is stored in PostgreSQL.

A Redis-backed queue fits background delivery because the app already uses Redis, and the jobs carry only IDs. Workflow events are handled inside the app. A streaming broker becomes more relevant if several independent services need their own copies of the same events and support for replay.
