"""Mock insurance coverage lookup - stands in for a real eligibility/coverage API.

Emergency care is never gated on this: insurers can't deny emergency
treatment, so callers should skip this check entirely for Urgency.EMERGENCY.
"""

_COVERAGE: dict[str, set[str] | str] = {
    "Acme Health": "ALL",
    "Blue Horizon": "ALL",
    "CarePlus Bronze": {"General Practice", "Cardiology", "Orthopedics"},
    "Sunrise Basic": {"General Practice", "Dermatology"},
    "Uninsured / Self-pay": set(),
}


def known_providers() -> list[str]:
    return list(_COVERAGE)


def check_coverage(provider: str, specialty: str) -> bool:
    """True if the given plan covers the recommended specialty. Unrecognized
    plans are treated as unconfirmed (not covered) rather than assumed OK."""
    plan = _COVERAGE.get(provider.strip())
    if plan is None:
        return False
    if plan == "ALL":
        return True
    return specialty in plan
