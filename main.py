"""
Commission Review Automation — Main Entry Point

Reads a commission Excel workbook, processes each policy through the
full review pipeline (CRM → Application → Carrier → Comparison),
and displays results via a Rich TUI dashboard.

Usage:
    python main.py                          # Uses default path from .env
    python main.py commissions.xlsx         # Specify workbook path
    python main.py --policy POL1234567      # Single policy test mode
"""

import os
import sys

# --- Check Environment and Rerun in .venv if necessary ---
venv_python = os.path.join(os.path.dirname(__file__), ".venv", "bin", "python")
if os.path.exists(venv_python) and sys.executable != venv_python:
    # No print here, just switch as silently as possible or use basic print
    # print(f"Switching to the correct Python virtual environment: {venv_python}...")
    os.execv(venv_python, [venv_python] + sys.argv)

import logging
import json
import argparse
import subprocess
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright
from utils.logger import logger
from core.models import PolicyReview, CommissionRow, ReviewStatus
from core.excel_loader import load_commission_workbook, find_policy_column
from core.pipeline import review_policy
from scrapers.crm_scraper import launch_edge, ensure_crm_login
from tui.dashboard import (
    print_header,
    print_final_report,
    LiveDashboard,
    RichLogBuffer,
    console,
)

load_dotenv()

TEST_POLICY_NUMBER = os.getenv("TEST_POLICY_NUMBER")
COMMISSION_WORKBOOK = os.getenv("COMMISSION_WORKBOOK", "")


def run_single_policy(policy_number: str, use_tui: bool = False):
    """
    Test mode: review a single policy without an Excel workbook.
    Useful for development and debugging.
    """
    if use_tui:
        print_header()
        console.print(f"[bold yellow]Single Policy Mode:[/bold yellow] {policy_number}\n")
    else:
        logger.info(f"Single Policy Mode: {policy_number}")

    review = PolicyReview(
        policy_number=policy_number,
        agent_name="(test)",
    )
    reviews = [review]

    log_buffer = None
    if use_tui:
        # Set up log capture for the TUI
        log_buffer = RichLogBuffer()
        log_buffer.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s", datefmt="%H:%M:%S"))
        logger.addHandler(log_buffer)

    launch_edge()

    with sync_playwright() as p:
        browser, page = ensure_crm_login(p)

        if use_tui and log_buffer:
            with LiveDashboard(reviews, log_buffer) as dashboard:
                review_policy(
                    page=page,
                    review=review,
                    on_status_change=lambda r: dashboard.refresh(),
                )
        else:
            review_policy(page=page, review=review)

    if use_tui and log_buffer:
        # Remove the log buffer handler after we're done
        logger.removeHandler(log_buffer)
        print_final_report(reviews)
    else:
        # JSON Output
        print(json.dumps([r.to_raw_dict() for r in reviews], indent=2))


def run_workbook(workbook_path: str, use_tui: bool = False):
    """
    Production mode: process all policies from a commission workbook.
    """
    if use_tui:
        print_header()
    else:
        logger.info(f"Processing workbook: {workbook_path}")

    # Load policies from Excel
    agent_rows = load_commission_workbook(workbook_path)

    if not agent_rows:
        if use_tui:
            console.print("[red]No data found in workbook. Exiting.[/red]")
        else:
            logger.error("No data found in workbook. Exiting.")
        return

    # Build the review queue
    reviews = []
    for agent_name, rows in agent_rows:
        # Auto-detect the policy number column
        if rows:
            policy_col = find_policy_column(list(rows[0].keys()))
            if not policy_col:
                if use_tui:
                    console.print(f"[yellow]⚠ Could not find policy number column for agent '{agent_name}'. Skipping.[/yellow]")
                else:
                    logger.warning(f"Could not find policy number column for agent '{agent_name}'. Skipping.")
                continue

            for row in rows:
                policy_num = str(row.get(policy_col, "")).strip()
                if not policy_num:
                    continue

                commission = CommissionRow(
                    agent_name=agent_name,
                    policy_number=policy_num,
                    premium=row.get("Premium") or row.get("premium"),
                    carrier=row.get("Carrier") or row.get("carrier"),
                    insured_name=row.get("Insured Name") or row.get("Insured") or row.get("Name"),
                    raw_row=row,
                )

                review = PolicyReview(
                    policy_number=policy_num,
                    agent_name=agent_name,
                    commission=commission,
                )
                reviews.append(review)

    if not reviews:
        if use_tui:
            console.print("[red]No policies found in workbook after parsing. Exiting.[/red]")
        else:
            logger.error("No policies found in workbook after parsing. Exiting.")
        return

    if use_tui:
        console.print(f"[bold]Loaded {len(reviews)} policies across {len(agent_rows)} agents[/bold]\n")

    log_buffer = None
    if use_tui:
        # Set up log capture for the TUI
        log_buffer = RichLogBuffer()
        log_buffer.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s", datefmt="%H:%M:%S"))
        logger.addHandler(log_buffer)

    launch_edge()

    with sync_playwright() as p:
        browser, page = ensure_crm_login(p)

        if use_tui and log_buffer:
            with LiveDashboard(reviews, log_buffer) as dashboard:
                for review in reviews:
                    review_policy(
                        page=page,
                        review=review,
                        on_status_change=lambda r: dashboard.refresh(),
                    )
                    dashboard.refresh()
        else:
            for review in reviews:
                review_policy(page=page, review=review)

    if use_tui and log_buffer:
        logger.removeHandler(log_buffer)
        print_final_report(reviews)
    else:
        # JSON Output
        print(json.dumps([r.to_raw_dict() for r in reviews], indent=2))


def main():
    """Entry point — determine mode and run."""
    parser = argparse.ArgumentParser(description="Commission Review Automation")
    parser.add_argument("workbook", nargs="?", help="Path to commission Excel workbook")
    parser.add_argument("--policy", help="Single policy test mode")
    parser.add_argument("--tui", action="store_true", default=False, help="Enable Rich TUI dashboard")
    
    args = parser.parse_args()

    # Mode 1: Single policy from CLI
    if args.policy:
        run_single_policy(args.policy, use_tui=args.tui)
        return

    # Mode 2: Workbook path from CLI
    if args.workbook and args.workbook.endswith((".xlsx", ".xls")):
        run_workbook(args.workbook, use_tui=args.tui)
        return

    # Mode 3: Fall back to environment variables
    if COMMISSION_WORKBOOK and os.path.exists(COMMISSION_WORKBOOK):
        run_workbook(COMMISSION_WORKBOOK, use_tui=args.tui)
    elif TEST_POLICY_NUMBER:
        run_single_policy(TEST_POLICY_NUMBER, use_tui=args.tui)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
