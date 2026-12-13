"""Reads Prometheus and Alertmanager API answers for the 04-alerts scripts.

The scripts fetch the JSON through the Kubernetes API server with kubectl get --raw
and pipe it in, so this file only parses and prints. Python standard library only.

  ... /api/v1/rules?type=alert | python3 alerts.py loaded        # are the shop rules in?
  ... /api/v2/status           | python3 alerts.py routes        # are the routes in?
  ... /api/v2/status           | python3 alerts.py webhook       # has shop-oncall a webhook? (connect.sh)
  ... /api/v1/rules?type=alert | python3 alerts.py rules         # each rule's state
  ... /api/v2/alerts           | python3 alerts.py alertmanager  # what Alertmanager holds

loaded, routes and webhook exit with 0 when the lab's config is in place, 1 when not yet.
"""
import json
import sys

GROUP = "shop"
RULES = ["CheckoutHighErrorRate", "CheckoutHighLatency", "ShopPodRestarting"]
RECEIVERS = ["shop-oncall", "shop-tickets"]
HIDDEN = {"alertname", "severity"}  # printed separately, not with the other labels


def read_json():
    try:
        return json.load(sys.stdin)
    except ValueError:
        return {}


def shop_rules(answer):
    """The alerting rules of group shop, by name."""
    for group in answer.get("data", {}).get("groups", []):
        if group.get("name") == GROUP:
            return {r["name"]: r for r in group.get("rules", []) if r.get("type") == "alerting"}
    return {}


def duration(seconds):
    seconds = int(seconds or 0)
    return f"{seconds // 60}m" if seconds and seconds % 60 == 0 else f"{seconds}s"


def stamp(text):
    """2026-12-13T10:41:07.12345Z -> 2026-12-13T10:41:07Z"""
    if not text:
        return "?"
    return text[:19] + ("Z" if text.endswith("Z") else "")


def label_text(labels):
    return " ".join(f"{k}={v}" for k, v in sorted(labels.items()) if k not in HIDDEN)


def number(text):
    try:
        return f"{float(text):.4g}"
    except (TypeError, ValueError):
        return str(text)


def cmd_loaded():
    rules = shop_rules(read_json())
    missing = [name for name in RULES if name not in rules]
    if missing:
        return 1
    for name in RULES:
        rule = rules[name]
        print(f"rule {name}: for {duration(rule.get('duration'))}, "
              f"severity={rule.get('labels', {}).get('severity', '?')}, health {rule.get('health', '?')}")
    return 0


def cmd_routes():
    original = read_json().get("config", {}).get("original", "")
    if not all(f"name: {name}" in original for name in RECEIVERS):
        return 1
    print('alertmanager: severity="page" goes to shop-oncall, everything else to shop-tickets')
    return 0


def cmd_webhook():
    # Alertmanager shows a webhook's url as <secret>, so look for webhook_configs itself.
    original = read_json().get("config", {}).get("original", "")
    if "name: shop-oncall" not in original or "webhook_configs" not in original:
        return 1
    print("alertmanager: shop-oncall has its webhook to the summariser")
    return 0


def cmd_rules():
    rules = shop_rules(read_json())
    if not rules:
        print(f"no rule group {GROUP} yet: run ./load-rules.sh")
        return 1
    for name, rule in sorted(rules.items()):
        alerts = rule.get("alerts") or []
        states = {a.get("state") for a in alerts}
        # A rule is firing if any of its alerts fires, pending if one waits out its for.
        state = "firing" if "firing" in states else "pending" if "pending" in states else "inactive"
        print(f"{name:<22} {state:<9} for {duration(rule.get('duration'))}  "
              f"severity={rule.get('labels', {}).get('severity', '?')}")
        for a in alerts:
            print(f"    {a.get('state')} since {stamp(a.get('activeAt'))}  value {number(a.get('value'))}  "
                  f"{label_text(a.get('labels', {}))}")
    return 0


def cmd_alertmanager():
    alerts = read_json()
    if not isinstance(alerts, list):
        print("Alertmanager did not answer with a list of alerts")
        return 1
    if not alerts:
        print("no alerts: nothing is firing (pending alerts stay inside Prometheus)")
        return 0
    for a in sorted(alerts, key=lambda x: x.get("labels", {}).get("alertname", "")):
        labels = a.get("labels", {})
        receivers = ", ".join(r.get("name", "?") for r in a.get("receivers", [])) or "none"
        print(f"{labels.get('alertname', '?')}  {a.get('status', {}).get('state', '?')}  "
              f"receiver {receivers}  firing since {stamp(a.get('startsAt'))}")
        print(f"    labels       severity={labels.get('severity', '?')} {label_text(labels)}")
        for key, value in sorted(a.get("annotations", {}).items()):
            print(f"    {key:<12} {value}")
    return 0


COMMANDS = {"loaded": cmd_loaded, "routes": cmd_routes, "webhook": cmd_webhook, "rules": cmd_rules,
            "alertmanager": cmd_alertmanager}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    sys.exit(COMMANDS[sys.argv[1]]())
