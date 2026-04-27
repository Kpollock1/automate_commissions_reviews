# Commission Review Automation

**Automated policy data validation across CRM, application PDFs, and carrier portals.**

This tool automates the tedious manual process of reviewing insurance commission data by cross-referencing information across three independent sources — identifying discrepancies in real-time via a live terminal dashboard.

---

## 🎯 What It Does

Insurance agencies must verify that policy data is consistent across:

1. **CRM** — the agency's internal contact/policy management system
2. **Application PDF** — the signed application submitted by the insured
3. **Carrier Portal** — the insurance carrier's agent-facing platform

Manually comparing these three sources for every policy is slow, error-prone, and mind-numbing. This tool automates the entire workflow:

```
Excel Workbook (policy list)
        │
        ▼
┌─────────────────────────────────────────────┐
│  For each policy:                           │
│                                             │
│  1. Search CRM → Extract contact/policy data│
│  2. Download application PDF → Parse fields │
│  3. Log into carrier portal → Scrape data   │
│  4. Compare all three sources               │
│  5. Flag discrepancies by severity          │
└─────────────────────────────────────────────┘
        │
        ▼
  Live TUI Dashboard + JSON Report + Evidence Files
```

---

## 🏗️ Architecture

```
.
├── main.py                    # Entry point — CLI arg parsing, mode selection
├── core/
│   ├── models.py              # Dataclasses: CRMData, ApplicationData, CarrierData, Discrepancy
│   ├── pipeline.py            # Orchestrator: CRM → App → Carrier → Compare
│   └── excel_loader.py        # Commission workbook parser (xlsx → policy list)
├── scrapers/
│   ├── crm_scraper.py         # CRM scraper (Playwright + Edge CDP)
│   └── carriers/
│       ├── base_carrier.py    # Abstract base for carrier portal scrapers
│       ├── carrier_a.py       # Carrier A portal scraper
│       └── carrier_b.py       # Carrier B portal scraper (scaffold)
├── parsers/
│   ├── base_parser.py         # Abstract base for PDF parsers
│   ├── carrier_a.py           # Carrier A application PDF parser (Docling OCR)
│   └── carrier_b.py           # Carrier B application PDF parser
├── analyzer/
│   ├── rules_engine.py        # Comparison logic + discrepancy detection
│   └── ai_inspector.py        # Future: local LLM document analysis (stub)
├── tui/
│   └── dashboard.py           # Rich-based live terminal dashboard
├── utils/
│   ├── logger.py              # Rotating file + stderr logging
│   └── remote_runner.py       # SSH-based remote PDF→Markdown conversion
└── remote/
    └── remote_docling_processor.py  # Runs on remote server (Docling OCR)
```

---

## ⚙️ Tech Stack

| Component | Technology |
|---|---|
| Browser Automation | [Playwright](https://playwright.dev/) via Edge CDP (Chrome DevTools Protocol) |
| PDF Parsing | [Docling](https://github.com/DS4SD/docling) (OCR + PDF → Markdown) |
| Terminal UI | [Rich](https://github.com/Textualize/rich) (Live dashboard, tables, panels) |
| Remote Processing | SSH via [Paramiko](https://www.paramiko.org/) (offload OCR to a GPU server) |
| Data Layer | Python dataclasses with typed fields |
| Excel I/O | [openpyxl](https://openpyxl.readthedocs.io/) |

---

## 🚀 Getting Started

### Prerequisites

- Python 3.10+
- Microsoft Edge (for CDP-based browser automation)
- A remote server with [Docling](https://github.com/DS4SD/docling) installed (for PDF OCR)

### Installation

```bash
# Clone the repo
git clone https://github.com/your-username/automate_commission_reviews.git
cd automate_commission_reviews

# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
playwright install chromium

# Configure environment
cp .env.example .env
# Edit .env with your portal credentials and remote server details
```

### Usage

```bash
# Process a full commission workbook
python main.py commissions.xlsx --tui

# Test with a single policy
python main.py --policy POL1234567

# Headless mode (JSON output to stdout, logs to stderr)
python main.py commissions.xlsx 2>logs.txt | jq .
```

---

## 📊 Output Modes

### Live TUI Dashboard (`--tui`)

A real-time Rich terminal dashboard showing:
- Progress table with status icons for each policy
- Scrolling log panel
- Final summary with discrepancy counts and evidence file paths

### JSON Mode (default)

Clean JSON output to `stdout` for piping into other tools:
```json
[
  {
    "policy_number": "POL1234567",
    "agent_name": "Agent Name",
    "crm": { ... },
    "application": { ... },
    "carrier": { ... }
  }
]
```

---

## 🔍 Discrepancy Detection

The rules engine compares fields across all three data sources and flags issues by severity:

| Level | Example |
|---|---|
| **CRITICAL** | Phone number mismatch between CRM and Application |
| **WARNING** | Policyholder is married but no additional contacts listed |
| **INFO** | Minor formatting differences in addresses |

---

## 🧩 Adding a New Carrier

1. **Parser**: Create `parsers/your_carrier.py` extending `BaseParser`
2. **Scraper**: Create `scrapers/carriers/your_carrier.py` extending `BaseCarrierScraper`
3. **Register**: Add detection logic in `core/pipeline.py` → `_get_pdf_parser()` and `_get_carrier_scraper()`

---

## 📝 License

This project is provided for educational and portfolio purposes.
