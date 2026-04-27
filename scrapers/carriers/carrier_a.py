"""
Carrier A portal scraper.

This module handles logging into the Carrier A agent portal,
searching for a policy, and extracting commission/policy data.

NOTE: This is a scaffold. The actual DOM selectors and login flow
need to be filled in once portal credentials are available and the
portal structure can be inspected.
"""

import os
from typing import Optional, Union
from playwright.sync_api import Page
from dotenv import load_dotenv
from utils.logger import logger
from core.models import CarrierData
from scrapers.carriers.base_carrier import BaseCarrierScraper

load_dotenv()

# Add these to your .env file when ready:
#   CARRIER_PORTAL_URL=https://...
#   CARRIER_PORTAL_LOGIN=...
#   CARRIER_PORTAL_PASSWORD=...
CARRIER_PORTAL_URL = os.getenv("CARRIER_PORTAL_URL", "")
CARRIER_PORTAL_LOGIN = os.getenv("CARRIER_PORTAL_LOGIN", "")
CARRIER_PORTAL_PASSWORD = os.getenv("CARRIER_PORTAL_PASSWORD", "")


class CarrierAPortalScraper(BaseCarrierScraper):
    carrier_name = "Carrier A"

    def login(self, page: Page) -> bool:
        """Log into the Carrier A agent portal."""
        if not CARRIER_PORTAL_URL:
            logger.warning("  CARRIER_PORTAL_URL not set in .env — skipping carrier scrape")
            return False

        logger.info(f"  Navigating to {CARRIER_PORTAL_URL}...")
        page.goto(CARRIER_PORTAL_URL, wait_until="domcontentloaded")
        
        # Wait for either the dashboard search box OR the login form to appear
        try:
            # The URL might redirect. Wait for either indicator to appear in the DOM.
            element = page.wait_for_selector("#ToolbarSearchText, #j_username", timeout=15000)
            # Check the ID of the element that appeared
            element_id = element.evaluate("el => el.id")
            
            if element_id == "ToolbarSearchText":
                logger.info("  Already logged in (dashboard detected).")
                return True
                
            # If we reach here, it means we are on the login page
            logger.info("  Login page detected, filling credentials...")
            page.locator("#j_username").fill(CARRIER_PORTAL_LOGIN)
            page.locator("#j_password").fill(CARRIER_PORTAL_PASSWORD)
            page.locator("text='Sign In'").first.click()
        except Exception as e:
            logger.error(f"  Failed to find login form or dashboard: {e}")
            page.screenshot(path="scratch/login_failed.png")
            return False
            
        # Wait for dashboard
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
            # Just verify we aren't still on login
            if "login" in page.url:
                raise Exception("Still on login page after submitting")
            return True
        except Exception as e:
            logger.error(f"  Login confirmation failed: {e}")
            page.screenshot(path="scratch/login_failed.png")
            return False

    def search_policy(self, page: Page, policy_number: str) -> bool:
        """Search for a specific policy on the carrier portal."""
        logger.info(f"  Searching for policy: {policy_number}")
        
        try:
            # The search box is typically a toolbar input
            search_input = page.locator("#ToolbarSearchText")
            search_input.wait_for(state="visible", timeout=10000)
            search_input.fill(policy_number)
            
            # The portal might open the policy in a new page/tab
            try:
                with page.context.expect_event("page", timeout=5000) as event_info:
                    page.keyboard.press("Enter")
                new_page = event_info.value
                new_page.wait_for_load_state("networkidle")
                new_page.wait_for_selector("#Wizard_Policy", timeout=15000)
                logger.info(f"  Found policy: {policy_number} on new page.")
                return True
            except Exception:
                # No new page, check current page
                page.wait_for_load_state("networkidle")
                page.wait_for_selector("#Wizard_Policy", timeout=15000)
                logger.info(f"  Found policy: {policy_number} on current page.")
                return True
        except Exception as e:
            logger.error(f"  Failed to search policy: {e}")
            page.screenshot(path="scratch/search_failed.png")
            return False

    def scrape_policy_data(self, page: Page, policy_number: str, output_dir: str) -> CarrierData:
        """Scrape detailed policy and commission data using HTML snapshots and Docling."""
        from utils.remote_runner import RemoteDoclingRunner
        from parsers.carrier_a import CarrierAHTMLParser

        # Check if the policy details are on a different page
        active_page = page
        for p in page.context.pages:
            if policy_number in p.title() or policy_number in p.url:
                active_page = p
                active_page.bring_to_front()
                break

        data = CarrierData(policy_number=policy_number)
        snapshots = {}

        # Capture Snapshots from the 3 main tabs
        tabs = {
            "Policy": "#Wizard_Policy",
            "Dwelling": "#Wizard_Risks",
            "Billing": "#Tab_Billing"
        }

        for tab_name, selector in tabs.items():
            try:
                logger.info(f"  Capturing snapshot for {tab_name} tab...")
                active_page.locator(selector).click(timeout=10000)
                active_page.wait_for_load_state("networkidle")
                active_page.wait_for_timeout(2000) # Ensure dynamic content loads
                
                # Save HTML to local temp file
                html_path = os.path.join(output_dir, f"{tab_name.lower()}.html")
                with open(html_path, "w", encoding="utf-8") as f:
                    f.write(active_page.content())
                snapshots[tab_name] = html_path
            except Exception as e:
                logger.warning(f"  Failed to capture {tab_name} tab: {e}")

        # Process snapshots with Docling
        combined_markdown = ""
        runner = RemoteDoclingRunner()
        for tab_name, path in snapshots.items():
            try:
                logger.info(f"  Converting {tab_name} HTML to Markdown via remote server...")
                markdown = runner.run_remote_conversion(path)
                combined_markdown += f"\n\n--- {tab_name} TAB ---\n\n" + markdown
            except Exception as e:
                logger.error(f"  Failed to process {tab_name} snapshot: {e}")

        # Save combined markdown for debugging
        md_path = os.path.join(output_dir, "combined_debug.md")
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(combined_markdown)
        logger.info(f"  Saved combined markdown to {md_path}")

        # Parse the combined markdown
        if combined_markdown:
            logger.info("  Parsing combined markdown data...")
            parser = CarrierAHTMLParser()
            parsed_data = parser.parse(combined_markdown)
            
            # Merge parsed data into our CarrierData object
            data.insured_name = parsed_data.get("insured_name")
            data.effective_date = parsed_data.get("effective_date")
            data.expiration_date = parsed_data.get("expiration_date")
            data.status = parsed_data.get("status")
            data.insured_dob = parsed_data.get("insured_dob")
            data.mailing_address = parsed_data.get("mailing_address")
            data.prior_address = parsed_data.get("prior_address")
            data.dwelling_address = parsed_data.get("dwelling_address")
            data.occupancy = parsed_data.get("occupancy")
            data.balance_due = parsed_data.get("balance_due")
            data.billing_address = parsed_data.get("billing_address")
            data.resided_less_than_2_years = parsed_data.get("resided_less_than_2_years")

        # Take screenshot for evidence
        data.screenshot_path = self.take_screenshot(active_page, output_dir)

        return data

    def _get_text_by_label(self, page: Page, label_text: str) -> Optional[str]:
        """
        Robust JS-based helper to find text associated with a label in the portal UI.
        """
        return page.evaluate(f'''(label) => {{
            const els = Array.from(document.querySelectorAll("label, span, div, th, td"));
            const labelEl = els.find(el => {{
                // Exact match or match with common punctuation
                const text = el.innerText.trim();
                return text === label || text === label + "*" || text === label + ":" || text.startsWith(label + " ");
            }});
            
            if (!labelEl) return null;
            
            // 1. Check parent container for other children first (common in grid layouts)
            // <div><label>X</label><span>VALUE</span></div>
            const parent = labelEl.parentElement;
            if (parent) {{
                const children = Array.from(parent.children);
                const idx = children.indexOf(labelEl);
                if (idx !== -1) {{
                    // Try subsequent siblings
                    for (let i = idx + 1; i < children.length; i++) {{
                        const val = children[i].innerText.trim();
                        if (val) return val;
                    }}
                }}
                
                // 2. Check parent's next sibling (common in table layouts)
                const pNext = parent.nextElementSibling;
                if (pNext && pNext.innerText.trim()) return pNext.innerText.trim();
            }}
            
            // 3. Check direct next sibling
            const next = labelEl.nextElementSibling;
            if (next && next.innerText.trim()) return next.innerText.trim();
            
            return null;
        }}''', label_text)
