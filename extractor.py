import io
import re
from pypdf import PdfReader

DEPARTMENT_ROUTING = {
    "Aadhaar Card": {
        "authority": "Unique Identification Authority of India (UIDAI)",
        "verifier_id": "DDAMS-UIDAI-VERIFY-01",
        "verifier_name": "UIDAI Verification Node"
    },
    "PAN Card": {
        "authority": "Income Tax Department, Government of India",
        "verifier_id": "DDAMS-ITD-VERIFY-02",
        "verifier_name": "Income Tax Verification Cell"
    },
    "Driving Licence": {
        "authority": "Regional Transport Office (RTO)",
        "verifier_id": "DDAMS-RTO-VERIFY-03",
        "verifier_name": "RTO Transport Node"
    },
    "Passport": {
        "authority": "Ministry of External Affairs, Government of India",
        "verifier_id": "DDAMS-MEA-VERIFY-04",
        "verifier_name": "Passport Seva Verification Node"
    },
    "Voter ID Card": {
        "authority": "Election Commission of India",
        "verifier_id": "DDAMS-ECI-VERIFY-05",
        "verifier_name": "ECI Electoral Verification Cell"
    },
    "School Marksheet": {
        "authority": "Central Board of Secondary Education (CBSE)",
        "verifier_id": "DDAMS-CBSE-VERIFY-06",
        "verifier_name": "Academic Board Verification Cell"
    },
    "University Degree": {
        "authority": "University of Delhi (DU)",
        "verifier_id": "DDAMS-UNIV-VERIFY-07",
        "verifier_name": "Higher Education Verification Node"
    },
    "Student Identity Card": {
        "authority": "Indira Gandhi National Open University (IGNOU)",
        "verifier_id": "DDAMS-IGNOU-VERIFY-08",
        "verifier_name": "IGNOU Student Verification Node"
    },
    "Vehicle RC": {
        "authority": "Ministry of Road Transport & Highways (MORTH)",
        "verifier_id": "DDAMS-MORTH-VERIFY-09",
        "verifier_name": "MORTH Vehicle Registry Cell"
    },
    "APAAR / ABC Academic ID": {
        "authority": "Ministry of Education, Government of India",
        "verifier_id": "DDAMS-ABC-VERIFY-10",
        "verifier_name": "National Academic Depository Cell"
    }
}

def extract_field(pattern, text):
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return "N/A"
    raw_val = match.group(1).strip()
    delimiters = [
        r"Authority\s*Name\s*:", r"Unique\s*ID\s*:", r"Holder\s*Name\s*:",
        r"Father['’]s\s*Name\s*:", r"Mother['’]s\s*Name\s*:", r"Guardian\s*Name\s*:",
        r"Date\s*of\s*Birth\s*:", r"DOB\s*:", r"Age\s*:", r"Gender\s*:",
        r"Address\s*:", r"Expiry\s*Date\s*:", r"Issue\s*Date\s*:",
        r"Vehicle\s*Class\s*:", r"Programme\s*:", r"Regional\s*Center\s*:",
        r"Assembly\s*Constituency\s*:", r"Degree\s*/\s*Branch\s*:"
    ]
    delim_pattern = r"(?i)(" + "|".join(delimiters) + r").*"
    cleaned_val = re.sub(delim_pattern, "", raw_val).strip()
    return cleaned_val if cleaned_val else "N/A"

def extract_pdf_metadata(file_bytes):
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        text = ""
        for page in reader.pages:
            extracted = page.extract_text()
            if extracted:
                text += extracted + "\n"
    except Exception:
        text = ""

    detected_category = "General Document"
    text_upper = text.upper()
    if "AADHAAR" in text_upper:
        detected_category = "Aadhaar Card"
    elif "INCOME TAX" in text_upper or "PAN" in text_upper:
        detected_category = "PAN Card"
    elif "DRIVING LICENCE" in text_upper or "PARIVAHAN" in text_upper:
        detected_category = "Driving Licence"
    elif "PASSPORT" in text_upper:
        detected_category = "Passport"
    elif "ELECTION COMMISSION" in text_upper or "VOTER ID" in text_upper:
        detected_category = "Voter ID Card"
    elif "MARKSHEET" in text_upper or "CLASS 10" in text_upper:
        detected_category = "School Marksheet"
    elif "DEGREE CERTIFICATE" in text_upper:
        detected_category = "University Degree"
    elif "STUDENT IDENTITY CARD" in text_upper or "IGNOU" in text_upper:
        detected_category = "Student Identity Card"
    elif "REGISTRATION CERTIFICATE" in text_upper or "MORTH" in text_upper:
        detected_category = "Vehicle RC"
    elif "ACADEMIC BANK OF CREDITS" in text_upper or "APAAR" in text_upper or "ABC ID" in text_upper:
        detected_category = "APAAR / ABC Academic ID"

    fields_map = {
        "Unique ID": extract_field(r"Unique\s*ID\s*:\s*(.+)", text),
        "Holder Name": extract_field(r"Holder\s*Name\s*:\s*(.+)", text),
        "Authority Name": extract_field(r"Authority\s*Name\s*:\s*(.+)", text),
        "Date of Birth": extract_field(r"(?:Date\s*of\s*Birth|DOB)\s*:\s*(.+)", text),
        "Father / Guardian Name": extract_field(r"(?:Father['’]s|Mother['’]s|Guardian)\s*Name\s*:\s*(.+)", text),
        "Gender": extract_field(r"Gender\s*:\s*(.+)", text),
        "Age": extract_field(r"Age\s*:\s*(.+)", text),
        "Address": extract_field(r"Address\s*:\s*(.+)", text),
        "Expiry Date": extract_field(r"Expiry\s*Date\s*:\s*(.+)", text),
    }

    route = DEPARTMENT_ROUTING.get(detected_category, {
        "authority": fields_map["Authority Name"] if fields_map["Authority Name"] != "N/A" else "Independent / Unassigned",
        "verifier_id": "DDAMS-GEN-VERIFY-00",
        "verifier_name": "General Verification Queue"
    })

    return {
        "doc_category": detected_category,
        "authority_name": fields_map["Authority Name"] if fields_map["Authority Name"] != "N/A" else route["authority"],
        "holder_name": fields_map["Holder Name"] if fields_map["Holder Name"] != "N/A" else "Not Specified",
        "doc_unique_id": fields_map["Unique ID"],
        "expiry_date": fields_map["Expiry Date"],
        "assigned_verifier_id": route["verifier_id"],
        "assigned_verifier_name": route["verifier_name"],
        "all_fields": fields_map
    }