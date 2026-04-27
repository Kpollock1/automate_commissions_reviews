"""
Excel workbook loader for commission review input.

Expects an .xlsx file where each sheet is named after an agent
and contains rows of commission line items with policy numbers.
"""

import os
from typing import List, Tuple
from utils.logger import logger

try:
    import openpyxl
except ImportError:
    openpyxl = None
    logger.warning("openpyxl not installed. Excel loading will not work. Run: pip install openpyxl")


def load_commission_workbook(filepath: str) -> List[Tuple[str, List[dict]]]:
    """
    Load a commission Excel workbook.

    Returns a list of (agent_name, rows) tuples.
    Each row is a dict mapping column headers → cell values.

    The workbook is expected to have:
      - One sheet per agent (sheet name = agent name)
      - A header row in row 1
      - Data rows starting at row 2
    """
    if openpyxl is None:
        raise ImportError("openpyxl is required. Install it with: pip install openpyxl")

    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Commission workbook not found: {filepath}")

    logger.info(f"Loading commission workbook: {filepath}")
    wb = openpyxl.load_workbook(filepath, data_only=True)

    results = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        agent_name = sheet_name.strip()

        # Read headers from row 1
        headers = []
        for cell in ws[1]:
            headers.append(str(cell.value).strip() if cell.value else f"col_{cell.column}")

        # Read data rows
        rows = []
        for row in ws.iter_rows(min_row=2, values_only=True):
            # Skip completely empty rows
            if all(v is None for v in row):
                continue

            row_dict = {}
            for idx, value in enumerate(row):
                if idx < len(headers):
                    row_dict[headers[idx]] = value

            rows.append(row_dict)

        if rows:
            logger.info(f"  Agent '{agent_name}': {len(rows)} commission rows")
            results.append((agent_name, rows))
        else:
            logger.info(f"  Agent '{agent_name}': empty sheet, skipping")

    wb.close()
    logger.info(f"Loaded {sum(len(r) for _, r in results)} total rows across {len(results)} agents")
    return results


def find_policy_column(headers: List[str]) -> str:
    """
    Heuristic to find which column header contains the policy number.
    Looks for common names like 'Policy Number', 'Policy #', 'Policy No', etc.
    """
    candidates = ["policy number", "policy #", "policy no", "policy_number", "policynumber", "policy"]
    headers_lower = [h.lower() for h in headers]

    for candidate in candidates:
        for i, h in enumerate(headers_lower):
            if candidate in h:
                return headers[i]

    # Fallback: return None and let the caller decide
    return None
