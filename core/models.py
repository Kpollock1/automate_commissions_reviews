"""
Data models for the commission review pipeline.

These dataclasses define the shape of data flowing through each stage:
  Excel → CRM → Application → Carrier → Comparison
"""

from dataclasses import dataclass, field
from typing import Optional, List
from enum import Enum


class ReviewStatus(Enum):
    """Status of a single policy review."""
    QUEUED = "queued"
    EXTRACTING_CRM = "extracting_crm"
    DOWNLOADING_APP = "downloading_app"
    PARSING_APP = "parsing_app"
    SCRAPING_CARRIER = "scraping_carrier"
    COMPARING = "comparing"
    CLEAN = "clean"
    DISCREPANCY = "discrepancy"
    ERROR = "error"


class DiscrepancyLevel(Enum):
    """Severity of a discrepancy."""
    INFO = "info"          # Minor formatting difference
    WARNING = "warning"    # Worth reviewing but possibly OK
    CRITICAL = "critical"  # Definite mismatch requiring action


@dataclass
class CommissionRow:
    """A single row from the commission Excel workbook."""
    agent_name: str
    policy_number: str
    premium: Optional[float] = None
    carrier: Optional[str] = None
    insured_name: Optional[str] = None
    # Additional fields as they appear in the workbook
    raw_row: dict = field(default_factory=dict)


@dataclass
class CRMPolicyRow:
    """A single policy row from the CRM Policies tab."""
    effective_date: Optional[str] = None
    expiration_date: Optional[str] = None
    line_of_business: Optional[str] = None
    policy_number: Optional[str] = None
    carrier: Optional[str] = None
    premium: Optional[str] = None
    payment_plan: Optional[str] = None
    status: Optional[str] = None
    agent_csr: Optional[str] = None


@dataclass
class CRMData:
    """Data scraped from the CRM for a given policy."""
    # --- Basic Contact Info ---
    contact_preference: Optional[str] = None
    phone: Optional[str] = None
    phone_type: Optional[str] = None
    email: Optional[str] = None

    # --- Additional Contacts ---
    additional_contacts: Optional[List[str]] = None

    # --- Addresses ---
    mailing_address: Optional[str] = None
    address_type: Optional[str] = None
    is_primary_address: Optional[bool] = None

    # --- Personal Information ---
    first_name: Optional[str] = None
    middle_name: Optional[str] = None
    last_name: Optional[str] = None
    insured_name: Optional[str] = None       # Composite: "First Middle Last"
    dob: Optional[str] = None
    marital_status: Optional[str] = None
    gender: Optional[str] = None
    ssn: Optional[str] = None
    preferred_language: Optional[str] = None
    residency_type: Optional[str] = None
    driver_license_number: Optional[bool] = None
    driver_license_state: Optional[str] = None

    # --- Account Information ---
    customer_number: Optional[str] = None
    priority: Optional[str] = None
    customer_since: Optional[str] = None
    agent: Optional[str] = None
    csr: Optional[str] = None
    created_by: Optional[str] = None
    customer_source: Optional[str] = None

    # --- Policies Tab ---
    policies: List[CRMPolicyRow] = field(default_factory=list)

    # --- Matched policy (the one we're reviewing) ---
    policy_number: Optional[str] = None
    effective_date: Optional[str] = None
    expiration_date: Optional[str] = None
    premium: Optional[str] = None
    carrier: Optional[str] = None

    # --- Evidence ---
    screenshot_path: Optional[str] = None


@dataclass
class ApplicationData:
    """Data extracted from the parsed application PDF."""
    policy_number: Optional[str] = None
    effective_date: Optional[str] = None
    expiration_date: Optional[str] = None
    mailing_address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    ssn: Optional[str] = None
    employment: Optional[str] = None
    dob: Optional[str] = None
    physical_address: Optional[str] = None
    additional_interests: Optional[str] = None
    year_built: Optional[str] = None
    secondary_name: Optional[str] = None
    secondary_dob: Optional[str] = None
    secondary_ssn: Optional[str] = None
    secondary_phone: Optional[str] = None
    secondary_email: Optional[str] = None
    pdf_path: Optional[str] = None

    @classmethod
    def from_parser_dict(cls, data: dict, pdf_path: str = None) -> "ApplicationData":
        """Create an ApplicationData instance from a parser's output dictionary."""
        return cls(
            policy_number=data.get("policy_number"),
            effective_date=data.get("effective_date"),
            expiration_date=data.get("expiration_date"),
            mailing_address=data.get("mailing_address"),
            phone=data.get("phone"),
            email=data.get("email"),
            ssn=data.get("ssn"),
            employment=data.get("employment"),
            dob=data.get("dob"),
            physical_address=data.get("physical_address"),
            additional_interests=data.get("additional_interests"),
            year_built=data.get("year_built"),
            secondary_name=data.get("secondary_name"),
            secondary_dob=data.get("secondary_dob"),
            secondary_ssn=data.get("secondary_ssn"),
            secondary_phone=data.get("secondary_phone"),
            secondary_email=data.get("secondary_email"),
            pdf_path=pdf_path
        )


@dataclass
class CarrierData:
    """Data scraped from the carrier's agent portal."""
    policy_number: Optional[str] = None
    insured_name: Optional[str] = None
    insured_dob: Optional[str] = None
    premium: Optional[str] = None
    effective_date: Optional[str] = None
    expiration_date: Optional[str] = None
    status: Optional[str] = None
    balance_due: Optional[str] = None
    dwelling_address: Optional[str] = None
    mailing_address: Optional[str] = None
    billing_address: Optional[str] = None
    prior_address: Optional[str] = None
    occupancy: Optional[str] = None
    resided_less_than_2_years: Optional[str] = None
    screenshot_path: Optional[str] = None


@dataclass
class Discrepancy:
    """A single field-level discrepancy found during comparison."""
    field_name: str
    source_a: str           # e.g. "CRM"
    source_b: str           # e.g. "Application"
    value_a: Optional[str] = None
    value_b: Optional[str] = None
    level: DiscrepancyLevel = DiscrepancyLevel.WARNING
    note: str = ""


@dataclass
class PolicyReview:
    """
    Top-level container for a single policy's full review.
    Aggregates data from all sources and tracks status.
    """
    policy_number: str
    agent_name: str
    status: ReviewStatus = ReviewStatus.QUEUED

    # Data from each source
    commission: Optional[CommissionRow] = None
    crm: Optional[CRMData] = None
    application: Optional[ApplicationData] = None
    carrier: Optional[CarrierData] = None

    # Results
    discrepancies: List[Discrepancy] = field(default_factory=list)
    error_message: Optional[str] = None

    def to_raw_dict(self) -> dict:
        """
        Export ONLY the raw extracted data from CRM, Application, and Carrier.
        Excludes discrepancies, status, and error messages for clean analysis.
        """
        from dataclasses import asdict
        return {
            "policy_number": self.policy_number,
            "agent_name": self.agent_name,
            "crm": asdict(self.crm) if self.crm else None,
            "application": asdict(self.application) if self.application else None,
            "carrier": asdict(self.carrier) if self.carrier else None,
        }

    @property
    def is_clean(self) -> bool:
        return self.status == ReviewStatus.CLEAN and len(self.discrepancies) == 0

    @property
    def status_icon(self) -> str:
        icons = {
            ReviewStatus.QUEUED: "⏳",
            ReviewStatus.EXTRACTING_CRM: "📋",
            ReviewStatus.DOWNLOADING_APP: "📥",
            ReviewStatus.PARSING_APP: "📄",
            ReviewStatus.SCRAPING_CARRIER: "🌐",
            ReviewStatus.COMPARING: "🔎",
            ReviewStatus.CLEAN: "✅",
            ReviewStatus.DISCREPANCY: "❌",
            ReviewStatus.ERROR: "💥",
        }
        return icons.get(self.status, "?")

