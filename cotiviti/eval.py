"""Runs eval_cases.py through extraction + triage (no booking) and reports
accuracy, so prompt/model changes can be measured instead of eyeballed.

Usage: python eval.py
"""

from eval_cases import CASES
from extraction import extract_patient_data
from triage import triage_patient


def run_eval() -> list[dict]:
    """Run every hand-labeled case through extraction + triage and return
    per-case results. Shared by the CLI report below and the live
    evaluation panel in the Streamlit admin view."""
    results = []
    for case in CASES:
        patient_data = extract_patient_data(text=case["text"])
        triage = triage_patient(patient_data)

        urgency_ok = triage.urgency.value == case["expected_urgency"]
        specialty_ok = any(kw in triage.specialty.lower() for kw in case["expected_specialty_any"])

        results.append(
            {
                "name": case["name"],
                "pass": urgency_ok and specialty_ok,
                "urgency_ok": urgency_ok,
                "specialty_ok": specialty_ok,
                "expected_urgency": case["expected_urgency"],
                "got_urgency": triage.urgency.value,
                "expected_specialty": "/".join(case["expected_specialty_any"]),
                "got_specialty": triage.specialty,
                "reasoning": triage.reasoning,
            }
        )
    return results


def main() -> None:
    results = run_eval()

    for r in results:
        status = "PASS" if r["pass"] else "FAIL"
        print(f"[{status}] {r['name']}")
        print(f"  expected: urgency={r['expected_urgency']!r}, specialty~={r['expected_specialty']}")
        print(f"  got:      urgency={r['got_urgency']!r}, specialty={r['got_specialty']!r}")
        if not r["pass"]:
            print(f"  reasoning: {r['reasoning']}")
        print()

    total = len(results)
    urgency_correct = sum(r["urgency_ok"] for r in results)
    specialty_correct = sum(r["specialty_ok"] for r in results)
    print("=" * 50)
    print(f"Urgency accuracy:   {urgency_correct}/{total} ({urgency_correct / total:.0%})")
    print(f"Specialty accuracy: {specialty_correct}/{total} ({specialty_correct / total:.0%})")


if __name__ == "__main__":
    main()
