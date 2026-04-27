import re
from typing import Dict, Optional
from utils.remote_runner import RemoteDoclingRunner
from parsers.base_parser import BaseParser

class CarrierAParser(BaseParser):
    def __init__(self):
        self.remote_runner = RemoteDoclingRunner()

    def parse(self, pdf_path: str) -> Dict[str, Optional[str]]:
        # Use remote runner for docling processing
        markdown_text = self.remote_runner.run_remote_conversion(pdf_path)
        
        # Split by lines and remove completely empty ones, keeping non-empty ones
        lines = [line.strip() for line in markdown_text.split('\n') if line.strip()]
        
        parsed_data = {
            "policy_number": None,
            "effective_date": None,
            "expiration_date": None,
            "mailing_address": None,
            "phone": None,
            "email": None,
            "ssn": None,
            "employment": None,
            "dob": None,
            "physical_address": None,
            "additional_interests": None,
            "year_built": None,
            "secondary_name": None,
            "secondary_dob": None,
            "secondary_ssn": None,
            "secondary_phone": None,
            "secondary_email": None
        }

        # Patterns
        ssn_pattern = re.compile(r'\b\d{3}-\d{2}-\d{4}\b')
        date_pattern = re.compile(r'(\d{2}/\d{2}/\d{4})\s+\d{1,2}:\d{2}\s+(?:a\.m\.|p\.m\.|AM|PM|UTC)', re.IGNORECASE)
        policy_pattern = re.compile(r'\b(AGH\d+)\b')
        year_pattern = re.compile(r'\b(19|20)\d{2}\b')

        dates_found = []
        loan_number = None
        interest_name = None
        applicant_name = None

        for i, line in enumerate(lines):
            # Identify Applicant Name (usually right before DOB)
            if "Date of Birth:" in line and i > 0:
                if not applicant_name:
                    applicant_name = lines[i - 1]
                elif not parsed_data["secondary_name"] and lines[i - 1] != applicant_name:
                    parsed_data["secondary_name"] = lines[i - 1]

            # ... existing logic ...
            if not parsed_data["policy_number"]:
                policy_match = policy_pattern.search(line)
                if policy_match:
                    parsed_data["policy_number"] = policy_match.group(1)

            # Dates
            date_matches = date_pattern.findall(line)
            dates_found.extend(date_matches)

            # Phone & Mailing Address
            if "Mobile Phone:" in line and not parsed_data["phone"]:
                if i + 1 < len(lines):
                    parsed_data["phone"] = lines[i + 1]
                    if i >= 2 and not parsed_data["mailing_address"]:
                        parsed_data["mailing_address"] = f"{lines[i - 2]}, {lines[i - 1]}"

            # Email
            if "Email Address:" in line and not parsed_data["email"]:
                if i + 1 < len(lines):
                    parsed_data["email"] = lines[i + 1]
            
            # Date of Birth
            if "Date of Birth:" in line:
                if not parsed_data["dob"]:
                    if i + 1 < len(lines):
                        parsed_data["dob"] = lines[i + 1]
                elif not parsed_data["secondary_dob"]:
                    if i + 1 < len(lines):
                        # Ensure we aren't just reading a duplicated primary DOB line
                        if lines[i + 1] != parsed_data["dob"]:
                            parsed_data["secondary_dob"] = lines[i + 1]

            # Year of Construction
            if "Year of Construction:" in line and not parsed_data["year_built"]:
                for j in range(i+1, min(i+50, len(lines))):
                    if lines[j].isdigit() and len(lines[j]) == 4:
                        parsed_data["year_built"] = lines[j]
                        break

            # Additional Interests (Mortgagee)
            if "ADDITIONAL INTEREST(S)" in line:
                temp_loan = None
                temp_name = None
                # Search across a larger range, filtering out labels
                for j in range(i + 1, min(i + 40, len(lines))):
                    curr = lines[j]
                    if curr.isdigit() and len(curr) >= 8:
                        temp_loan = curr
                        # The name is almost always the very next non-empty line in the Docling MD
                        if j + 1 < len(lines):
                            potential = lines[j+1]
                            if applicant_name and applicant_name in potential:
                                continue # Skip applicant
                            if len(potential) > 4 and "Mortgage" in potential or "Bank" in potential or "Home" in potential:
                                temp_name = potential
                                break
                            # If it looks like a name but doesn't have keywords, take it if it's not a label
                            if ":" not in potential and len(potential) > 5:
                                temp_name = potential
                                break
                
                if temp_name:
                    parsed_data["additional_interests"] = f"{temp_name} (Loan: {temp_loan})" if temp_loan else temp_name

            # SSN
            ssn_match = ssn_pattern.search(line)
            if ssn_match:
                val = ssn_match.group(0)
                if not parsed_data["ssn"]:
                    parsed_data["ssn"] = val
                elif not parsed_data["secondary_ssn"] and val != parsed_data["ssn"]:
                    parsed_data["secondary_ssn"] = val

        # Post-process Physical Address
        # We want the FULL line that starts with a number and has City, FL Zip
        carrier_keywords = ["Insurance Co", "PO BOX", "PO Box", "Suite 600"]
        for line in lines:
            # Look for: Start with digits, contains a comma, has 'FL' and a zip code
            if re.search(r'^\d+.*,.*FL \d{5}', line) and not any(k in line for k in carrier_keywords):
                parsed_data["physical_address"] = line
                break
        
        # Fallback if the above fails (e.g. if the street and city are on separate lines in the MD)
        if not parsed_data["physical_address"]:
            for i, line in enumerate(lines):
                if re.search(r',.*FL \d{5}', line) and not any(k in line for k in carrier_keywords):
                    # Check if the previous line looks like a street (ends in DR, Dr, Ave, St, etc)
                    if i > 0 and re.search(r'\b(Dr|DR|Ave|AVE|St|ST|Rd|RD|Blvd|BLVD|Ln|LN)\b', lines[i-1]):
                        parsed_data["physical_address"] = f"{lines[i-1]}, {line}"
                    else:
                        parsed_data["physical_address"] = line
                    break

        # Post-process Dates
        if len(dates_found) >= 2:
            parsed_data["effective_date"] = dates_found[0]
            parsed_data["expiration_date"] = dates_found[1]

        if loan_number and interest_name:
            parsed_data["additional_interests"] = f"{interest_name} (Loan: {loan_number})"
        elif interest_name:
            parsed_data["additional_interests"] = interest_name

        return parsed_data

class CarrierAHTMLParser:
    """Parser for Markdown generated from carrier portal HTML snapshots."""
    
    def parse(self, markdown_text: str) -> Dict[str, Optional[str]]:
        lines = [line.strip() for line in markdown_text.split('\n') if line.strip()]
        
        parsed_data = {
            "insured_name": None,
            "policy_number": None,
            "effective_date": None,
            "expiration_date": None,
            "status": None,
            "insured_dob": None,
            "mailing_address": None,
            "prior_address": None,
            "dwelling_address": None,
            "construction_type": None,
            "occupancy": None,
            "balance_due": None,
            "billing_address": None,
            "resided_less_than_2_years": None
        }

        def get_value_for_label(label: str) -> Optional[str]:
            label_lower = label.lower().strip()
            for i, line in enumerate(lines):
                # 1. Check for label in a table row | Label | Value |
                if "|" in line:
                    cells = [c.strip() for c in line.split("|") if c.strip()]
                    for j, cell in enumerate(cells):
                        # Match label (case insensitive, allow * or :)
                        clean_cell = cell.lower().replace("*", "").replace(":", "").strip()
                        if clean_cell == label_lower or clean_cell.startswith(label_lower):
                            if j + 1 < len(cells):
                                return cells[j+1]
                
                # 2. Check for label as a standalone line (fallback)
                clean_line = line.lower().replace("*", "").replace(":", "").strip()
                if clean_line == label_lower:
                    for k in range(i + 1, min(i + 5, len(lines))):
                        val = lines[k]
                        if val and "|" not in val and ":" not in val:
                            return val
            return None

        # 1. Header Info
        parsed_data["insured_name"] = get_value_for_label("Insured")
        
        # Policy Number extraction
        policy_match = re.search(r'\b(AGH\d+-\d+)\b', markdown_text)
        if not policy_match:
             policy_match = re.search(r'\b(AGH\d+)\b', markdown_text)
        if policy_match:
            parsed_data["policy_number"] = policy_match.group(1)

        # Dates (Policy Term)
        term_text = get_value_for_label("Policy Term")
        if term_text:
            date_matches = re.findall(r'\d{2}/\d{2}/\d{4}', term_text)
            if len(date_matches) >= 2:
                parsed_data["effective_date"] = date_matches[0]
                parsed_data["expiration_date"] = date_matches[1]

        # 2. Policy Tab Info
        parsed_data["insured_dob"] = get_value_for_label("DOB")
        if not parsed_data["insured_dob"]:
            parsed_data["insured_dob"] = get_value_for_label("Date of Birth")
            
        parsed_data["status"] = get_value_for_label("Policy Status")
        
        # Residency Question
        residency_q = "Has the Insured resided at the risk address for less than 2 years?"
        parsed_data["resided_less_than_2_years"] = get_value_for_label(residency_q)

        # Address logic (Complex table structure)
        def find_address_block(label_header: str) -> Optional[str]:
            for i, line in enumerate(lines):
                if label_header.lower() in line.lower() and "|" in line:
                    address_part = None
                    city_part = None
                    for j in range(i + 1, min(i + 20, len(lines))):
                        l = lines[j].lower()
                        # Case 1: Standard Address row
                        if "| address*" in l:
                            cells = [c.strip() for c in lines[j].split("|") if c.strip()]
                            if len(cells) > 1: address_part = cells[1]
                        
                        # Case 2: City/State/Zip row
                        if "city*" in l and "state*" in l and "zip*" in l:
                            cells = [c.strip() for c in lines[j].split("|") if c.strip()]
                            if len(cells) > 1: city_part = cells[1]
                        
                        # Case 3: Lookup Address (Dwelling/Prior)
                        if "lookup address" in l or ("number*" in l and "street*" in l):
                            if j + 2 < len(lines):
                               # Row after the header row has the data
                               next_cells = [c.strip() for c in lines[j+2].split("|") if c.strip()]
                               # Typically: [Empty, Number, Dir, Street, Suffix, ...]
                               # Looking at markdown line 148: | | 806 | | Brook Forest | Dr | ...
                               relevant = [c for c in next_cells if c]
                               if len(relevant) >= 2:
                                   address_part = " ".join(relevant[:3]) # Number + Street + Suffix/Type
                        
                        if address_part and city_part:
                            # Clean up city_part redundancy (e.g. "Saint Johns , Saint Johns , Florida")
                            city_part = city_part.replace(" , ", ", ")
                            parts = [p.strip() for p in city_part.split(",")]
                            if len(parts) > 1 and parts[0] == parts[1]:
                                city_part = ", ".join(parts[1:])
                            
                            if "Select One" in city_part:
                                city_match = re.search(r'^([A-Za-z\s]+)\s+Select One', city_part)
                                if city_match:
                                    city_name = city_match.group(1).strip()
                                    zip_match = re.search(r'Florida\s+(\d{5}-\d{4}|\d{5})', city_part)
                                    if zip_match:
                                        city_part = f"{city_name}, FL {zip_match.group(1)}"
                            return f"{address_part}, {city_part}"
            return None

        parsed_data["mailing_address"] = find_address_block("Mailing Address")
        parsed_data["prior_address"] = find_address_block("Prior Address")
        parsed_data["billing_address"] = find_address_block("Billing Address")

        # 3. Dwelling info
        parsed_data["dwelling_address"] = find_address_block("Dwelling Information")
        if not parsed_data["dwelling_address"]:
             if parsed_data["occupancy"] == "Owner Occupied":
                 parsed_data["dwelling_address"] = parsed_data["mailing_address"]

        parsed_data["occupancy"] = get_value_for_label("Occupancy")

        # 4. Billing info
        # Extract payoff as the primary balance source if it's there
        payoff = get_value_for_label("Payoff")
        if payoff:
             parsed_data["balance_due"] = "0.00" if payoff == ".00" else payoff
        else:
             balance = get_value_for_label("Current Due")
             if not balance or balance == ".00":
                 balance = get_value_for_label("Amount Due")
             parsed_data["balance_due"] = "0.00" if balance == ".00" else balance

        # Refine Billing Status
        billing_status = get_value_for_label("Status")
        if billing_status and ("Direct Bill" in billing_status or "Mortgagee" in billing_status):
            if parsed_data["status"] and parsed_data["status"] != "N/A":
                parsed_data["status"] += f" | {billing_status}"
            else:
                parsed_data["status"] = billing_status

        return parsed_data
