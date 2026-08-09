"""In-memory audit trail of safety-relevant events.

Not persisted - this is a proof-of-concept demonstration of the kind of
event log a real deployment would need for compliance/audit review (see
"structured logging of every override" in the report's Future Work).
"""

from datetime import datetime

_LOG: list[dict] = []


def record(event: str, **details) -> None:
    _LOG.append({"timestamp": datetime.now().isoformat(timespec="seconds"), "event": event, **details})


def all_events() -> list[dict]:
    return list(reversed(_LOG))
