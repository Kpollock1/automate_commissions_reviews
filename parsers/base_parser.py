import abc
from typing import Dict, Optional

class BaseParser(abc.ABC):
    @abc.abstractmethod
    def parse(self, pdf_path: str) -> Dict[str, Optional[str]]:
        """
        Parses a PDF file and returns a uniform dictionary containing:
        - policy_number
        - effective_date
        - expiration_date
        - mailing_address
        - phone
        - email
        - ssn
        - employment
        - dob
        - physical_address
        - additional_interests
        - year_built
        - secondary_name
        - secondary_dob
        - secondary_ssn
        - secondary_phone
        - secondary_email
        """
        pass
