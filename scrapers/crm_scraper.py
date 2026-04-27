"""
CRM scraper.

Handles:
  - Launching Edge with remote debugging
  - Logging into the CRM portal
  - Searching for a policy
  - Scraping CRM data from the contact/policy page DOM
  - Downloading the application PDF
  - Taking a screenshot of the CRM page for evidence
"""

import os
import re
import subprocess
import time
from typing import Optional, Tuple

from playwright.sync_api import sync_playwright, Browser, Page
from dotenv import load_dotenv
from utils.logger import logger
from core.models import CRMData

load_dotenv()

CRM_SITE = os.getenv("CRM_SITE")
CRM_LOGIN = os.getenv("CRM_LOGIN")
CRM_PASSWORD = os.getenv("CRM_PASSWORD")

DEBUG_PORT = 9222
USER_DATA_DIR = os.path.join(os.getcwd(), "playwright_profile")
EDGE_PATH = "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"

CRM_APP_DOMAIN = os.getenv("CRM_APP_DOMAIN", "app.example.com")
CRM_LOGIN_DOMAIN = os.getenv("CRM_LOGIN_DOMAIN", "login.example.com")


def _is_crm_app_url(url: str) -> bool:
    """Check if a URL belongs to the CRM application domain."""
    return CRM_APP_DOMAIN in url


def _is_crm_login_url(url: str) -> bool:
    """Check if a URL belongs to the CRM login domain."""
    return CRM_LOGIN_DOMAIN in url


# ---------------------------------------------------------------------------
# Browser Management
# ---------------------------------------------------------------------------

def launch_edge():
    """Launch Microsoft Edge with remote debugging enabled."""
    logger.info(f"Checking if Edge is already running on port {DEBUG_PORT}...")

    # Try to connect first to see if it's already running
    try:
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://localhost:{DEBUG_PORT}")
            logger.info("Successfully connected to existing Edge instance.")
            browser.disconnect()
            return True
    except Exception:
        logger.info("Edge not found on port. Launching new instance...")

    # Command to launch Edge on Mac
    cmd = [
        EDGE_PATH,
        f"--remote-debugging-port={DEBUG_PORT}",
        f"--user-data-dir={USER_DATA_DIR}",
        "--no-first-run",
        "--no-default-browser-check"
    ]

    # Launch in background
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Wait for browser to start
    time.sleep(3)
    return True


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

def ensure_crm_login(p) -> Tuple[Browser, Page]:
    """
    Connect to Edge CDP and ensure we are logged into the CRM portal.
    Returns the browser object and the active page.
    """
    logger.info(f"Connecting to Edge on port {DEBUG_PORT}...")
    browser = p.chromium.connect_over_cdp(f"http://localhost:{DEBUG_PORT}")

    context = browser.contexts[0]

    # Create a new tab to avoid hijacking an unrelated background window
    page = None
    for p_in_ctx in context.pages:
        # If we find a completely blank new tab, we can re-use it
        if p_in_ctx.url == "about:blank" or p_in_ctx.url == "edge://newtab/":
            page = p_in_ctx
            logger.info("Found an empty tab, using it.")
            break

    if not page:
        logger.info("Creating a new tab...")
        page = context.new_page()

    # Bring page to front
    page.bring_to_front()

    logger.info(f"Navigating to {CRM_SITE}...")
    page.goto(CRM_SITE, wait_until="domcontentloaded")

    # Wait for navigation to settle (redirects, OAuth flow, etc.)
    page.wait_for_load_state("load")
    page.wait_for_timeout(2000)

    logger.info(f"Current URL after navigation: {page.url}")

    # Determine if we actually reached a working dashboard or need to log in
    needs_login = True

    if _is_crm_app_url(page.url):
        # We landed on the app domain, but verify the dashboard actually loaded
        if "login" not in page.url.lower() and "error" not in page.url.lower():
            dashboard_indicator = page.query_selector(
                "#mainSidebar, .sidebar, .nav-menu, .dashboard, "
                "#headerBar, .header-bar, [class*='sidebar'], [class*='nav']"
            )
            if dashboard_indicator:
                logger.info("Verified: Dashboard loaded. You are already logged in.")
                needs_login = False
            else:
                logger.info("Redirected to app domain but dashboard did not fully load. Will attempt login.")
        else:
            logger.info("Redirected to a login/error page on the app domain. Will attempt login.")

    if needs_login:
        # Handle the "You have successfully logged out" page if it appears
        try:
            logout_msg = page.query_selector("text=successfully logged out")
            if logout_msg or "Logged out" in page.title():
                logger.info("Detected logout page. Clicking 'Click here' to go to login...")
                login_link = page.query_selector("text=Click here")
                if login_link:
                    login_link.click()
                    page.wait_for_load_state("load")
        except Exception:
            pass  # title() can throw if page navigated

        # Navigate to login page directly if we're not already there
        if not _is_crm_login_url(page.url):
            logger.info(f"Not on login page (at {page.url}). Navigating to login URL...")
            page.goto(CRM_SITE, wait_until="domcontentloaded")
            page.wait_for_load_state("load")
            page.wait_for_timeout(2000)

        # Check again if redirect happened after second navigation
        if _is_crm_app_url(page.url) and "login" not in page.url.lower():
            logger.info("Redirected to dashboard on retry. You are already logged in.")
        elif _is_crm_login_url(page.url) or page.query_selector("#txtEmail"):
            logger.info("We are on the login page. Attempting login...")
            max_attempts = 3

            for attempt in range(max_attempts):
                # Wait for the email field
                page.wait_for_selector("#txtEmail", state="attached", timeout=15000)

                # Fill the form
                page.locator("#txtEmail").fill(CRM_LOGIN, force=True)
                page.locator("#txtPassword").fill(CRM_PASSWORD, force=True)
                page.locator("#lnkSubmit").click(force=True)

                logger.info(f"Clicked login (attempt {attempt+1}/{max_attempts}). Waiting to arrive at the dashboard...")
                try:
                    state = "timeout"
                    for _ in range(60):  # Poll for up to 60 seconds
                        page.wait_for_timeout(1000)

                        try:
                            # 1. Check for session warning
                            if page.query_selector("text=close the existing session"):
                                logger.warning("Session warning detected. Clicking 'Yes'...")
                                page.locator("text=Yes").click()
                                page.wait_for_timeout(2000)
                                continue

                            # 2. Check for logout glitch
                            if "userlogout.aspx" in page.url.lower():
                                logger.warning("Encountered logout glitch! Clicking 'Click here' to retry...")
                                try:
                                    page.locator("text=Click here").first.click(timeout=5000)
                                except Exception:
                                    logger.info("Fallback: navigating manually back to login...")
                                    page.goto(CRM_SITE)

                                page.wait_for_load_state("domcontentloaded")
                                page.wait_for_timeout(2000)
                                state = "retry"
                                break

                            # 3. Check for successful dashboard load
                            if _is_crm_app_url(page.url) and "login" not in page.url.lower():
                                dashboard_indicator = page.query_selector(
                                    "#mainSidebar, .sidebar, .nav-menu, .dashboard, "
                                    "#headerBar, .header-bar, [class*='sidebar'], [class*='nav']"
                                )
                                if dashboard_indicator:
                                    logger.info("Login successful! Dashboard reached.")
                                    state = "success"
                                    break

                        except Exception:
                            # Safely ignore execution context destroyed errors
                            pass

                    if state == "success":
                        break
                    elif state == "retry":
                        continue
                    else:
                        raise Exception("Timeout waiting for dashboard or known error state after login.")
                except Exception as e:
                    logger.error(f"Failed to reach dashboard after login attempt: {e}")
                    debug_path = f"logs/login_failure_attempt_{attempt+1}.png"
                    os.makedirs(os.path.dirname(debug_path), exist_ok=True)
                    page.screenshot(path=debug_path)
                    logger.info(f"Saved debug screenshot to {debug_path}")
                    if attempt == max_attempts - 1:
                        raise
            else:
                logger.error("Failed to login after maximum attempts.")
                raise Exception("Max login attempts reached")
        else:
            logger.warning(f"Ended up on an unexpected page: {page.url}")

    return browser, page


# ---------------------------------------------------------------------------
# Policy Search & Navigation
# ---------------------------------------------------------------------------

def search_policy(page: Page, policy_number: str) -> bool:
    """
    Navigate to the CRM search page, enter the policy number,
    and click into the first contact result.
    Returns True on success.
    """
    logger.info(f"--- Searching for Policy: {policy_number} ---")

    # Navigate to the search page
    crm_search_url = os.getenv("CRM_SEARCH_URL", "")
    logger.info("Navigating to CRM Search page...")
    page.goto(crm_search_url, wait_until="domcontentloaded")
    page.wait_for_load_state("load")

    logger.info(f"Typing policy number '{policy_number}' into search box...")
    search_input = page.locator("#contact-search-text")
    search_input.wait_for(state="visible", timeout=10000)
    search_input.fill("")
    search_input.type(policy_number, delay=50)

    logger.info("Clicking 'GO'...")
    page.locator("#contact-search-go").click()

    # Wait for results
    logger.info("Search triggered. Waiting for results...")
    page.wait_for_load_state("load")

    # Click the first contact link
    logger.info("Looking for the first contact name link...")
    contact_link = page.locator("a[href^='/Contacts/Contact/Index/']").first

    try:
        contact_link.wait_for(state="visible", timeout=15000)
        name = contact_link.inner_text()
        logger.info(f"Found contact name: '{name}'. Clicking...")
        contact_link.click()
        page.wait_for_load_state("load")
        logger.info(f"Successfully navigated to contact detail page for: {name}")
        return True
    except Exception:
        logger.exception("Failed to find or click the contact link")
        return False


# ---------------------------------------------------------------------------
# CRM Data Extraction
# ---------------------------------------------------------------------------

def _extract_label_value(page: Page, label_text: str) -> Optional[str]:
    """
    The CRM uses a label-above-value pattern inside sections.
    Given a label's text, find the corresponding value element.

    The DOM structure is typically:
      <div class="row">
        <div class="col">
          <label>Label Text</label>
          <div/span class="value">Value</div/span>
        </div>
      </div>

    Or in some sections it's a table-cell layout with label and value stacked.
    """
    try:
        # Use JavaScript to find the label and its adjacent value
        result = page.evaluate(f"""() => {{
            const labels = document.querySelectorAll('label');
            for (const label of labels) {{
                if (label.innerText.trim() === '{label_text}') {{
                    // Strategy 1: next sibling element
                    const next = label.nextElementSibling;
                    if (next && next.innerText.trim()) {{
                        return next.innerText.trim();
                    }}

                    // Strategy 2: parent contains the value as a direct child
                    const parent = label.parentElement;
                    const children = parent.children;
                    for (let i = 0; i < children.length; i++) {{
                        if (children[i] === label && i + 1 < children.length) {{
                            const val = children[i + 1].innerText.trim();
                            if (val) return val;
                        }}
                    }}

                    // Strategy 3: value is text content of parent minus label
                    const parentText = parent.innerText.trim();
                    const labelText = label.innerText.trim();
                    const remainder = parentText.replace(labelText, '').trim();
                    if (remainder) return remainder;
                }}
            }}
            return null;
        }}""")
        return result
    except Exception:
        return None


def scrape_customer_info(page: Page, crm: CRMData) -> CRMData:
    """
    Scrape the Customer Info tab on the CRM portal.
    Sections: Basic Contact Info, Additional Contacts, Addresses,
              Personal Information, Account Information
    """
    logger.info("  --- Scraping Customer Info tab ---")

    # Make sure Customer Info tab is active
    try:
        page.locator("#tab-CustomerInfo").click(timeout=5000)
        page.wait_for_timeout(1500)
    except Exception:
        try:
            page.evaluate("document.querySelector('#tab-CustomerInfo')?.click()")
            page.wait_for_timeout(1500)
        except Exception:
            logger.warning("  Could not click Customer Info tab")

    # ---- Basic Contact Info ----
    logger.info("  Extracting Basic Contact Info...")

    # Phone — look for tel: links AND the header overview section
    try:
        phone_data = page.evaluate("""() => {
            const phones = [];
            
            // Strategy 1: tel: links
            const links = document.querySelectorAll('a[href^="tel:"]');
            for (const a of links) {
                const text = a.innerText.trim();
                const row = a.closest('tr, div, li');
                const rowText = row ? row.innerText : '';
                const typeMatch = rowText.match(/(Cell|Home|Work|Mobile|Business|Fax)/) || [];
                const isPrimary = rowText.includes('Primary');
                phones.push({
                    number: text,
                    type: typeMatch[0] || '',
                    isPrimary: isPrimary
                });
            }
            
            // Strategy 2: Look in the Active Customer Overview header for phone
            // The CRM renders phone in the header as clickable text
            if (phones.length === 0) {
                const allText = document.body.innerText;
                const phoneMatch = allText.match(/\\(\\d{3}\\)\\s*\\d{3}-\\d{4}/);
                if (phoneMatch) {
                    phones.push({ number: phoneMatch[0], type: '', isPrimary: true });
                }
            }
            
            // Strategy 3: Phone Numbers label in Basic Contact Info
            if (phones.length === 0) {
                const labels = document.querySelectorAll('label');
                for (const label of labels) {
                    if (label.innerText.trim() === 'Phone Numbers') {
                        const section = label.closest('div, td, tr');
                        if (section) {
                            const phoneMatch = section.innerText.match(/\\(\\d{3}\\)\\s*\\d{3}-\\d{4}/);
                            if (phoneMatch) {
                                const typeMatch = section.innerText.match(/(Cell|Home|Work|Mobile)/) || [];
                                phones.push({ number: phoneMatch[0], type: typeMatch[0] || '', isPrimary: true });
                            }
                        }
                    }
                }
            }
            
            return phones;
        }""")
        if phone_data:
            # Use the primary phone, or the first one
            primary = next((p for p in phone_data if p.get("isPrimary")), phone_data[0])
            crm.phone = primary.get("number")
            crm.phone_type = primary.get("type")
            logger.info(f"    Phone: {crm.phone} ({crm.phone_type})")
    except Exception as e:
        logger.warning(f"    Could not extract phone: {e}")

    # Email — look for mailto: links
    try:
        email_data = page.evaluate("""() => {
            const links = document.querySelectorAll('a[href^="mailto:"]');
            const emails = [];
            for (const a of links) {
                const text = a.innerText.trim();
                const row = a.closest('tr, div, li');
                const rowText = row ? row.innerText : '';
                const typeMatch = rowText.match(/(Personal|Work|Business|Home)/) || [];
                const isPrimary = rowText.includes('Primary');
                emails.push({
                    address: text,
                    type: typeMatch[0] || '',
                    isPrimary: isPrimary
                });
            }
            return emails;
        }""")
        if email_data:
            primary = next((e for e in email_data if e.get("isPrimary")), email_data[0])
            crm.email = primary.get("address")
            logger.info(f"    Email: {crm.email}")
    except Exception as e:
        logger.warning(f"    Could not extract email: {e}")

    # Contact Preference
    crm.contact_preference = _extract_label_value(page, "Contact Preference")
    if crm.contact_preference:
        logger.info(f"    Contact Preference: {crm.contact_preference}")

    # ---- Additional Contacts / Emergency Contact ----
    logger.info("  Extracting Additional Contacts...")
    try:
        contacts = page.evaluate("""() => {
            const contacts = [];

            // 1. Emergency Contact from the overview (#customersummary)
            const overview = document.getElementById('customersummary');
            if (overview) {
                const labels = overview.querySelectorAll('label');
                for (const lbl of labels) {
                    if (lbl.innerText.trim() === 'Emergency Contact') {
                        const parent = lbl.parentElement;
                        const divs = parent.querySelectorAll('div[title]');
                        for (const d of divs) {
                            const name = d.getAttribute('title');
                            if (name) contacts.push({name: name, type: 'Emergency Contact'});
                        }
                    }
                }
            }

            // 2. Additional Contacts section in Customer Info tab
            const section = document.querySelector('[id*="dditionalContact"], [class*="dditionalContact"]');
            if (section) {
                const trs = section.querySelectorAll('tbody tr, tr');
                for (const tr of trs) {
                    const cells = tr.querySelectorAll('td');
                    if (cells.length > 0) {
                        const name = cells[0]?.innerText?.trim();
                        if (name && !name.includes('Contact Info')) {
                            contacts.push({name: name, type: 'Additional Contact'});
                        }
                    }
                }
            }

            return contacts;
        }""")
        if contacts:
            crm.additional_contacts = [c.get("name") for c in contacts]
            for c in contacts:
                logger.info(f"    {c.get('type')}: {c.get('name')}")
    except Exception as e:
        logger.warning(f"    Could not extract contacts: {e}")

    # ---- Addresses ----
    logger.info("  Extracting Addresses...")
    try:
        address_data = page.evaluate("""() => {
            const result = {};

            // 1. Primary Address from the overview header (#customersummary)
            //    Structure: <label>Primary Address</label>
            //    followed by <div><a title="street">street</a></div>
            //    and <div><a title="city, state zip">city, state zip</a></div>
            const overview = document.getElementById('customersummary');
            if (overview) {
                const labels = overview.querySelectorAll('label');
                for (const lbl of labels) {
                    if (lbl.innerText.trim() === 'Primary Address') {
                        const parent = lbl.parentElement;
                        const links = parent.querySelectorAll('a[title]');
                        const parts = [];
                        for (const a of links) {
                            const title = a.getAttribute('title')?.trim();
                            if (title) parts.push(title);
                        }
                        if (parts.length > 0) {
                            result.primary = parts.join(', ');
                        }
                        break;
                    }
                }
            }

            // 2. Mailing Address from Customer Info "Addresses" section
            //    Look for a table with Address / Address Type / Primary headers
            const allHeadings = document.querySelectorAll('h2, h3, h4, legend, span, div');
            for (const h of allHeadings) {
                const directText = Array.from(h.childNodes)
                    .filter(n => n.nodeType === 3)
                    .map(n => n.textContent.trim())
                    .join('');
                if (directText === 'Addresses') {
                    // Search nearby for the addresses table
                    const container = h.closest('.section-editable, .section') || h.parentElement;
                    if (container) {
                        const table = container.querySelector('table');
                        if (table) {
                            const rows = table.querySelectorAll('tr');
                            for (const row of rows) {
                                const cells = row.querySelectorAll('td');
                                if (cells.length >= 2) {
                                    let addrText = cells[0]?.innerText?.trim() || '';
                                    const mapIdx = addrText.indexOf('Open in Google Maps');
                                    if (mapIdx > -1) addrText = addrText.substring(0, mapIdx).trim();
                                    if (addrText.length > 5) {
                                        result.mailing = addrText;
                                        result.addressType = cells[1]?.innerText?.trim() || '';
                                        result.isPrimary = cells[2]?.innerText?.trim() || '';
                                        break;
                                    }
                                }
                            }
                        }
                    }
                    break;
                }
            }

            return result;
        }""")
        if address_data:
            primary = address_data.get("primary", "")
            mailing = address_data.get("mailing", "")

            # Use mailing address from Customer Info if available, otherwise use overview
            if mailing:
                crm.mailing_address = mailing.replace("\n", ", ").strip()
                crm.address_type = address_data.get("addressType")
                crm.is_primary_address = address_data.get("isPrimary") == "Yes"
                logger.info(f"    Mailing Address (from Addresses section): {crm.mailing_address}")
            if primary:
                # Always store primary address from overview if not already captured
                if not crm.mailing_address:
                    crm.mailing_address = primary
                    crm.is_primary_address = True
                logger.info(f"    Primary Address (from overview): {primary}")
    except Exception as e:
        logger.warning(f"    Could not extract address: {e}")

    # ---- Personal Information ----
    logger.info("  Extracting Personal Information...")

    # Scroll to the Personal Information section first
    try:
        page.evaluate("""() => {
            const headings = document.querySelectorAll('h2, h3, h4, legend');
            for (const h of headings) {
                if (h.innerText.includes('Personal Information')) {
                    h.scrollIntoView({ behavior: 'instant', block: 'start' });
                    break;
                }
            }
        }""")
        page.wait_for_timeout(500)
    except Exception:
        pass

    personal_fields = {
        "First Name": "first_name",
        "Middle Name": "middle_name",
        "Last Name": "last_name",
        "Date Of Birth": "dob",
        "Marital Status": "marital_status",
        "Gender": "gender",
        "Social Security": "ssn",
        "Preferred Language": "preferred_language",
        "Residency Type": "residency_type",
        "Driver License State": "driver_license_state",
    }

    for label, attr in personal_fields.items():
        val = _extract_label_value(page, label)
        if val and val not in ("", "N/A"):
            setattr(crm, attr, val)
            logger.info(f"    {label}: {val}")

    # Driver License Number — store as boolean (True if present)
    dl_val = _extract_label_value(page, "Driver License Number")
    if dl_val and dl_val not in ("", "N/A"):
        crm.driver_license_number = True
        logger.info(f"    Driver License Number: present")
    else:
        crm.driver_license_number = None
        logger.info(f"    Driver License Number: not on file")

    # Build composite insured name
    name_parts = [crm.first_name, crm.middle_name, crm.last_name]
    name_parts = [p for p in name_parts if p]
    if name_parts:
        crm.insured_name = " ".join(name_parts)
        logger.info(f"    Insured Name: {crm.insured_name}")

    # ---- Account Information ----
    logger.info("  Extracting Account Information...")

    # Scroll to Account Information
    try:
        page.evaluate("""() => {
            const headings = document.querySelectorAll('h2, h3, h4, legend');
            for (const h of headings) {
                if (h.innerText.includes('Account Information')) {
                    h.scrollIntoView({ behavior: 'instant', block: 'start' });
                    break;
                }
            }
        }""")
        page.wait_for_timeout(500)
    except Exception:
        pass

    account_fields = {
        "Customer Number": "customer_number",
        "Priority": "priority",
        "Customer Since": "customer_since",
        "Agent": "agent",
        "CSR": "csr",
        "Created By": "created_by",
        "Customer Source": "customer_source",
    }

    for label, attr in account_fields.items():
        val = _extract_label_value(page, label)
        if val and val not in ("", "N/A"):
            setattr(crm, attr, val)
            logger.info(f"    {label}: {val}")

    return crm


def scrape_policies_tab(page: Page, crm: CRMData, policy_number: str) -> CRMData:
    """
    Click on the Policies tab and scrape the Policy List table.
    Matches the target policy_number to populate the CRM's
    effective_date, expiration_date, premium, and carrier fields.
    """
    from core.models import CRMPolicyRow

    logger.info("  --- Scraping Policies tab ---")

    # Click the Policies tab
    try:
        page.locator("#tab-Policies").click(timeout=5000)
        page.wait_for_timeout(2000)
    except Exception:
        try:
            page.evaluate("document.querySelector('#tab-Policies')?.click()")
            page.wait_for_timeout(2000)
        except Exception:
            logger.warning("  Could not click Policies tab")
            return crm

    # Extract the Policy List table
    # First wait for the table to be present in the DOM
    try:
        page.wait_for_selector("text=Policy List", timeout=5000)
        page.wait_for_timeout(1000)  # Give table rows time to render
    except Exception:
        logger.warning("  'Policy List' text not found — table may not have loaded")

    try:
        # Debug: check how many tables exist and what headers they have
        table_debug = page.evaluate(r"""() => {
            const tables = document.querySelectorAll('table');
            const info = [];
            tables.forEach((t, i) => {
                const ths = Array.from(t.querySelectorAll('th')).map(th => th.innerText.trim());
                const rowCount = t.querySelectorAll('tr').length;
                info.push({idx: i, headers: ths, rows: rowCount, vis: t.offsetParent !== null});
            });
            return info;
        }""")
        logger.info(f"  Tables found: {len(table_debug)}")
        for t in table_debug:
            logger.info(f"    Table {t['idx']}: {t['rows']} rows, visible={t['vis']}, headers={t['headers'][:5]}")

        policies_data = page.evaluate(r"""() => {
            const results = [];
            const tables = document.querySelectorAll('table');
            for (const table of tables) {
                const headers = Array.from(table.querySelectorAll('th'))
                    .map(th => th.innerText.trim().toLowerCase());
                // Look for the policy table (has "effective" or "carrier" headers)
                if (!headers.some(h => h.includes('effective') || h.includes('carrier'))) continue;

                const rows = table.querySelectorAll('tbody tr');
                for (const row of rows) {
                    const cells = Array.from(row.querySelectorAll('td'));
                    if (cells.length < 4) continue;

                    // The effective column often has two dates (effective/expiration)
                    const effectiveText = cells[0]?.innerText?.trim() || '';
                    const dates = effectiveText.split('\n');

                    // Line of business and policy number are often in the same column
                    const lobText = cells[1]?.innerText?.trim() || '';
                    const lobParts = lobText.split('\n');

                    // Carrier column may have carrier name + group on separate lines
                    const carrierText = cells[2]?.innerText?.trim() || '';
                    const carrierParts = carrierText.split('\n');

                    // Premium column may have amount + payment plan
                    const premiumText = cells[3]?.innerText?.trim() || '';
                    const premiumParts = premiumText.split('\n');

                    // Agent/CSR column may have agent + office
                    const agentText = cells[5]?.innerText?.trim() || '';
                    const agentParts = agentText.split('\n');

                    results.push({
                        effective: dates[0]?.trim() || '',
                        expiration: dates[1]?.trim() || '',
                        lineOfBusiness: lobParts[0]?.trim() || '',
                        policyNumber: lobParts[1]?.trim() || '',
                        carrier: carrierParts[0]?.trim() || '',
                        premium: premiumParts[0]?.trim() || '',
                        paymentPlan: premiumParts[1]?.trim() || '',
                        status: cells[4]?.innerText?.trim() || '',
                        agentCsr: agentParts[0]?.trim() || '',
                    });
                }
            }
            return results;
        }""")

        if policies_data:
            for p in policies_data:
                row = CRMPolicyRow(
                    effective_date=p.get("effective"),
                    expiration_date=p.get("expiration"),
                    line_of_business=p.get("lineOfBusiness"),
                    policy_number=p.get("policyNumber"),
                    carrier=p.get("carrier"),
                    premium=p.get("premium"),
                    payment_plan=p.get("paymentPlan"),
                    status=p.get("status"),
                    agent_csr=p.get("agentCsr"),
                )
                crm.policies.append(row)
                logger.info(f"    Policy: {row.policy_number} | {row.carrier} | {row.premium} | {row.status}")

            # Match the target policy
            for p in crm.policies:
                if p.policy_number and policy_number.upper() in p.policy_number.upper():
                    crm.policy_number = p.policy_number
                    crm.effective_date = p.effective_date
                    crm.expiration_date = p.expiration_date
                    crm.premium = p.premium
                    crm.carrier = p.carrier
                    logger.info(f"    ✓ Matched target policy: {crm.policy_number}")
                    break
            else:
                logger.warning(f"    Target policy {policy_number} not found in policies table")
        else:
            logger.warning("  No policies found in table")

    except Exception as e:
        logger.warning(f"  Could not scrape policies tab: {e}")

    return crm


def scrape_crm_data(page: Page, policy_number: str, output_dir: str) -> CRMData:
    """
    Comprehensive CRM data extraction from the CRM portal.

    Scrapes:
      1. Customer Info tab — Basic Contact, Addresses, Personal Info, Account Info
      2. Policies tab — Full policy list table

    Also takes a full-page screenshot for evidence.

    This should be called AFTER search_policy() has navigated to the contact page.
    """
    logger.info("--- Scraping CRM data from CRM portal ---")

    crm = CRMData()

    # Take screenshot for evidence (Customer Info tab)
    os.makedirs(output_dir, exist_ok=True)
    screenshot_path = os.path.join(output_dir, "crm_screenshot.png")
    page.screenshot(path=screenshot_path, full_page=True)
    crm.screenshot_path = screenshot_path
    logger.info(f"  Saved CRM screenshot: {screenshot_path}")

    # 1. Scrape Customer Info tab
    crm = scrape_customer_info(page, crm)

    # 2. Scrape Policies tab
    crm = scrape_policies_tab(page, crm, policy_number)

    # Take a screenshot of the Policies tab too
    policies_screenshot = os.path.join(output_dir, "crm_policies_screenshot.png")
    page.screenshot(path=policies_screenshot, full_page=True)
    logger.info(f"  Saved Policies screenshot: {policies_screenshot}")

    # Switch back to Customer Info tab to leave in a known state
    try:
        page.locator("#tab-CustomerInfo").click(timeout=3000)
        page.wait_for_timeout(500)
    except Exception:
        pass

    logger.info("  CRM scrape complete ✓")
    return crm


# ---------------------------------------------------------------------------
# Application File Download
# ---------------------------------------------------------------------------

def navigate_to_application_file(page: Page, policy_number: str) -> Optional[str]:
    """
    From a contact detail page: click the Files tab, find the Application file
    containing the policy number, click it, then click 'View / Print'.
    Returns the path of the downloaded file, or None.
    """
    # Dismiss any overlays/context menus/previews left from prior runs
    page.evaluate("""() => {
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
        const preview = document.querySelector('#clientinfo img[src*="DownloadQuickFile"]');
        if (preview) preview.remove();
        const menus = document.querySelectorAll('.context-menu, .dropdown-menu');
        menus.forEach(m => m.style.display = 'none');
    }""")
    page.keyboard.press("Escape")
    time.sleep(0.5)

    # --- Click the "Files" tab ---
    logger.info("--- Step: Clicking 'Files' tab ---")
    try:
        page.locator("#tab-FileManager").click(timeout=5000)
        logger.info("  Clicked 'Files' tab.")
    except Exception:
        page.evaluate("document.querySelector('#tab-FileManager').click()")
        logger.info("  Clicked 'Files' tab via JS.")

    # Wait for the file to appear
    logger.info(f"  Waiting for Application file with policy {policy_number} to appear...")

    try:
        # Use substring match on title attribute since the CRM truncates textContent
        locator = page.locator(f"div.ContactItem[title*='{policy_number}' i]")
        locator.first.wait_for(state="attached", timeout=20000)

        first_match = locator.first
        clicked_text = first_match.get_attribute("title")
        logger.info(f"  Found matching file item: '{clicked_text}'")

        first_match.click(force=True)
        time.sleep(1.5)

        # Wait for 'View / Print' context menu and click it
        try:
            download_action = None
            view_print = page.locator("a.context-download", has_text="View / Print").first
            try:
                view_print.wait_for(state="visible", timeout=3000)
                download_action = lambda: view_print.click(force=True)
            except Exception:
                fallback = page.locator("text=View / Print").first
                fallback.wait_for(state="visible", timeout=3000)
                download_action = lambda: fallback.click(force=True)

            logger.info("  Initiating download tracking...")
            with page.expect_download(timeout=15000) as download_info:
                download_action()

            download = download_info.value
            downloads_dir = os.path.expanduser("~/Downloads")
            filename = download.suggested_filename
            if not filename:
                filename = f"application_{policy_number}.pdf"

            filepath = os.path.join(downloads_dir, filename)
            logger.info(f"  Playwright intercepted download: {filename}")
            download.save_as(filepath)
            logger.info(f"  Saved file cleanly to: {filepath}")

            return filepath

        except Exception as e:
            logger.error(f"  Error handling download or clicking View / Print: {e}")
            return None

    except Exception as e:
        logger.error(f"  Error while searching and clicking file: {e}")
        return None
