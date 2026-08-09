[README.md](https://github.com/user-attachments/files/30881399/README.md)
# Patient Intake & Triage Pipeline

This project is a **local-first patient intake and triage system** that takes information from different sources—typed symptoms, voice recordings, or uploaded medical documents—and turns it into a structured patient record. It then recommends the appropriate medical specialty and urgency level and, when appropriate, schedules an appointment.

The goal is to automate the routine parts of patient intake while making sure that **urgent cases are never handled entirely by an AI model**.

```text
Text / Voice / Medical Document
(ECG, X-ray, blood report, referral letter)
        │
        ▼
  extraction.py
  Extracts structured patient information
  using a local Ollama model
        │
        ▼
  triage.py
  Recommends specialty + urgency
  (Emergency / Urgent / Routine)
        │
        ▼
  safety_net.py
  Checks for predefined red-flag symptoms
  and can override the model's decision
        │
        ▼
  Clinician Review
  Emergency and urgent cases require
  human confirmation before booking
        │
        ▼
  scheduler.py
  Finds the least-busy doctor and books
  the appointment
```

## Why the Pipeline Is Designed This Way

### Local processing by default

One of the main design goals is to keep patient information on the local machine whenever possible.

Text and document processing use **Ollama** locally. The pipeline uses `qwen2.5:14b-instruct` for text-based tasks and `qwen2.5vl:32b` when it needs to understand images or scanned documents.

This means that patient information used during those steps does not need to be sent to an external AI service.

Voice input is currently the exception. Audio is sent to Google's speech-to-text service to generate a transcript, after which the rest of the processing happens locally.

### AI recommends, but it doesn't make the final emergency decision

The LLM is responsible for making a triage recommendation, but it is **not the final authority for emergency cases**.

The `safety_net.py` module performs a separate deterministic check for important red-flag symptoms. For example, it looks for presentations associated with:

* Chest pain
* Signs of a stroke
* Anaphylaxis
* Uncontrolled bleeding
* Suicidal ideation
* Other predefined emergency warning signs

If one of these patterns is detected, the system can override the model's recommendation and classify the case as **EMERGENCY**.

This gives the pipeline a second layer of protection instead of relying entirely on an LLM's judgment.

### Human review for urgent cases

The system also separates routine cases from higher-risk cases.

Routine cases can move directly to appointment scheduling. Emergency and urgent cases are stopped before booking and marked as `REVIEW_REQUIRED`.

A clinician must review and confirm these cases before the appointment is scheduled.

This creates a **human-in-the-loop workflow** rather than allowing the AI to independently make high-stakes decisions.

### PDFs are handled based on their contents

The system first checks whether a PDF contains an actual text layer.

If it does—for example, a typed referral letter or laboratory report—the pipeline extracts the text directly. This is generally more reliable for reading things such as lab values, dates, and other numerical information.

If the PDF is scanned or contains only images, the system renders the relevant pages and sends them to the local vision model instead.

This avoids using a vision model unnecessarily when the information can already be extracted directly from the document.

---

## Project Structure

| File                        | What it does                                                                         |
| --------------------------- | ------------------------------------------------------------------------------------ |
| `main.py`                   | Command-line interface for patient intake and no-show handling                       |
| `app.py`                    | Streamlit interface for interacting with the pipeline                                |
| `extraction.py`             | Converts text, voice transcripts, and medical documents into structured patient data |
| `triage.py`                 | Uses the patient information to recommend a specialty and urgency level              |
| `safety_net.py`             | Performs deterministic checks for emergency red flags                                |
| `scheduler.py`              | Handles doctor availability, bookings, waitlists, bumped appointments, and no-shows  |
| `voice.py`                  | Converts an audio file into text using Google Speech-to-Text                         |
| `ollama_client.py`          | Provides a small wrapper around Ollama for structured model responses                |
| `models.py`                 | Contains the shared Pydantic data models                                             |
| `eval.py` / `eval_cases.py` | Evaluates the pipeline against 16 manually labeled test cases                        |

## Getting Started

Install the required Python packages first:

```bash
pip install -r requirements.txt
```

Then make sure Ollama is running locally and download the two models:

```bash
ollama pull qwen2.5:14b-instruct
ollama pull qwen2.5vl:32b
ollama serve
```

## Using the Pipeline

### Command Line

You can provide symptoms directly as text:

```bash
python main.py intake --name "Jane Doe" --text "Chest pain for 2 days, pain level 7 out of 10, history of hypertension."
```

Or provide a medical document:

```bash
python main.py intake --name "Jane Doe" --file ./ecg.pdf
```

You can also provide an audio recording:

```bash
python main.py intake --name "Jane Doe" --voice ./symptoms.wav
```

To process a no-show and make the slot available to the waitlist:

```bash
python main.py no-show --doctor "Dr. Patel" --slot "2026-08-06T14:00"
```

### Streamlit Interface

The same workflow can be accessed through a simple web interface:

```bash
streamlit run app.py
```

### Evaluation

The project includes a small evaluation set containing 16 hand-labeled cases:

```bash
python eval.py
```

This provides a way to compare the pipeline's recommendations against the expected outcomes.

## Current Limitations

This is currently a **prototype rather than a production clinical system**.

The doctor directory and scheduling system in `scheduler.py` are stored in memory, so they do not represent a real hospital scheduling system or EHR. A production implementation would need persistent storage and integration with existing healthcare systems.

The safety net is also based on a predefined set of patterns. It is intended as an additional safeguard, not as a complete medical safety mechanism. A symptom could be described in a way that the current patterns do not recognize.

Voice processing also requires an external Google Speech-to-Text call, meaning that audio is the one part of the pipeline where patient data leaves the local environment.

Most importantly, the system is **not a diagnostic tool and is not intended to replace professional medical judgment**. Its purpose is to demonstrate how local AI, deterministic safety checks, and human review can be combined into a safer patient-intake workflow.
