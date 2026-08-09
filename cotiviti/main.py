import argparse

import audit
from extraction import extract_patient_data
from scheduler import book_appointment, mark_no_show
from triage import triage_patient
from voice import transcribe

# Urgencies that must not be auto-booked - a clinician has to confirm first.
REVIEW_REQUIRED = {"emergency", "urgent"}


def run_intake(*, name: str, text: str | None = None, voice: str | None = None, file: str | None = None) -> None:
    if voice:
        text = transcribe(voice)
        print(f"Transcribed: {text}")

    patient_data = extract_patient_data(text=text, file_path=file)
    print("\nExtracted patient data:")
    print(patient_data.model_dump_json(indent=2))

    if patient_data.document_analysis is not None:
        analysis = patient_data.document_analysis
        print("\n--- Document analysis (for clinician review) ---")
        print(f"Type:           {analysis.document_type}")
        print(f"Classification: {analysis.classification}")
        print(f"Location:       {analysis.location}")
        print(f"Reasoning:      {analysis.reasoning}")
        print("--------------------------------------------------")

    triage = triage_patient(patient_data)
    print("\nTriage result:")
    print(triage.model_dump_json(indent=2))

    if triage.urgency.value in REVIEW_REQUIRED:
        print(f"\nThis case is flagged {triage.urgency.value.upper()} and requires clinician review.")
        confirm = input("Confirm booking? [y/N]: ").strip().lower()
        if confirm != "y":
            print("No appointment booked.")
            return
        audit.record(
            "clinician_confirmed_booking", urgency=triage.urgency.value, specialty=triage.specialty, patient=name
        )

    result = book_appointment(triage.specialty, triage.urgency, patient_name=name)
    print("\nBooked appointment:")
    print(result.appointment.model_dump_json(indent=2))

    for note in result.notifications:
        print(f"\n[Notification sent] {note}")


def run_no_show(*, doctor: str, slot: str) -> None:
    notifications = mark_no_show(doctor, slot)
    print(f"Marked {slot} with {doctor} as a no-show; slot freed.")
    for note in notifications:
        print(f"\n[Notification sent] {note}")
    if not notifications:
        print("No one was waitlisted for this doctor - slot returned to open availability.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Patient intake and triage pipeline.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    intake = subparsers.add_parser("intake", help="Run the intake -> triage -> booking pipeline")
    intake.add_argument("--name", default="Patient", help="Patient name (used for notifications)")
    group = intake.add_mutually_exclusive_group(required=True)
    group.add_argument("--text", help="Patient-described symptoms as text (required, unless --voice is used)")
    group.add_argument("--voice", help="Path to an audio file of the patient describing symptoms (required, unless --text is used)")
    intake.add_argument(
        "--file", help="Optional path to an uploaded ECG, X-ray, blood report, or referral letter to attach"
    )

    no_show = subparsers.add_parser("no-show", help="Simulate a missed appointment and reassign the freed slot")
    no_show.add_argument("--doctor", required=True, help="Doctor name, e.g. 'Dr. Patel'")
    no_show.add_argument("--slot", required=True, help="Appointment slot, e.g. '2026-08-06T14:00'")

    args = parser.parse_args()

    if args.command == "intake":
        run_intake(name=args.name, text=args.text, voice=args.voice, file=args.file)
    else:
        run_no_show(doctor=args.doctor, slot=args.slot)


if __name__ == "__main__":
    main()
