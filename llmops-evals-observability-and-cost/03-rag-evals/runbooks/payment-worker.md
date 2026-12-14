# payment-worker Restart Runbook

When `payment-worker` queues back up, drain active jobs for 30 seconds before reloading.
Run `systemctl reload payment-worker` to reload workers cleanly without dropping in-flight payments.
Never run `kill -9` on the worker process because half-written charges will fail reconciliation.
