# Lost upload: cause, fix and reliability check (2026-12-23)

One invoice in the [second 500-invoice run](e2e_500_after_fix/README.md) was never processed.
Upload queued the processing task before committing the database rows, so the worker could look
for the job before it existed. Reprocess had the same order. The run's files are left as they were.

## Fix

- Upload and reprocess commit first, then queue.
- The worker claims a job only while it is pending, so a second delivery does nothing.
- The API checks every 15 s. A job still pending after 30 s is queued again if the queue holds no
  message. A job not processed within 30 minutes, or left running by a stopped worker for that
  long, is shown as failed and can be reprocessed. The times are settings.

## Check

Real API and one worker (`--pool=solo`) with temporary PostgreSQL and Redis. This checks
delivery only; it is not a benchmark and no Odoo was involved.

| Case | Result |
|---|---|
| 200 invoices uploaded 16 at a time (3.4 s) | 200 processed in 10.7 s, one extraction each |
| 20 uploaded with the worker stopped, queue then deleted, worker restarted | 20 requeued and processed, one extraction each |
