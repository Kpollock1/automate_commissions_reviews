"""
Rich-based TUI dashboard for commission review progress.

Displays:
  - A live progress table showing each policy's status
  - A scrolling log panel
  - A final summary of discrepancies with evidence file paths

Uses Rich's Live display for real-time updates.
Can be upgraded to a full Textual app later if needed.
"""

import logging
from typing import List

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.layout import Layout
from rich.live import Live
from rich.text import Text
from rich import box

from core.models import PolicyReview, ReviewStatus, DiscrepancyLevel


console = Console()


# ---------------------------------------------------------------------------
# Rich Log Handler — captures log output for display in the TUI
# ---------------------------------------------------------------------------

class RichLogBuffer(logging.Handler):
    """Logging handler that stores recent log lines for TUI display."""

    def __init__(self, max_lines: int = 50):
        super().__init__()
        self.max_lines = max_lines
        self.lines: List[str] = []

    def emit(self, record):
        msg = self.format(record)
        self.lines.append(msg)
        if len(self.lines) > self.max_lines:
            self.lines = self.lines[-self.max_lines:]

    def get_text(self) -> str:
        return "\n".join(self.lines[-30:])  # Show the last 30 lines


# ---------------------------------------------------------------------------
# Table Renderers
# ---------------------------------------------------------------------------

def build_progress_table(reviews: List[PolicyReview]) -> Table:
    """Build a Rich table showing the status of each policy review."""
    table = Table(
        title="Commission Review Progress",
        box=box.ROUNDED,
        title_style="bold cyan",
        header_style="bold white on dark_blue",
        border_style="blue",
        expand=True,
    )

    table.add_column("Status", justify="center", width=4)
    table.add_column("Policy #", style="bold", min_width=14)
    table.add_column("Agent", min_width=16)
    table.add_column("Phase", min_width=18)
    table.add_column("Issues", justify="center", width=6)

    status_styles = {
        ReviewStatus.QUEUED: "dim",
        ReviewStatus.EXTRACTING_CRM: "yellow",
        ReviewStatus.DOWNLOADING_APP: "yellow",
        ReviewStatus.PARSING_APP: "yellow",
        ReviewStatus.SCRAPING_CARRIER: "yellow",
        ReviewStatus.COMPARING: "cyan",
        ReviewStatus.CLEAN: "green",
        ReviewStatus.DISCREPANCY: "red bold",
        ReviewStatus.ERROR: "red",
    }

    for r in reviews:
        style = status_styles.get(r.status, "")
        issue_count = str(len(r.discrepancies)) if r.discrepancies else "-"
        issue_style = "red bold" if r.discrepancies else "dim"

        table.add_row(
            r.status_icon,
            r.policy_number,
            r.agent_name,
            Text(r.status.value.replace("_", " ").title(), style=style),
            Text(issue_count, style=issue_style),
        )

    return table


def build_summary_table(reviews: List[PolicyReview]) -> Table:
    """Build a Rich table summarizing all discrepancies found."""
    table = Table(
        title="Discrepancy Summary",
        box=box.DOUBLE_EDGE,
        title_style="bold red",
        header_style="bold white on dark_red",
        border_style="red",
        expand=True,
    )

    table.add_column("Policy #", style="bold", min_width=14)
    table.add_column("Field", min_width=16)
    table.add_column("Level", justify="center", width=10)
    table.add_column("Source A", min_width=12)
    table.add_column("Value A", min_width=18)
    table.add_column("Source B", min_width=12)
    table.add_column("Value B", min_width=18)
    table.add_column("Note")

    level_styles = {
        DiscrepancyLevel.INFO: "blue",
        DiscrepancyLevel.WARNING: "yellow",
        DiscrepancyLevel.CRITICAL: "red bold",
    }

    for review in reviews:
        for d in review.discrepancies:
            style = level_styles.get(d.level, "")
            table.add_row(
                review.policy_number,
                d.field_name,
                Text(d.level.value.upper(), style=style),
                d.source_a,
                d.value_a or "",
                d.source_b,
                d.value_b or "",
                d.note,
            )

    return table


def build_evidence_table(reviews: List[PolicyReview]) -> Table:
    """Build a table showing file paths to evidence screenshots and PDFs."""
    table = Table(
        title="Evidence Files",
        box=box.SIMPLE,
        title_style="bold green",
        header_style="bold",
        expand=True,
    )

    table.add_column("Policy #", style="bold", min_width=14)
    table.add_column("CRM Screenshot")
    table.add_column("Carrier Screenshot")
    table.add_column("Application PDF")

    for r in reviews:
        crm_path = r.crm.screenshot_path if r.crm and r.crm.screenshot_path else "-"
        carrier_path = r.carrier.screenshot_path if r.carrier and r.carrier.screenshot_path else "-"
        app_path = r.application.pdf_path if r.application and r.application.pdf_path else "-"

        table.add_row(r.policy_number, crm_path, carrier_path, app_path)

    return table


# ---------------------------------------------------------------------------
# Dashboard Functions
# ---------------------------------------------------------------------------

def print_header():
    """Print the application header."""
    console.print(
        Panel(
            "[bold cyan]Commission Review Automation[/bold cyan]\n"
            "[dim]Comparing CRM • Application • Carrier Portal[/dim]",
            border_style="bright_blue",
            padding=(1, 2),
        )
    )


def print_final_report(reviews: List[PolicyReview]):
    """Print the final summary report after all reviews are complete."""
    console.print()

    # Stats
    total = len(reviews)
    clean = sum(1 for r in reviews if r.status == ReviewStatus.CLEAN)
    issues = sum(1 for r in reviews if r.status == ReviewStatus.DISCREPANCY)
    errors = sum(1 for r in reviews if r.status == ReviewStatus.ERROR)

    stats_text = (
        f"[bold]Total Policies:[/bold] {total}  |  "
        f"[green]Clean:[/green] {clean}  |  "
        f"[red]Discrepancies:[/red] {issues}  |  "
        f"[yellow]Errors:[/yellow] {errors}"
    )
    console.print(Panel(stats_text, title="Results", border_style="cyan"))

    # Discrepancy details
    reviews_with_issues = [r for r in reviews if r.discrepancies]
    if reviews_with_issues:
        console.print(build_summary_table(reviews))
    else:
        console.print("[bold green]✅ All policies are clean — no discrepancies found![/bold green]")

    # Evidence files
    console.print()
    console.print(build_evidence_table(reviews))

    # Error details
    reviews_with_errors = [r for r in reviews if r.status == ReviewStatus.ERROR]
    if reviews_with_errors:
        console.print()
        error_table = Table(title="Errors", box=box.SIMPLE, title_style="bold yellow")
        error_table.add_column("Policy #", style="bold")
        error_table.add_column("Error Message", style="red")
        for r in reviews_with_errors:
            error_table.add_row(r.policy_number, r.error_message or "Unknown error")
        console.print(error_table)


class LiveDashboard:
    """
    Context manager that provides a Rich Live display for real-time updates.

    Usage:
        with LiveDashboard(reviews) as dashboard:
            for review in reviews:
                # ... pipeline work ...
                dashboard.refresh()
    """

    def __init__(self, reviews: List[PolicyReview], log_buffer: RichLogBuffer):
        self.reviews = reviews
        self.log_buffer = log_buffer
        self.live: Live = None

    def _build_layout(self) -> Layout:
        layout = Layout()
        layout.split_column(
            Layout(name="progress", ratio=2),
            Layout(name="logs", ratio=1),
        )
        layout["progress"].update(build_progress_table(self.reviews))
        layout["logs"].update(
            Panel(
                self.log_buffer.get_text(),
                title="Log Output",
                border_style="dim",
                height=15,
            )
        )
        return layout

    def __enter__(self):
        self.live = Live(
            self._build_layout(),
            console=console,
            refresh_per_second=4,
            transient=True,  # Replace the live display with final output when done
        )
        self.live.__enter__()
        return self

    def __exit__(self, *args):
        if self.live:
            self.live.__exit__(*args)

    def refresh(self):
        """Update the live display with current state."""
        if self.live:
            self.live.update(self._build_layout())
