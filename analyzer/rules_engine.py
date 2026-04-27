"""
Rules engine for comparing policy data across sources.
This file has been stripped to barebones for a clean rewrite of comparison logic.
"""

import re
from typing import List, Optional
from utils.logger import logger
from core.models import (
    CRMData,
    ApplicationData,
    CarrierData,
    Discrepancy,
    DiscrepancyLevel,
)

def normalize_phone(value: Optional[str]) -> str:
    """Strip a phone number down to just digits for comparison."""
    if not value:
        return ""
    return re.sub(r"[^\d]", "", str(value))


def compare_all(
    crm: Optional[CRMData],
    application: Optional[ApplicationData],
    carrier: Optional[CarrierData],
) -> List[Discrepancy]:
    """
    Run the full comparison across all available data sources.
    Returns a list of Discrepancy objects.
    """
    discrepancies: List[Discrepancy] = []

    logger.info("--- Running Rules Engine Comparison ---")

    # 1. CRM Marital Status vs Additional Contacts
    if crm and crm.marital_status:
        status = crm.marital_status.strip().lower()
        if status != "single":
            if not crm.additional_contacts or len(crm.additional_contacts) == 0:
                discrepancies.append(Discrepancy(
                    field_name="Additional Contact",
                    source_a="CRM",
                    source_b="Expected",
                    value_a="None",
                    value_b="At least one",
                    level=DiscrepancyLevel.WARNING,
                    note=f"Policy holder is '{crm.marital_status}' but no additional contacts are listed in CRM."
                ))

    # 2. Phone Number Checks
    if crm:
        crm_phone = normalize_phone(crm.phone)
        
        # Check if phone is missing in CRM
        if not crm_phone:
            discrepancies.append(Discrepancy(
                field_name="Phone Number",
                source_a="CRM",
                source_b="Requirement",
                value_a="(empty)",
                value_b="Must exist",
                level=DiscrepancyLevel.CRITICAL,
                note="Phone number is missing in CRM."
            ))
        
        # Compare CRM vs Application
        if application and application.phone:
            app_phone = normalize_phone(application.phone)
            if crm_phone and app_phone and crm_phone != app_phone:
                discrepancies.append(Discrepancy(
                    field_name="Phone Number",
                    source_a="CRM",
                    source_b="Application",
                    value_a=crm.phone,
                    value_b=application.phone,
                    level=DiscrepancyLevel.CRITICAL,
                    note="Phone number mismatch between CRM and Application PDF."
                ))

        # Note: Carrier data currently does not include a phone field to compare against.

    return discrepancies
