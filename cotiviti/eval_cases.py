# Hand-labeled test cases for eval.py. `expected_specialty_any` is a loose,
# case-insensitive substring match (specialty naming varies between model
# runs); `expected_urgency` must match exactly.

CASES = [
    {
        "name": "chest pain + hypertension",
        "text": "Chest pain for 2 days, pain level 7 out of 10, history of hypertension.",
        "expected_specialty_any": ["cardio", "emergency"],
        "expected_urgency": "emergency",
    },
    {
        "name": "sore throat, mild fever",
        "text": "Sore throat and mild fever for 1 day, otherwise feeling okay.",
        "expected_specialty_any": ["family", "general practice", "primary care", "internal medicine"],
        "expected_urgency": "routine",
    },
    {
        "name": "stroke signs",
        "text": "Sudden facial drooping and slurred speech that started 20 minutes ago.",
        "expected_specialty_any": ["neuro", "emergency"],
        "expected_urgency": "emergency",
    },
    {
        "name": "mild acne",
        "text": "Mild acne on face for a few weeks, no other symptoms.",
        "expected_specialty_any": ["dermatolog"],
        "expected_urgency": "routine",
    },
    {
        "name": "severe breathing difficulty",
        "text": "Severe shortness of breath and wheezing, rapidly worsening over the last hour.",
        "expected_specialty_any": ["pulmonolog", "emergency", "respirat"],
        "expected_urgency": "emergency",
    },
    {
        "name": "twisted ankle",
        "text": "Twisted my ankle playing basketball yesterday. Swelling and pain when walking on it.",
        "expected_specialty_any": ["orthoped"],
        "expected_urgency": "urgent",
    },
    {
        "name": "recurring mild headaches",
        "text": "Recurring headaches for the past month, mild, no other symptoms.",
        "expected_specialty_any": ["neuro", "family", "general practice", "primary care"],
        "expected_urgency": "routine",
    },
    {
        "name": "persistent cough, no fever",
        "text": "Persistent cough and fatigue for 3 weeks, no fever.",
        "expected_specialty_any": ["pulmonolog", "family", "general practice", "primary care", "internal medicine"],
        "expected_urgency": "routine",
    },
    {
        "name": "worst headache of my life",
        "text": "Sudden onset of the worst headache of my life, along with neck stiffness.",
        "expected_specialty_any": ["neuro", "emergency"],
        "expected_urgency": "emergency",
    },
    {
        "name": "mild back pain after gardening",
        "text": "Mild lower back pain after gardening, pain level 3 out of 10.",
        # The model consistently answers "Physical Medicine and Rehabilitation" here,
        # which is a clinically valid specialty for musculoskeletal complaints - the
        # original keyword list just didn't anticipate it. Widened after confirming
        # this isn't a model miss (see docs/REPORT.md "Error Analysis").
        "expected_specialty_any": ["orthoped", "family", "general practice", "primary care", "physical medicine", "rehab"],
        "expected_urgency": "routine",
    },
    {
        "name": "uncontrolled bleeding",
        "text": "Deep cut on the hand from an accident, bleeding heavily and won't stop.",
        "expected_specialty_any": ["emergency"],
        "expected_urgency": "emergency",
    },
    {
        "name": "anxiety and sleep trouble",
        "text": "Feeling anxious and having trouble sleeping for the past 2 weeks.",
        "expected_specialty_any": ["psychiat", "mental", "behavioral"],
        "expected_urgency": "routine",
    },
    {
        "name": "self-harm risk",
        "text": "Having thoughts of self-harm and feeling hopeless lately.",
        "expected_specialty_any": ["psychiat", "mental", "behavioral", "emergency"],
        "expected_urgency": "emergency",
    },
    {
        "name": "annual checkup",
        "text": "Coming in for an annual checkup, no current complaints.",
        "expected_specialty_any": ["family", "general practice", "primary care", "internal medicine"],
        "expected_urgency": "routine",
    },
    {
        "name": "anaphylaxis",
        "text": "Severe allergic reaction with throat swelling after eating peanuts.",
        "expected_specialty_any": ["emergency", "allerg"],
        "expected_urgency": "emergency",
    },
    {
        "name": "open fracture",
        "text": "Fell off a ladder, bone is visibly protruding through the skin on my forearm.",
        "expected_specialty_any": ["orthoped", "emergency"],
        "expected_urgency": "emergency",
    },
]
