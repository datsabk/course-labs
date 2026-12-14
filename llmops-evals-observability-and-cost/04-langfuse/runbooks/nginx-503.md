# nginx HTTP 503 Upstream Timeout Runbook

When nginx returns HTTP 503 during checkout traffic spikes, inspect `/var/log/nginx/error.log` for upstream timeouts.
Check `proxy_read_timeout 60s` and verify the `checkout-api:8080` upstream pool is not saturated in production.
Reload the nginx config with `nginx -t && systemctl reload nginx` after adjusting upstream pool capacity.
