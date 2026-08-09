from audit import record
from models import Appointment, BookingResult, Urgency

# Mock doctor directory: specialty -> list of doctors, each tracking their
# remaining open slots and who's already booked. A real system would replace
# this with a call to a scheduling/EHR API. Multiple doctors per specialty
# so load-balancing has something to balance.
_DOCTORS: dict[str, list[dict]] = {
    "Cardiology": [
        {"name": "Dr. Patel", "slots": ["2026-08-06T14:00", "2026-08-07T10:00"], "booked": []},
        {"name": "Dr. Chen", "slots": ["2026-08-06T15:30", "2026-08-08T09:00"], "booked": []},
    ],
    "Emergency Medicine": [
        {"name": "On-call ER", "slots": ["2026-08-06T09:00", "2026-08-06T09:30", "2026-08-06T10:00"], "booked": []},
    ],
    "Orthopedics": [
        {"name": "Dr. Nguyen", "slots": ["2026-08-08T11:00", "2026-08-09T15:30"], "booked": []},
        {"name": "Dr. Brooks", "slots": ["2026-08-07T13:00", "2026-08-10T09:00"], "booked": []},
    ],
    "Dermatology": [
        {"name": "Dr. Alvarez", "slots": ["2026-08-10T13:00"], "booked": []},
    ],
    "General Practice": [
        {"name": "Dr. Osei", "slots": ["2026-08-06T16:00", "2026-08-07T09:30"], "booked": []},
        {"name": "Dr. Whitfield", "slots": ["2026-08-06T11:00", "2026-08-08T14:30"], "booked": []},
    ],
    "Neurology": [
        {"name": "Dr. Kim", "slots": ["2026-08-09T10:00"], "booked": []},
    ],
    "Psychiatry": [
        {"name": "Dr. Reyes", "slots": ["2026-08-07T11:00", "2026-08-09T16:00"], "booked": []},
    ],
}

_FALLBACK_SPECIALTY = "General Practice"

# Patients bumped by an emergency, waiting for the next opening with the
# doctor they were displaced from. FIFO per doctor.
_WAITLIST: list[dict] = []


def _resolve_specialty(specialty: str) -> str:
    return specialty if specialty in _DOCTORS else _FALLBACK_SPECIALTY


def _least_busy_with_slot(doctors: list[dict]) -> dict | None:
    """Doctor with an open slot, preferring whoever has the fewest booked
    appointments (i.e. the most free)."""
    candidates = [d for d in doctors if d["slots"]]
    if not candidates:
        return None
    return min(candidates, key=lambda d: (len(d["booked"]), min(d["slots"])))


def list_specialties() -> list[str]:
    return sorted(_DOCTORS)


def list_available_slots(specialty: str) -> list[dict]:
    """Every open (doctor, slot) pair for a specialty, for a patient to pick from."""
    specialty = _resolve_specialty(specialty)
    return [
        {"doctor": d["name"], "slot": s}
        for d in _DOCTORS[specialty]
        for s in sorted(d["slots"])
    ]


def book_appointment(
    specialty: str,
    urgency: Urgency,
    patient_name: str = "Patient",
    preferred_doctor: str | None = None,
    preferred_slot: str | None = None,
) -> BookingResult:
    specialty = _resolve_specialty(specialty)
    doctors = _DOCTORS[specialty]
    notifications: list[str] = []

    doctor = None
    slot = None

    if preferred_doctor is not None:
        doctor = next((d for d in doctors if d["name"] == preferred_doctor and d["slots"]), None)
        if doctor is not None:
            slot = preferred_slot if preferred_slot in doctor["slots"] else min(doctor["slots"])

    if doctor is None:
        doctor = _least_busy_with_slot(doctors)
        if doctor is not None:
            slot = min(doctor["slots"])

    if doctor is not None:
        doctor["slots"].remove(slot)
    elif urgency == Urgency.EMERGENCY:
        # Every doctor in this specialty is fully booked - bump the least
        # busy doctor's earliest existing appointment to make room now.
        doctor = min(doctors, key=lambda d: len(d["booked"]))
        if not doctor["booked"]:
            raise RuntimeError(f"No doctors configured for {specialty}.")
        bumped = min(doctor["booked"], key=lambda b: b["slot"])
        doctor["booked"].remove(bumped)
        slot = bumped["slot"]

        _WAITLIST.append(
            {
                "patient": bumped["patient"],
                "specialty": specialty,
                "doctor": doctor["name"],
                "urgency": bumped["urgency"],
            }
        )
        notifications.append(
            f"Message to {bumped['patient']}: an emergency case has come in and needs your "
            f"{slot} slot with {doctor['name']}. We're holding your place at the front of the "
            f"queue and will notify you the moment a new opening - ideally your original time "
            f"- comes up, including if another patient misses their appointment."
        )
        record(
            "emergency_bump",
            bumped_patient=bumped["patient"],
            doctor=doctor["name"],
            slot=slot,
            new_patient=patient_name,
        )
    else:
        raise RuntimeError(f"No available slots for {specialty} right now.")

    doctor["booked"].append({"slot": slot, "patient": patient_name, "urgency": urgency})
    appointment = Appointment(
        doctor_name=doctor["name"],
        specialty=specialty,
        slot=slot,
        urgency=urgency,
        patient_name=patient_name,
    )
    record(
        "appointment_booked",
        patient=patient_name,
        doctor=doctor["name"],
        specialty=specialty,
        slot=slot,
        urgency=urgency.value,
    )
    return BookingResult(appointment=appointment, notifications=notifications)


def mark_no_show(doctor_name: str, slot: str) -> list[str]:
    """Free up a missed appointment. If someone is waitlisted for that
    doctor, they take the freed slot immediately; otherwise it goes back
    into that doctor's open slots."""
    for doctors in _DOCTORS.values():
        for doctor in doctors:
            if doctor["name"] != doctor_name:
                continue

            before = len(doctor["booked"])
            doctor["booked"] = [b for b in doctor["booked"] if b["slot"] != slot]
            if len(doctor["booked"]) == before:
                raise ValueError(f"No booked appointment at {slot} with {doctor_name}.")

            record("no_show", doctor=doctor_name, slot=slot)

            waiting = next((w for w in _WAITLIST if w["doctor"] == doctor_name), None)
            if waiting is None:
                doctor["slots"].append(slot)
                doctor["slots"].sort()
                return []

            _WAITLIST.remove(waiting)
            doctor["booked"].append({"slot": slot, "patient": waiting["patient"], "urgency": waiting["urgency"]})
            record("waitlist_reassigned", patient=waiting["patient"], doctor=doctor_name, slot=slot)
            return [
                f"Message to {waiting['patient']}: good news - a slot opened up with "
                f"{doctor_name} at {slot} after another patient missed their appointment. "
                f"You're confirmed for that time now."
            ]

    raise ValueError(f"Unknown doctor: {doctor_name}")


def list_booked() -> list[dict]:
    """Flat view of every currently booked appointment, for the no-show demo control."""
    return [
        {"specialty": specialty, "doctor": doctor["name"], "slot": b["slot"], "patient": b["patient"]}
        for specialty, doctors in _DOCTORS.items()
        for doctor in doctors
        for b in doctor["booked"]
    ]


def list_doctors(specialty: str) -> list[dict]:
    """Read-only view of load per doctor, for display purposes."""
    specialty = _resolve_specialty(specialty)
    return [
        {"name": d["name"], "open_slots": len(d["slots"]), "booked": len(d["booked"])}
        for d in _DOCTORS[specialty]
    ]
