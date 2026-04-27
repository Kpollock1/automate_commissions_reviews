import sys
import os
import json
from docling.document_converter import DocumentConverter

def main():
    if len(sys.argv) < 2:
        print("Error: Missing PDF path")
        sys.exit(1)
        
    pdf_path = sys.argv[1]
    if not os.path.exists(pdf_path):
        print(f"Error: PDF not found at {pdf_path}")
        sys.exit(1)
        
    try:
        converter = DocumentConverter()
        result = converter.convert(pdf_path)
        markdown_text = result.document.export_to_markdown()
        
        # Print the markdown text directly to stdout so the local runner can capture it
        print(markdown_text)
    except Exception as e:
        print(f"Error during remote docling conversion: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
