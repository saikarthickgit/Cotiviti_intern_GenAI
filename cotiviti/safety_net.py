import re

from audit import record
from models import PatientData, TriageResult, Urgency

# Deterministic red-flag patterns that force urgency to EMERGENCY regardless
# of what the model concluded. This is a safety net, not a diagnosis tool -
# it exists because urgency for these presentations should never depend
# entirely on an LLM's judgment call.
_RED_FLAGS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"chest pain|chest pressure|chest tightness", re.I), "chest pain/pressure"),
    (re.compile(r"shortness of breath|difficulty breathing|can'?t breathe|struggling to breathe", re.I), "breathing difficulty"),
    (re.compile(r"facial droop|slurred speech|sudden numbness|sudden weakness|one side of (my|the) (face|body)", re.I), "possible stroke signs"),
    (re.compile(r"worst headache of (my|his|her|their) life|sudden severe headache|thunderclap headache", re.I), "sudden severe headache"),
    (re.compile(r"uncontrolled bleeding|severe bleeding|won'?t stop bleeding|coughing up blood|vomiting blood", re.I), "severe/uncontrolled bleeding"),
    (re.compile(r"anaphylaxis|throat (is )?closing|throat swelling|severe allergic reaction", re.I), "possible anaphylaxis"),
    (re.compile(r"loss of consciousness|passed out|fainted|unresponsive", re.I), "loss of consciousness"),
    (re.compile(r"seizure|convulsion", re.I), "seizure"),
    (re.compile(r"suicidal|self[- ]harm|want to (die|kill myself)|thoughts of harming (myself|others)", re.I), "suicidal/self-harm risk"),
    (re.compile(r"bone (is |was )?(protruding|sticking out|visible)|open fracture|compound fracture", re.I), "possible open/compound fracture"),
]


def apply_emergency_safety_net(patient_data: PatientData, triage: TriageResult) -> TriageResult:
    """Force urgency to EMERGENCY if a known red-flag presentation is
    present in the extracted data, overriding the model's own urgency call."""
    haystack = " ".join(
        [
            *patient_data.symptoms,
            patient_data.summary,
            patient_data.duration or "",
        ]
    ).lower()

    matched = [label for pattern, label in _RED_FLAGS if pattern.search(haystack)]
    if not matched or triage.urgency == Urgency.EMERGENCY:
        return triage

    record(
        "safety_net_override",
        matched=matched,
        model_urgency=triage.urgency.value,
        summary=patient_data.summary,
    )

    return TriageResult(
        specialty=triage.specialty,
        urgency=Urgency.EMERGENCY,
        reasoning=(
            f"Safety-net override: detected {', '.join(matched)}, which is treated as an "
            f"emergency regardless of model assessment. Original model reasoning: "
            f"{triage.reasoning}"
        ),
    )
