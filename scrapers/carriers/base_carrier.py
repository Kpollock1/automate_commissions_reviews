"""
Abstract base class for carrier portal scrapers.

Each carrier portal has a unique login flow and DOM structure,
so every carrier gets its own subclass. This base provides
shared Playwright helpers for consistency.
"""

import abc
import os
from typing import Optional
from playwright.sync_api import Page
from utils.logger import logger
from core.models import CarrierData


class BaseCarrierScraper(abc.ABC):
    """Base class for all carrier portal scrapers."""

    carrier_name: str = "Unknown"

    @abc.abstractmethod
    def login(self, page: Page) -> bool:
        """
        Log into the carrier portal.
        Returns True if login was successful.
        """
        pass

    @abc.abstractmethod
    def search_policy(self, page: Page, policy_number: str) -> bool:
        """
        Search for a policy on the carrier portal after logging in.
        Returns True if the policy was found and the page is now showing its details.
        """
        pass

    @abc.abstractmethod
    def scrape_policy_data(self, page: Page, policy_number: str, output_dir: str) -> CarrierData:
        """
        Scrape the policy data from the carrier portal.
        Should also save a screenshot for evidence.
        Returns a populated CarrierData object.
        """
        pass

    def take_screenshot(self, page: Page, output_dir: str) -> str:
        """
        Take a full-page screenshot and save it to the output directory.
        Returns the path to the saved screenshot.
        """
        os.makedirs(output_dir, exist_ok=True)
        screenshot_path = os.path.join(output_dir, "carrier_screenshot.png")
        page.screenshot(path=screenshot_path, full_page=True)
        logger.info(f"  Saved carrier screenshot: {screenshot_path}")
        return screenshot_path

    def run(self, page: Page, policy_number: str, output_dir: str) -> Optional[CarrierData]:
        """
        Full extraction flow: login → search → scrape → screenshot.
        Returns CarrierData on success, None on failure.
        """
        logger.info(f"--- {self.carrier_name} Portal Scraper ---")

        if not self.login(page):
            logger.error(f"  Failed to log into {self.carrier_name} portal")
            return None

        if not self.search_policy(page, policy_number):
            logger.error(f"  Policy {policy_number} not found on {self.carrier_name} portal")
            return None

        return self.scrape_policy_data(page, policy_number, output_dir)
