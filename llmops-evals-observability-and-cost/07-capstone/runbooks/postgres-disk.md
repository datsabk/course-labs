# postgres Disk Space Runbook

When the postgres disk hits 95% full during peak traffic, check free space first with `df -h`.
Inspect write-ahead log growth in `/var/lib/postgresql/pg_wal` and verify replication lag before acting.
Never run `rm -rf` inside `pg_wal` or delete data files blindly.
