"""Mock hospital membership registry - stands in for a real patient/EHR lookup.

Lets a returning patient be matched to the doctor they've already been
seeing, so intake can offer that doctor instead of just the least-busy one.
"""

_MEMBERS: dict[str, dict] = {
    "jane doe": {"member_id": "M-10234", "preferred_doctor": "Dr. Patel", "specialty": "Cardiology"},
    "john smith": {"member_id": "M-10877", "preferred_doctor": "Dr. Osei", "specialty": "General Practice"},
    "maria garcia": {"member_id": "M-11290", "preferred_doctor": "Dr. Nguyen", "specialty": "Orthopedics"},
}


def lookup_member(name: str) -> dict | None:
    return _MEMBERS.get(name.strip().lower())
