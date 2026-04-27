"""
Carrier B portal scraper.

This module handles logging into the Carrier B agent portal,
searching for a policy, and extracting commission/policy data.

NOTE: This is a scaffold. The actual DOM selectors and login flow
need to be filled in once portal credentials are available and the
portal structure can be inspected.
"""

import os
from playwright.sync_api import Page
from dotenv import load_dotenv
from utils.logger import logger
from core.models import CarrierData
from scrapers.carriers.base_carrier import BaseCarrierScraper

load_dotenv()

# Add these to your .env file when ready:
#   CARRIER_B_PORTAL_URL=https://...
#   CARRIER_B_PORTAL_LOGIN=...
#   CARRIER_B_PORTAL_PASSWORD=...
CARRIER_B_URL = os.getenv("CARRIER_B_PORTAL_URL", "")
CARRIER_B_LOGIN = os.getenv("CARRIER_B_PORTAL_LOGIN", "")
CARRIER_B_PASSWORD = os.getenv("CARRIER_B_PORTAL_PASSWORD", "")


class CarrierBPortalScraper(BaseCarrierScraper):
    carrier_name = "Carrier B"

    def login(self, page: Page) -> bool:
        """
        Log into the Carrier B agent portal.
        TODO: Fill in once credentials and portal URL are available.
        """
        if not CARRIER_B_URL:
            logger.warning("  CARRIER_B_PORTAL_URL not set in .env — skipping carrier scrape")
            return False

        logger.info(f"  Navigating to {CARRIER_B_URL}...")
        page.goto(CARRIER_B_URL, wait_until="domcontentloaded")
        page.wait_for_load_state("load")

        # TODO: Fill in login selectors
        logger.warning("  Carrier B portal login NOT YET IMPLEMENTED")
        return False

    def search_policy(self, page: Page, policy_number: str) -> bool:
        """
        Search for a specific policy on the Carrier B portal.
        TODO: Fill in once the portal structure is inspected.
        """
        logger.warning("  Carrier B policy search NOT YET IMPLEMENTED")
        return False

    def scrape_policy_data(self, page: Page, policy_number: str, output_dir: str) -> CarrierData:
        """
        Scrape policy and commission data from the Carrier B portal.
        TODO: Fill in selectors for premium, commission rate, status, etc.
        """
        data = CarrierData(policy_number=policy_number)

        # Take screenshot for evidence
        data.screenshot_path = self.take_screenshot(page, output_dir)

        # TODO: Scrape fields from the DOM
        logger.warning("  Carrier B data scrape NOT YET IMPLEMENTED")
        return data
