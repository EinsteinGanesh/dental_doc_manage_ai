from typing import Literal, Optional
from pydantic import BaseModel, Field


class VoiceIntakeExtraction(BaseModel):
    """Structured clinical intake extracted from Tamil/Tanglish nurse voice notes."""

    patient_name: Optional[str] = Field(
        default=None,
        description="Patient full name in English transliteration (e.g., 'Ramesh').",
    )
    phone: Optional[str] = Field(
        default=None,
        description="10-digit Indian mobile number or E.164 (+91...) if spoken.",
    )
    age: Optional[int] = Field(
        default=None,
        ge=0,
        le=130,
        description="Patient age in years.",
    )
    symptoms: list[str] = Field(
        default_factory=list,
        description="Dental symptoms in concise English (e.g., 'toothache', 'gum swelling', 'bleeding').",
    )
    medical_conditions: list[str] = Field(
        default_factory=list,
        description=(
            "Normalized canonical conditions: 'diabetes', 'hypertension', "
            "'bleeding_disorder', 'asthma', 'heart_disease', 'pregnancy', 'thyroid'."
        ),
    )
    allergies: list[str] = Field(
        default_factory=list,
        description=(
            "Normalized canonical drug/material allergies: 'penicillin', 'amoxicillin', "
            "'sulfa', 'nsaid', 'lidocaine', 'latex'. Use ['none'] ONLY if nurse explicitly states no allergies."
        ),
    )
    allergy_status_mentioned: bool = Field(
        default=False,
        description="True if the nurse explicitly stated allergies OR explicitly stated no allergies.",
    )
    prescribed_medicines: list[str] = Field(
        default_factory=list,
        description="Any medicines mentioned (normalized lowercase generic/brand, e.g., 'amoxicillin', 'ibuprofen').",
    )
    appointment_datetime: Optional[str] = Field(
        default=None,
        description="ISO 8601 datetime with +05:30 offset (e.g., '2026-12-09T11:00:00+05:30').",
    )
    clarification_needed_ta: Optional[str] = Field(
        default=None,
        description="Short, polite Tamil question if critical info (like phone or allergies) is missing.",
    )


class SafetyAlert(BaseModel):
    drug_name: str
    conflict_type: Literal["allergy", "condition"]
    conflict_target: str
    severity: Literal["warning", "critical"]
    alert_message_en: str
    alert_message_ta: str
    safe_alternative: Optional[str] = None


class WhatsAppButton(BaseModel):
    id: str
    title: str


class IntakePipelineResult(BaseModel):
    intake_log_id: Optional[str] = None
    raw_transcript: str
    detected_language: str
    extraction: VoiceIntakeExtraction
    missing_fields: list[str]
    slot_conflict: bool = False
    safety_alerts: list[SafetyAlert] = Field(default_factory=list)
    requires_clarification: bool
    whatsapp_reply_ta: str
    whatsapp_buttons: list[WhatsAppButton] = Field(default_factory=list)


class ConfirmIntakeRequest(BaseModel):
    intake_log_id: str
    doctor_id: str


class ConfirmIntakeResponse(BaseModel):
    status: str
    patient_id: str
    appointment_id: str
    intake_log_id: str


AppointmentStatus = Literal[
    "scheduled",
    "checked_in",
    "in_chair",
    "billing",
    "checked_out",
    "cancelled",
    "no_show",
]


class UpdateAppointmentStatusRequest(BaseModel):
    status: AppointmentStatus


class DrugSafetyCheckRequest(BaseModel):
    patient_id: str
    drug_name: str


class PrescriptionItemInput(BaseModel):
    drug_name: str
    dosage: str = "500mg"
    frequency: str = "1-0-1"
    duration_days: int = 5
    override_reason: Optional[str] = None


PaymentMethod = Literal["cash", "upi", "card", "mixed", "pending"]


class SaveClinicalVisitRequest(BaseModel):
    appointment_id: str
    diagnosis: str = ""
    procedures_performed: list[str] = Field(default_factory=list)
    clinical_notes: str = ""
    prescriptions: list[PrescriptionItemInput] = Field(default_factory=list)
    total_amount: float = Field(default=0, ge=0)
    paid_amount: float = Field(default=0, ge=0)
    payment_method: PaymentMethod = "pending"


class CreateMedicineRequest(BaseModel):
    medicine_name: str
    category: str = "antibiotic"
    unit: str = "tablets"
    current_stock: int = Field(default=0, ge=0)
    reorder_level: int = Field(default=20, ge=0)


class AdjustStockRequest(BaseModel):
    delta: int
    reorder_level: Optional[int] = Field(default=None, ge=0)


WhatsAppIntentType = Literal[
    "book_appointment",
    "record_payment",
    "record_expense",
    "stock_received",
    "medicine_given",
    "doctor_appointments",
    "doctor_sales",
    "doctor_summary",
]


class PaymentEntry(BaseModel):
    patient_name: Optional[str] = None
    phone: Optional[str] = None
    amount_received: float = Field(..., ge=0)
    payment_method: Optional[PaymentMethod] = None


class WhatsAppIntentExtraction(BaseModel):
    """Unified structured extraction for all Tamil/Tanglish WhatsApp nurse & doctor messages."""

    intent: WhatsAppIntentType = Field(
        description=(
            "Primary intent: 'book_appointment' (add patient / book slot), "
            "'record_payment' (amount received from patient), "
            "'stock_received' (medicine stock arrived from supplier), "
            "'medicine_given' (medicine dispensed to patient), "
            "'doctor_appointments' (doctor asking for today's appointments), "
            "'doctor_sales' (doctor asking for total sales/collection), "
            "'doctor_summary' (doctor asking for full clinic report)."
        )
    )
    # Patient & appointment fields
    patient_name: Optional[str] = None
    phone: Optional[str] = None
    age: Optional[int] = Field(default=None, ge=0, le=130)
    symptoms: list[str] = Field(default_factory=list)
    medical_conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    allergy_status_mentioned: bool = False
    prescribed_medicines: list[str] = Field(default_factory=list)
    appointment_datetime: Optional[str] = None
    clarification_needed_ta: Optional[str] = None

    # Payment fields
    amount_received: Optional[float] = Field(default=None, ge=0)
    payment_method: Optional[PaymentMethod] = None
    payments: list[PaymentEntry] = Field(
        default_factory=list,
        description="List of individual payments when multiple patients' fees are mentioned in one message.",
    )

    # Inventory fields
    medicine_name: Optional[str] = None
    quantity: Optional[int] = Field(default=None, ge=1)

    # Expense fields
    expense_category: Optional[
        Literal[
            "hospital_rent",
            "electricity",
            "dental_lab",
            "nurse_salary",
            "medicine_purchase",
            "equipment_maintenance",
            "other",
        ]
    ] = None
    expense_amount: Optional[float] = Field(default=None, ge=0)
    expense_payment_mode: Optional[Literal["Cash", "UPI", "Bank Transfer", "Card"]] = None
    expense_description: Optional[str] = None


class WhatsAppSimulateRequest(BaseModel):
    transcript: str
    sender_phone: str = "+919876500001"
    sender_role: Literal["nurse", "doctor"] = "nurse"
    doctor_id: Optional[str] = None


class WhatsAppButtonSimulateRequest(BaseModel):
    button_id: str
    sender_phone: str = "+919876500001"


class CreateSupplierRequest(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    notes: Optional[str] = None


class LinkSupplierRequest(BaseModel):
    supplier_id: Optional[str] = None


ReminderType = Literal["24h_before", "2h_before", "6_month_recall"]


class CreateFollowUpPlanRequest(BaseModel):
    patient_id: str
    appointment_id: str
    treatment_type: str = "Root Canal"
    total_sittings: int = Field(default=3, ge=1, le=24)
    completed_sittings: int = Field(default=1, ge=0)
    next_visit_datetime: Optional[str] = None
    reminder_types: list[ReminderType] = Field(default_factory=lambda: ["24h_before", "2h_before"])


class RecordPatientTreatmentRequest(BaseModel):
    treatment_name: str
    appointment_id: Optional[str] = None
    clinical_notes: str = ""
    total_sittings: Optional[int] = Field(default=None, ge=1, le=24)
    next_sitting_days: Optional[int] = Field(default=None, ge=1, le=365)
    send_whatsapp_now: bool = True


LabOrderStatus = Literal["sent_to_lab", "received", "fitted"]


class CreateDentalLabRequest(BaseModel):
    name: str
    whatsapp_number: str


class CreateLabOrderRequest(BaseModel):
    patient_id: str
    lab_id: Optional[str] = None
    item_type: str = "Crown"
    lab_name: str
    lab_whatsapp: Optional[str] = None
    expected_date: str  # YYYY-MM-DD
    sent_date: Optional[str] = None


class UpdateLabOrderStatusRequest(BaseModel):
    status: LabOrderStatus


class PublicBookRequest(BaseModel):
    patient_name: str
    phone: str
    age: Optional[int] = Field(default=None, ge=0, le=130)
    start_iso: str
    symptoms: Optional[str] = None
    allergies: Optional[str] = None


class CreateBlockedSlotRequest(BaseModel):
    start_time: str
    end_time: str
    reason: Optional[str] = None


ExpenseCategory = Literal[
    "hospital_rent",
    "electricity",
    "dental_lab",
    "nurse_salary",
    "medicine_purchase",
    "equipment_maintenance",
    "other",
]
ExpensePaymentMode = Literal["Cash", "UPI", "Bank Transfer", "Card"]


class CreateExpenseRequest(BaseModel):
    expense_date: Optional[str] = None  # YYYY-MM-DD
    category: ExpenseCategory = "other"
    description: str = ""
    amount: float = Field(..., gt=0)
    payment_mode: ExpensePaymentMode = "UPI"
    vendor_name: Optional[str] = None
