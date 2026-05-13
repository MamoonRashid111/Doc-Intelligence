# pdf_extractor.py

import fitz

def extract_text_from_pdf(pdf_bytes):

    try:

        doc = fitz.open(
            stream=pdf_bytes,
            filetype="pdf"
        )

        text = ""

        for page in doc:
            text += page.get_text()

        doc.close()

        return text.strip()

    except Exception as e:

        return f"Error extracting text from PDF: {str(e)}"