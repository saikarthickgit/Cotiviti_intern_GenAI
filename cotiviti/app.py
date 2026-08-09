import tempfile
from pathlib import Path

import streamlit as st

import audit
from eval import run_eval
from extraction import extract_patient_data
from hospital import lookup_member
from insurance import check_coverage, known_providers
from scheduler import book_appointment, list_available_slots, list_booked, list_specialties, mark_no_show
from models import TriageResult, Urgency
from triage import apply_patient_reported_urgency, triage_patient
from voice import transcribe

st.set_page_config(page_title="Patient Intake", page_icon="\U0001FA7A", layout="centered")

st.markdown(
    """
    <style>
    .stApp {
        background: linear-gradient(160deg, #eef4fb 0%, #f7f5ef 45%, #eef6f1 100%);
    }
    [data-testid="stHeader"] {
        background: rgba(0, 0, 0, 0);
    }
    div[data-testid="stVerticalBlockBorderWrapper"] > div {
        border-radius: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

URGENCY_BANNER = {
    "emergency": st.error,
    "urgent": st.warning,
    "routine": st.success,
}

# Urgencies that must not be auto-booked - a clinician has to confirm first.
REVIEW_REQUIRED = {"emergency", "urgent"}


def save_upload(uploaded_file) -> str:
    suffix = Path(uploaded_file.name).suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(uploaded_file.getvalue())
        return tmp.name


st.title("🩺 Patient Intake")
st.divider()

st.subheader("Patient details")
with st.container(border=True):
    col1, col2 = st.columns(2)
    with col1:
        patient_name = st.text_input("Full name", value="", placeholder="Jane Doe")
        age = st.number_input("Age", min_value=0, max_value=120, value=None, placeholder="e.g. 42")
        gender = st.selectbox("Gender", ["", "Female", "Male", "Non-binary", "Prefer not to say"])
    with col2:
        phone = st.text_input("Phone number", placeholder="(555) 123-4567")
        email = st.text_input("Email", placeholder="jane@example.com")

    is_member = st.checkbox("I'm already a patient at this hospital")
    member_record = None
    if is_member:
        member_record = lookup_member(patient_name) if patient_name.strip() else None
        if not patient_name.strip():
            st.caption("Enter your name above to look up your record.")
        elif member_record:
            st.success(
                f"Welcome back — member ID **{member_record['member_id']}**. "
                f"Your usual doctor is **{member_record['preferred_doctor']}** ({member_record['specialty']})."
            )
        else:
            st.caption("No record found under that name — you'll be treated as a new patient.")

    st.markdown("**Insurance**")
    col1, col2 = st.columns(2)
    with col1:
        insurance_provider = st.selectbox("Insurance provider", [""] + known_providers())
    with col2:
        policy_number = st.text_input("Policy number", placeholder="e.g. AH-88213")

_COMMON_COMPLAINTS = [
    "Leg fracture",
    "Hand fracture",
    "Ligament tear (e.g. ACL)",
    "Sprained ankle",
    "Wrist sprain",
    "Shoulder dislocation",
    "Broken finger",
    "Muscle strain",
    "Concussion",
]

# Text or voice is required - it's how the patient actually describes what's
# wrong. A document/image alone isn't enough to triage on.
input_mode = st.radio("Describe symptoms via", ["Text", "Voice"], horizontal=True)

_PATIENT_URGENCY_OPTIONS = {
    "Let the clinical assessment decide (recommended)": None,
    "Routine — I can wait for a normal appointment": Urgency.ROUTINE,
    "Urgent — I'd like to be seen within a day or two": Urgency.URGENT,
    "Emergency — I think this needs immediate attention": Urgency.EMERGENCY,
}
patient_urgency_choice = st.selectbox(
    "How urgent do you feel this is?",
    list(_PATIENT_URGENCY_OPTIONS),
    help="You can flag this as more urgent than the clinical assessment concludes. "
    "It can't be used to downgrade a case the system or safety checks flag as more serious.",
)
patient_urgency = _PATIENT_URGENCY_OPTIONS[patient_urgency_choice]

text_input = None
voice_file_path = None

with st.container(border=True):
    common_complaints = st.multiselect(
        "Common complaints (optional — adds to your description)",
        _COMMON_COMPLAINTS,
    )

    if input_mode == "Text":
        text_input = st.text_area(
            "Describe symptoms",
            placeholder="e.g. Chest pain for 2 days, pain level 7 out of 10, history of hypertension...",
            height=140,
        )
    else:
        audio = st.audio_input("Record symptoms")
        if audio is not None:
            voice_file_path = save_upload(audio)

st.markdown("**Attach a document (optional)**")
doc_file_path = None
doc = st.file_uploader(
    "ECG / X-ray / Blood report / Referral letter — supplements your text or voice description",
    type=["pdf", "png", "jpg", "jpeg", "webp"],
)
if doc is not None:
    doc_file_path = save_upload(doc)
    if doc.type.startswith("image/"):
        st.image(doc, width=300)

submit = st.button(
    "Run intake",
    type="primary",
    width='stretch',
    disabled=not (text_input or voice_file_path),
    help="A text description or a voice recording is required — the document above is optional and supplementary.",
)

if submit:
    with st.status("Processing intake...", expanded=True) as status:
        if input_mode == "Voice" and voice_file_path:
            st.write("Transcribing voice input...")
            text_input = transcribe(voice_file_path)
            st.write(f"**Transcript:** {text_input}")

        if common_complaints:
            extra = "; ".join(common_complaints)
            text_input = f"{(text_input or '').strip()} Also reporting: {extra}.".strip()

        # Age is clinical context, not a symptom - fold it in so triage can
        # weigh it (e.g. a fever reads differently for an infant vs an adult).
        if age:
            text_input = f"Patient age: {int(age)}. {(text_input or '').strip()}".strip()

        st.write("Extracting patient data...")
        try:
            patient_data = extract_patient_data(text=text_input, file_path=doc_file_path)
        except Exception as e:
            status.update(label="Extraction failed", state="error", expanded=True)
            st.error(
                f"Couldn't reach the local model ({e}). Make sure `ollama serve` is running "
                "with both models pulled, then try again."
            )
            st.stop()

        status.update(label="Extraction complete", state="complete", expanded=False)

    # A fresh intake resets any pending/previous triage & booking - triage
    # runs below, either immediately or after a clarification step.
    st.session_state["patient_name"] = patient_name.strip() or "Patient"
    st.session_state["patient_data"] = patient_data
    st.session_state["triage"] = None
    st.session_state["booking"] = None
    st.session_state["insurance_provider"] = insurance_provider
    st.session_state["policy_number"] = policy_number
    st.session_state["contact"] = ", ".join(c for c in [phone.strip(), email.strip()] if c)
    st.session_state["member_record"] = member_record
    st.session_state["patient_urgency"] = patient_urgency
    st.session_state.pop("self_pay_ack", None)

# Rather than triaging on whatever the model happened to extract, ask for
# pain level / duration if they're missing - both feed urgency directly, so
# guessing (or silently leaving them null) is worse than a quick follow-up.
if st.session_state.get("patient_data") is not None and st.session_state.get("triage") is None:
    pending_data = st.session_state["patient_data"]
    missing_pain = pending_data.pain_level is None
    missing_duration = not pending_data.duration

    if missing_pain or missing_duration:
        st.subheader("A couple more details")
        st.caption(
            "Your description didn't mention these, and they factor into urgency - "
            "filling them in helps pin down the recommendation more precisely."
        )
        with st.container(border=True):
            pain_level_input = st.slider("Pain level (0–10)", 0, 10, 5) if missing_pain else pending_data.pain_level
            duration_input = (
                st.text_input("How long has this been going on?", placeholder="e.g. 2 days")
                if missing_duration
                else pending_data.duration
            )
            if st.button("Continue to triage", type="primary"):
                pending_data.pain_level = pain_level_input
                pending_data.duration = duration_input or None
                st.session_state["patient_data"] = pending_data
                try:
                    with st.spinner("Running clinical triage..."):
                        triage = triage_patient(pending_data)
                        triage = apply_patient_reported_urgency(triage, st.session_state.get("patient_urgency"))
                except Exception as e:
                    st.error(f"Couldn't reach the local model ({e}). Make sure `ollama serve` is running.")
                    st.stop()
                st.session_state["triage"] = triage
                st.rerun()
    else:
        try:
            with st.spinner("Running clinical triage..."):
                triage = triage_patient(pending_data)
                triage = apply_patient_reported_urgency(triage, st.session_state.get("patient_urgency"))
        except Exception as e:
            st.error(f"Couldn't reach the local model ({e}). Make sure `ollama serve` is running.")
            st.stop()
        st.session_state["triage"] = triage
        st.rerun()

if st.session_state.get("triage") is not None:
    patient_data = st.session_state["patient_data"]
    triage = st.session_state["triage"]

    st.subheader("Extracted data")
    with st.container(border=True):
        st.write(patient_data.summary)
        col1, col2, col3 = st.columns(3)
        col1.metric("Pain level", patient_data.pain_level if patient_data.pain_level is not None else "—")
        col2.metric("Duration", patient_data.duration or "—")
        col3.metric("Symptoms", len(patient_data.symptoms))

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Symptoms**")
            st.write(", ".join(patient_data.symptoms) or "—")
            st.markdown("**Medications**")
            st.write(", ".join(patient_data.medications) or "—")
        with col2:
            st.markdown("**Medical history**")
            st.write(", ".join(patient_data.medical_history) or "—")

    if patient_data.document_analysis is not None:
        analysis = patient_data.document_analysis
        st.subheader("Document analysis")
        st.caption("AI reading of the uploaded document - for clinician review, not a diagnosis.")
        with st.container(border=True):
            col1, col2 = st.columns(2)
            col1.metric("Document type", analysis.document_type)
            col2.metric("Classification", analysis.classification)
            st.markdown(f"**Location:** {analysis.location}")
            st.markdown("**Why the model classified it this way:**")
            st.write(analysis.reasoning)

    st.subheader("Triage")
    with st.container(border=True):
        if triage.reasoning.startswith("Safety-net override:"):
            st.error("🛡️ Deterministic safety net overrode the model's urgency call for this case.")
        elif triage.reasoning.startswith("Escalated to"):
            st.info("⬆️ Urgency was escalated at the patient's request.")

        col1, col2 = st.columns(2)
        col1.metric("Recommended specialty", triage.specialty)
        col2.metric("Urgency", triage.urgency.value.upper())
        URGENCY_BANNER.get(triage.urgency.value, st.info)(triage.reasoning)

        with st.expander("🩺 Clinician override"):
            st.caption(
                "A clinician can correct the AI's specialty or urgency call outright - unlike "
                "the patient's self-report above, this isn't restricted to escalation only."
            )
            specialties = list_specialties()
            override_specialty = st.selectbox(
                "Specialty", specialties, index=specialties.index(triage.specialty) if triage.specialty in specialties else 0
            )
            urgency_values = [u.value for u in Urgency]
            override_urgency = st.selectbox(
                "Urgency", urgency_values, index=urgency_values.index(triage.urgency.value)
            )
            if st.button("Apply override"):
                if override_specialty != triage.specialty or override_urgency != triage.urgency.value:
                    audit.record(
                        "clinician_overrode_triage",
                        original_specialty=triage.specialty,
                        original_urgency=triage.urgency.value,
                        new_specialty=override_specialty,
                        new_urgency=override_urgency,
                        patient=st.session_state["patient_name"],
                    )
                    st.session_state["triage"] = TriageResult(
                        specialty=override_specialty,
                        urgency=Urgency(override_urgency),
                        reasoning=(
                            f"Clinician override: changed from {triage.specialty}/{triage.urgency.value} "
                            f"to {override_specialty}/{override_urgency}. Original reasoning: {triage.reasoning}"
                        ),
                    )
                    st.session_state["booking"] = None
                    st.rerun()

    st.subheader("Appointment")
    with st.container(border=True):
        booking = st.session_state.get("booking")
        if booking is not None:
            appointment = booking.appointment
            st.success(
                f"Booked with **{appointment.doctor_name}** ({appointment.specialty}) "
                f"at **{appointment.slot}** for **{appointment.patient_name}**"
            )
            contact = st.session_state.get("contact")
            if contact:
                st.caption(f"Confirmation will be sent to: {contact}")
            for note in booking.notifications:
                st.info(f"📩 {note}")
        else:
            is_emergency = triage.urgency.value == "emergency"

            if triage.urgency.value in REVIEW_REQUIRED:
                st.warning(
                    f"This case is flagged **{triage.urgency.value.upper()}** and requires "
                    "clinician review before an appointment is scheduled."
                )

            # Insurance coverage is checked before booking - but never gates
            # emergency care, since a plan can't lawfully deny that.
            cleared_insurance = True
            if not is_emergency:
                provider = st.session_state.get("insurance_provider") or ""
                if not provider:
                    st.warning("No insurance provider on file — this will be booked as self-pay.")
                else:
                    policy = st.session_state.get("policy_number") or "—"
                    covered = check_coverage(provider, triage.specialty)
                    if covered:
                        st.success(f"✅ {provider} (policy {policy}) covers {triage.specialty} — no action needed.")
                    else:
                        st.error(
                            f"⚠️ {provider} does not appear to cover **{triage.specialty}**, or "
                            "the plan isn't recognized."
                        )
                        cleared_insurance = st.checkbox(
                            "I understand this may not be covered and want to proceed as self-pay",
                            key="self_pay_ack",
                        )

            if cleared_insurance:
                slots = list_available_slots(triage.specialty)
                member_record = st.session_state.get("member_record")
                preferred_doctor = (
                    member_record["preferred_doctor"]
                    if member_record and member_record["specialty"] == triage.specialty
                    else None
                )

                if slots:
                    options = {f"{s['doctor']} — {s['slot']}": s for s in slots}
                    keys = list(options)
                    default_idx = 0
                    if preferred_doctor:
                        for i, key in enumerate(keys):
                            if options[key]["doctor"] == preferred_doctor:
                                default_idx = i
                                break
                        st.caption(f"Defaulted to your usual doctor, {preferred_doctor}, where available.")

                    choice = st.selectbox("Choose doctor & time", keys, index=default_idx)
                    picked = options[choice]

                    button_label = (
                        "Confirm and book appointment"
                        if triage.urgency.value in REVIEW_REQUIRED
                        else "Book appointment"
                    )
                    if st.button(button_label, type="primary"):
                        if triage.urgency.value in REVIEW_REQUIRED:
                            audit.record(
                                "clinician_confirmed_booking",
                                urgency=triage.urgency.value,
                                specialty=triage.specialty,
                                patient=st.session_state["patient_name"],
                            )
                        st.session_state["booking"] = book_appointment(
                            triage.specialty,
                            triage.urgency,
                            patient_name=st.session_state["patient_name"],
                            preferred_doctor=picked["doctor"],
                            preferred_slot=picked["slot"],
                        )
                        st.rerun()
                elif is_emergency:
                    st.error("Every doctor in this specialty is fully booked.")
                    if st.button("Force book — bump earliest appointment", type="primary"):
                        audit.record(
                            "clinician_confirmed_booking",
                            urgency=triage.urgency.value,
                            specialty=triage.specialty,
                            patient=st.session_state["patient_name"],
                            note="forced booking via emergency bump",
                        )
                        st.session_state["booking"] = book_appointment(
                            triage.specialty, triage.urgency, patient_name=st.session_state["patient_name"]
                        )
                        st.rerun()
                else:
                    st.error(
                        f"No available slots for {triage.specialty} right now. "
                        "Please contact the hospital directly."
                    )

with st.expander("⚙️ Admin / demo tools"):
    st.caption("Booking picks whichever doctor/slot the patient chooses. If every doctor in a "
               "specialty is full and the case is an emergency, the earliest existing appointment "
               "is bumped and that patient is notified and waitlisted.")
    st.markdown("**Simulate a no-show**")
    booked = list_booked()
    if not booked:
        st.caption("No appointments booked yet.")
    else:
        options = {
            f"{b['patient']} — {b['doctor']} ({b['specialty']}) at {b['slot']}": b
            for b in booked
        }
        choice = st.selectbox("Booked appointment", list(options))
        if st.button("Mark as no-show", width='stretch'):
            picked = options[choice]
            notes = mark_no_show(picked["doctor"], picked["slot"])
            st.session_state["no_show_notifications"] = notes or [
                "Slot freed - no one was waitlisted for this doctor."
            ]
            st.rerun()

    if "no_show_notifications" in st.session_state:
        for note in st.session_state.pop("no_show_notifications"):
            st.success(note)

    st.divider()
    st.markdown("**Audit trail**")
    st.caption(
        "Every safety-net override, patient urgency escalation, clinician booking "
        "confirmation, emergency bump, and no-show reassignment, newest first."
    )
    events = audit.all_events()
    if not events:
        st.caption("No events logged yet.")
    else:
        st.dataframe(events, width='stretch', hide_index=True)

    st.divider()
    st.markdown("**Accuracy evaluation**")
    st.caption("Runs all 15 hand-labeled cases from eval_cases.py through extraction + triage live.")
    if st.button("Run accuracy evaluation"):
        try:
            with st.spinner("Running 15 cases through the local model..."):
                st.session_state["eval_results"] = run_eval()
        except Exception as e:
            st.error(f"Evaluation failed ({e}). Make sure `ollama serve` is running.")

    results = st.session_state.get("eval_results")
    if results:
        total = len(results)
        col1, col2, col3 = st.columns(3)
        col1.metric("Urgency accuracy", f"{sum(r['urgency_ok'] for r in results)}/{total}")
        col2.metric("Specialty accuracy", f"{sum(r['specialty_ok'] for r in results)}/{total}")
        col3.metric("Overall pass", f"{sum(r['pass'] for r in results)}/{total}")
        st.dataframe(
            [
                {
                    "case": r["name"],
                    "pass": "✅" if r["pass"] else "❌",
                    "expected_urgency": r["expected_urgency"],
                    "got_urgency": r["got_urgency"],
                    "got_specialty": r["got_specialty"],
                }
                for r in results
            ],
            width='stretch',
            hide_index=True,
        )
