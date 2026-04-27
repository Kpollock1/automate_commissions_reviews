"""
AI Inspector — future hook for local LLM analysis.

This module will handle sending unstructured documents (Wind Mitigation
Reports, 4-Point Inspections) to a local AI model (Nemotron/Gemma)
running on the Fedora laptop for complex extraction.

Currently a stub. The interface is defined so the pipeline can
reference it without breaking when the implementation is added later.
"""

from typing import Dict, Optional
from utils.logger import logger


class AIInspector:
    """
    Interface for local AI-powered document analysis.

    Future implementation will:
    1. Send raw text/images to Ollama/vLLM on the Fedora laptop
    2. Ask structured questions about Wind Mitigation and 4-Point reports
    3. Return extracted insights (roof age, shingle condition, etc.)
    """

    def __init__(self):
        self.enabled = False
        # Future: configure endpoint, model name, etc.
        # self.endpoint = os.getenv("AI_ENDPOINT", "http://localhost:11434")
        # self.model = os.getenv("AI_MODEL", "nemotron")

    def analyze_wind_mitigation(self, pdf_path: str) -> Dict[str, Optional[str]]:
        """
        Extract structured data from a Wind Mitigation report.

        Future fields to extract:
        - roof_covering
        - roof_deck_attachment
        - roof_to_wall_connection
        - roof_geometry
        - secondary_water_resistance
        - opening_protection

        Returns a dict of extracted fields.
        """
        logger.warning("AI Inspector: Wind Mitigation analysis not yet implemented")
        return {}

    def analyze_four_point(self, pdf_path: str) -> Dict[str, Optional[str]]:
        """
        Extract structured data from a 4-Point Inspection report.

        Future fields to extract:
        - roof_type
        - roof_age
        - roof_condition
        - electrical_type
        - plumbing_type
        - hvac_type
        - hvac_age
        - water_heater_age

        Returns a dict of extracted fields.
        """
        logger.warning("AI Inspector: 4-Point Inspection analysis not yet implemented")
        return {}

    def ask(self, document_text: str, question: str) -> str:
        """
        Generic Q&A against a document's text using the local LLM.
        Useful for ad-hoc questions during review.

        Returns the model's response as a string.
        """
        logger.warning("AI Inspector: Generic Q&A not yet implemented")
        return ""
