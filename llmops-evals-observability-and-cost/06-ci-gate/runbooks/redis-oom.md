# Cache Memory Eviction Runbook

When `valkey-cache` hits memory pressure, inspect current eviction stats with `INFO memory`.
Set `maxmemory-policy allkeys-lru` in the cache parameters so old keys evict cleanly instead of failing writes.
Never flush the entire cache during peak hours without backing up session state.
