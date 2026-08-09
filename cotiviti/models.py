from enum import Enum

from pydantic import BaseModel, Field


class Urgency(str, Enum):
    EMERGENCY = "emergency"
    URGENT = "urgent"
    ROUTINE = "routine"


class DocumentAnalysis(BaseModel):
    document_type: str = Field(
        description="Type of the uploaded document/image, e.g. ECG, X-ray, Blood Report, Referral Letter"
    )
    classification: str = Field(
        description="The specific finding or classification, e.g. 'Atrial fibrillation', "
        "'Normal sinus rhythm', 'Right lower lobe opacity', 'No acute findings'"
    )
    location: str = Field(
        description="Where the finding is located - anatomical region, ECG leads, or report "
        "section. Use 'Not applicable' if there is no meaningful location to give."
    )
    reasoning: str = Field(
        description="Detailed explanation for the reviewing clinician: why this classification "
        "was chosen, and any subtle, atypical, or easy-to-miss details in the document worth "
        "double-checking - written so a doctor could verify the call or catch what the model missed."
    )


class PatientData(BaseModel):
    symptoms: list[str] = Field(description="Symptoms mentioned or visible in the input")
    pain_level: int | None = Field(default=None, description="Pain level 0-10, if mentioned")
    duration: str | None = Field(default=None, description="How long symptoms have lasted")
    medical_history: list[str] = Field(default_factory=list)
    medications: list[str] = Field(default_factory=list)
    summary: str = Field(description="One or two sentence plain-language summary of the case")
    document_analysis: DocumentAnalysis | None = Field(
        default=None,
        description="Only fill this when the input includes an uploaded image or document "
        "(ECG, X-ray, blood report, referral letter). Leave null for plain typed/spoken symptoms.",
    )


class TriageResult(BaseModel):
    specialty: str = Field(description="Recommended medical specialty, e.g. Cardiology")
    urgency: Urgency
    reasoning: str = Field(description="Brief clinical reasoning for the recommendation")


class Appointment(BaseModel):
    doctor_name: str
    specialty: str
    slot: str
    urgency: Urgency
    patient_name: str


class BookingResult(BaseModel):
    appointment: Appointment
    notifications: list[str] = Field(
        default_factory=list,
        description="Messages generated for other patients affected by this booking (e.g. bumped for an emergency).",
    )
