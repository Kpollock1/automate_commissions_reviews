import re
from typing import Dict, Optional
from utils.remote_runner import RemoteDoclingRunner
from parsers.base_parser import BaseParser

class CarrierBParser(BaseParser):
    def __init__(self):
        self.remote_runner = RemoteDoclingRunner()

    def parse(self, pdf_path: str) -> Dict[str, Optional[str]]:
        # Use remote runner for docling processing
        markdown_text = self.remote_runner.run_remote_conversion(pdf_path)
        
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

        # Safe extraction helper
        def extract_first(pattern, text):
            match = re.search(pattern, text, re.IGNORECASE)
            return match.group(1).strip() if match else None

        # 1. Policy Number
        # Found as "Policy Number _______ HP001401597" or "POLICY NUMBER: \n\n HP001401597"
        policy_match = re.search(r'POLICY NUMBER:\s*([\w\-]+)', markdown_text)
        if policy_match:
            parsed_data["policy_number"] = policy_match.group(1).strip()
        else:
            pol = extract_first(r'Policy Number[ _]+([A-Z0-9\-]+)', markdown_text)
            if pol:
                parsed_data["policy_number"] = pol

        # 2. Dates
        parsed_data["effective_date"] = extract_first(r'Policy Effective Date:\s*([\d/]+)', markdown_text)
        parsed_data["expiration_date"] = extract_first(r'Policy Expiration Date:\s*([\d/]+)', markdown_text)

        # 3. Physical Address
        parsed_data["physical_address"] = extract_first(r'LOCATION OF RESIDENCE PREMISES COVERED BY THIS POLICY:\s*([^\|]+?)\s*\|', markdown_text)

        # 4. Email and Phone (These appear in table rows like `| Email: | value |`)
        parsed_data["email"] = extract_first(r'\|\s*Email:\s*\|\s*([^\|]+?)\s*\|', markdown_text)
        parsed_data["phone"] = extract_first(r'\|\s*Phone:\s*\|\s*([^\|]+?)\s*\|', markdown_text)

        # 5. Year Built
        parsed_data["year_built"] = extract_first(r'\|\s*Year Built\s*\|\s*(\d{4})\s*\|', markdown_text)

        # Split into lines for more contextual parsing
        lines = [line.strip() for line in markdown_text.split('\n') if line.strip()]

        # 6. Applicant DOB, SSN, Employment
        # They exist in a table with headers: | APPLICANT'S OCCUPATION | MARITAL STATUS | DATE OF BIRTH | SOCIAL SECURITY # |
        for i, line in enumerate(lines):
            if ("DATE OF BIRTH" in line or "SOCIAL SECURITY" in line) and ("OCCUPATION" in line or "EMPLOYMENT" in line):
                # The data is usually 2 lines down due to table markdown separator |---|---|
                if i + 2 < len(lines):
                    data_line = lines[i + 2]
                    cols = [c.strip() for c in data_line.split('|')]
                    if len(cols) >= 5:
                        parsed_data["employment"] = cols[1] if cols[1] else None
                        parsed_data["dob"] = cols[3] if cols[3] else None
                        parsed_data["ssn"] = cols[4] if cols[4] else None
                
                if i + 4 < len(lines) and "CO-APPLICANT" in lines[i + 3]:
                    co_data_line = lines[i + 4]
                    cols = [c.strip() for c in co_data_line.split('|')]
                    if len(cols) >= 5:
                        parsed_data["secondary_dob"] = cols[3] if cols[3] else None
                        parsed_data["secondary_ssn"] = cols[4] if cols[4] else None
                break

        # 7. Additional Interests
        interest_name = None
        loan_number = None
        for i, line in enumerate(lines):
            if "ADDITIONAL INTERESTS" in line:
                for j in range(i + 1, min(i + 15, len(lines))):
                    if "Name" in lines[j] and "|" in lines[j]:
                        interest_name = extract_first(r'\|\s*Name\s*\|\s*([^\|]+?)\s*\|', lines[j])
                    if "Loan Number" in lines[j] and "|" in lines[j]:
                        loan_number = extract_first(r'\|\s*Loan Number.*\|\s*([^\|]+?)\s*\|', lines[j])
                break
                
        if interest_name:
            if loan_number:
                parsed_data["additional_interests"] = f"{interest_name} (Loan: {loan_number})"
            else:
                parsed_data["additional_interests"] = interest_name

        # 8. Mailing Address
        # Found by scanning the APPLICANT NAME AND MAILING ADDRESS table columns
        for i, line in enumerate(lines):
            if "APPLICANT NAME AND MAILING ADDRESS" in line:
                # Need to read down rows. The values are in the first or second column.
                # Address usually right above Email:/Phone: lines.
                address_parts = []
                names = []
                for j in range(i+2, min(i+10, len(lines))):
                    row = lines[j]
                    if "Email:" in row or "Phone:" in row:
                        break
                    cols = [c.strip() for c in row.split('|')]
                    if len(cols) > 1 and cols[1]:
                        text = cols[1]
                        # Don't grab name if possible, just look for digits
                        if re.search(r'\d', text) and text not in address_parts:
                            address_parts.append(text)
                        elif not re.search(r'\d', text) and text not in names:
                            names.append(text)
                if address_parts:
                    parsed_data["mailing_address"] = ", ".join(address_parts)
                if len(names) > 1:
                    parsed_data["secondary_name"] = names[1]
                break

        # Fallback mailing address: if it's the same as physical
        if not parsed_data["mailing_address"] and parsed_data["physical_address"]:
            parsed_data["mailing_address"] = parsed_data["physical_address"]
            
        return parsed_data
