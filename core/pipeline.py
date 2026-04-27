"""
Pipeline orchestrator for commission reviews.

Manages the full lifecycle of reviewing a single policy:
  1. Extract CRM data + download application from the CRM portal
  2. Parse the application PDF
  3. Scrape the carrier portal
  4. Run the rules engine comparison
  5. Save evidence (screenshots, PDFs)
"""

import os
import shutil
from typing import Optional, Callable
from playwright.sync_api import Page

from utils.logger import logger
from core.models import (
    PolicyReview,
    CommissionRow,
    ApplicationData,
    ReviewStatus,
)
from scrapers.crm_scraper import (
    search_policy,
    scrape_crm_data,
    navigate_to_application_file,
)
from analyzer.rules_engine import compare_all


# Registry of carrier PDF parsers
def _get_pdf_parser(carrier_hint: str):
    """Return the correct parser class based on the carrier name or filename hint."""
    carrier_upper = carrier_hint.upper()

    if "AI_" in carrier_upper or "CARRIER_A" in carrier_upper or "AGH" in carrier_upper:
        from parsers.carrier_a import CarrierAParser
        return CarrierAParser()

    if "SO_" in carrier_upper or "CARRIER_B" in carrier_upper or "- SO -" in carrier_upper:
        from parsers.carrier_b import CarrierBParser
        return CarrierBParser()

    return None


# Registry of carrier portal scrapers
def _get_carrier_scraper(carrier_hint: str):
    """Return the correct carrier portal scraper based on the carrier name."""
    carrier_upper = carrier_hint.upper()

    if "CARRIER_A" in carrier_upper or "AI" in carrier_upper:
        from scrapers.carriers.carrier_a import CarrierAPortalScraper
        return CarrierAPortalScraper()

    if "CARRIER_B" in carrier_upper or "SO" in carrier_upper:
        from scrapers.carriers.carrier_b import CarrierBPortalScraper
        return CarrierBPortalScraper()

    return None


def _get_output_dir(policy_number: str) -> str:
    """Get the output directory for a policy's evidence files."""
    output_dir = os.path.join(os.getcwd(), "output", policy_number)
    os.makedirs(output_dir, exist_ok=True)
    return output_dir


def review_policy(
    page: Page,
    review: PolicyReview,
    on_status_change: Optional[Callable] = None,
) -> PolicyReview:
    """
    Run the full review pipeline for a single policy.

    Args:
        page: Active Playwright page connected to the browser.
        review: PolicyReview object (pre-populated with policy_number and agent_name).
        on_status_change: Optional callback fired whenever review.status changes.
                          Used by the TUI to update the display.

    Returns:
        The same PolicyReview object, now populated with data and discrepancies.
    """

    def _set_status(status: ReviewStatus):
        review.status = status
        if on_status_change:
            on_status_change(review)

    output_dir = _get_output_dir(review.policy_number)
    policy = review.policy_number

    try:
        # ----- Step 1: CRM Extraction -----
        _set_status(ReviewStatus.EXTRACTING_CRM)
        logger.info(f"\n{'='*60}")
        logger.info(f"Reviewing policy: {policy} (Agent: {review.agent_name})")
        logger.info(f"{'='*60}")

        if not search_policy(page, policy):
            review.error_message = "Could not find policy in CRM"
            _set_status(ReviewStatus.ERROR)
            return review

        review.crm = scrape_crm_data(page, policy, output_dir)

        # ----- Step 2: Download Application -----
        _set_status(ReviewStatus.DOWNLOADING_APP)
        downloaded_file = navigate_to_application_file(page, policy)

        if not downloaded_file or not os.path.exists(downloaded_file):
            review.error_message = "Failed to download application PDF"
            _set_status(ReviewStatus.ERROR)
            return review

        # Copy the PDF to the output folder for evidence
        evidence_pdf = os.path.join(output_dir, "application.pdf")
        shutil.copy2(downloaded_file, evidence_pdf)
        logger.info(f"  Saved evidence copy: {evidence_pdf}")

        # ----- Step 3: Parse Application -----
        _set_status(ReviewStatus.PARSING_APP)

        # Determine carrier from filename or commission row
        file_basename = os.path.basename(downloaded_file).upper()
        carrier_hint = file_basename
        if review.commission and review.commission.carrier:
            carrier_hint = review.commission.carrier

        parser = _get_pdf_parser(carrier_hint)
        if parser:
            logger.info(f"  Using parser: {parser.__class__.__name__}")
            parsed_data = parser.parse(downloaded_file)
            review.application = ApplicationData.from_parser_dict(parsed_data, pdf_path=evidence_pdf)
        else:
            logger.warning(f"  No parser available for carrier hint: {carrier_hint}")

        # ----- Step 4: Carrier Portal Scrape -----
        _set_status(ReviewStatus.SCRAPING_CARRIER)

        carrier_scraper = _get_carrier_scraper(carrier_hint)
        if carrier_scraper:
            carrier_page = page.context.new_page()
            try:
                review.carrier = carrier_scraper.run(carrier_page, policy, output_dir)
            finally:
                carrier_page.close()
        else:
            logger.info("  No carrier portal scraper configured — skipping")

        # ----- Step 5: Comparison -----
        _set_status(ReviewStatus.COMPARING)

        review.discrepancies = compare_all(
            crm=review.crm,
            application=review.application,
            carrier=review.carrier,
        )

        if review.discrepancies:
            _set_status(ReviewStatus.DISCREPANCY)
        else:
            _set_status(ReviewStatus.CLEAN)

    except Exception as e:
        logger.exception(f"Error reviewing policy {policy}")
        review.error_message = str(e)
        _set_status(ReviewStatus.ERROR)

    return review
