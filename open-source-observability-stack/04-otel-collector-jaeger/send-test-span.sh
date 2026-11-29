#!/usr/bin/env bash
# Sends one test span to the lab's OpenTelemetry Collector over OTLP/HTTP (port 4318), so you can watch it pass
# through the traces pipeline (lesson 13, OTel Collector Pipelines).
#
# Run it from this folder while the lab is up:   bash send-test-span.sh
# Then find the span in two places, one per exporter of the traces pipeline:
#   docker compose logs otel-collector             the debug exporter prints it (once you have added debug)
#   http://localhost:16686, Service: pipeline-test the otlp_grpc/jaeger exporter sent it to Jaeger
set -u

endpoint="http://localhost:4318/v1/traces"

# Random IDs, written as hex: 16 bytes for the trace ID, 8 bytes for the span ID.
trace_id=$(od -An -tx1 -N16 /dev/urandom | tr -d ' \n')
span_id=$(od -An -tx1 -N8 /dev/urandom | tr -d ' \n')

# OTLP wants times in nanoseconds since 1970. The span starts now and lasts 120 ms.
start_ns=$(( $(date +%s) * 1000000000 ))
end_ns=$(( start_ns + 120000000 ))

# OTLP/JSON: one resource (what sent it), one scope (which code made it), one span. "kind": 2 means SERVER.
# user.email is there on purpose: the attributes processor that lesson 13 adds deletes it.
payload=$(cat <<EOF
{"resourceSpans":[{
  "resource":{"attributes":[{"key":"service.name","value":{"stringValue":"pipeline-test"}}]},
  "scopeSpans":[{
    "scope":{"name":"send-test-span.sh"},
    "spans":[{
      "traceId":"${trace_id}","spanId":"${span_id}",
      "name":"test-span","kind":2,
      "startTimeUnixNano":"${start_ns}","endTimeUnixNano":"${end_ns}",
      "attributes":[
        {"key":"http.route","value":{"stringValue":"/checkout"}},
        {"key":"user.email","value":{"stringValue":"test@example.com"}}
      ]
    }]
  }]
}]}
EOF
)

if ! status=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$endpoint" \
    -H 'Content-Type: application/json' --data "$payload"); then
  echo "Could not reach the Collector at $endpoint. Is otel-collector Up? Check with: docker compose ps" >&2
  exit 1
fi

if [ "$status" = "200" ]; then
  echo "HTTP 200: the Collector accepted span \"test-span\" in trace $trace_id"
else
  echo "The Collector answered HTTP $status. Read its log: docker compose logs otel-collector" >&2
  exit 1
fi
