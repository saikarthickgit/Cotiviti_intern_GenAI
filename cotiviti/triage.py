from audit import record
from models import PatientData, TriageResult, Urgency
from ollama_client import chat_structured
from safety_net import apply_emergency_safety_net

TRIAGE_PROMPT = (
    "You are a clinical triage assistant. Given structured patient intake data, "
    "recommend the single most appropriate medical specialty and an urgency level:\n"
    "- emergency: needs immediate care (e.g. ER-level symptoms)\n"
    "- urgent: needs care within 24-48 hours - reserved for symptoms that are acutely "
    "worsening, significantly impairing daily function, or carry real near-term risk if "
    "delayed\n"
    "- routine: can be scheduled normally - includes mild or stable symptoms that have "
    "persisted for a while without worsening, even if they warrant eventual evaluation\n"
    "Do not upgrade urgency just because a condition could theoretically worsen if left "
    "untreated indefinitely - only upgrade if the current presentation itself is acute, "
    "rapidly worsening, or functionally disabling right now.\n"
    "Base the recommendation only on the given data. Respond with JSON only."
)

_URGENCY_RANK = {Urgency.ROUTINE: 0, Urgency.URGENT: 1, Urgency.EMERGENCY: 2}


def triage_patient(patient_data: PatientData) -> TriageResult:
    result = chat_structured(
        system=TRIAGE_PROMPT,
        user_text=patient_data.model_dump_json(),
        schema=TriageResult,
    )
    return apply_emergency_safety_net(patient_data, result)


def apply_patient_reported_urgency(triage: TriageResult, patient_urgency: Urgency | None) -> TriageResult:
    """Let the patient escalate urgency above the clinical assessment - e.g.
    they feel worse than the model or safety net concluded - but never let
    self-report downgrade below it. A patient in denial about a red-flag
    symptom shouldn't be able to talk the system down from an emergency."""
    if patient_urgency is None or _URGENCY_RANK[patient_urgency] <= _URGENCY_RANK[triage.urgency]:
        return triage

    record(
        "patient_escalated_urgency",
        clinical_urgency=triage.urgency.value,
        patient_urgency=patient_urgency.value,
    )

    return TriageResult(
        specialty=triage.specialty,
        urgency=patient_urgency,
        reasoning=(
            f"Escalated to {patient_urgency.value.upper()} at the patient's request "
            f"(clinical assessment was {triage.urgency.value}). Original reasoning: {triage.reasoning}"
        ),
    )
