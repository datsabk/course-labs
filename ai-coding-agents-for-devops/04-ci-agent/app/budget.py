"""Error-budget maths for the lab's small service (Python standard library only).

An SLO (service level objective) such as 99.9 % says how much of the time a service must work. Its error budget is
the rest: the downtime the SLO allows in a window of days. 99.9 % over 30 days allows 43.2 minutes.
"""

MINUTES_PER_DAY = 24 * 60


def allowed_downtime_minutes(slo_percent, days=30):
    """Minutes of downtime that an SLO of slo_percent allows in a window of `days` days."""
    if not 0 < slo_percent < 100:
        raise ValueError("slo_percent must be above 0 and below 100")
    if days <= 0:
        raise ValueError("days must be above 0")
    return days * MINUTES_PER_DAY * (100 - slo_percent) / 100


def budget_left_percent(slo_percent, downtime_minutes, days=30):
    """How much of the error budget is left, in percent: 100 when nothing is spent, 0 when it is all gone."""
    allowed = allowed_downtime_minutes(slo_percent, days)
    left = (allowed - downtime_minutes) / allowed * 100
    return max(0.0, round(left, 1))
