import json
import os
import re
import time
import pdfplumber
from typing import Optional, Tuple
from dotenv import load_dotenv
from groq import Groq
from google import genai
from google.genai import types

from schemas import JRCTallyOutput, validate_po_data

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def extract_text_from_pdf(file_path: str) -> str:
    """Extracts layout-preserved text and structured tables from a PDF using pdfplumber."""
    sections = []
    with pdfplumber.open(file_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            layout_text = page.extract_text(layout=True) or ""
            tables = page.extract_tables() or []

            page_block = [f"=== PAGE {page_num} ===", layout_text]
            if tables:
                page_block.append("\n--- EXTRACTED TABLES ---")
                for t_idx, table in enumerate(tables, start=1):
                    page_block.append(f"[Table {t_idx}]")
                    for row in table:
                        clean_row = [
                            (cell or "").replace("\n", " ").strip() for cell in row
                        ]
                        if any(clean_row):
                            page_block.append(" | ".join(clean_row))
            sections.append("\n".join(page_block))

    return "\n\n".join(sections).strip()


def _build_system_prompt(vendor_hint: Optional[str] = None) -> str:
    schema_json = json.dumps(JRCTallyOutput.model_json_schema(), indent=2)
    prompt = (
        "You are an expert Purchase Order (PO) data extraction engine for Tally ERP.\n"
        "Extract all fields from the layout-preserved PO text and tables into a single JSON object "
        "matching this exact Pydantic JSON Schema:\n"
        f"{schema_json}\n\n"
        "STRICT RULES:\n"
        "1. Create ONE object inside `jrctally` for EACH Consignee Address listed in Delivery Details.\n"
        "2. Repeat the shared PO and Buyer/Billing details in every consignee object.\n"
        "3. Do NOT invent or guess missing values—use null instead.\n"
        "4. Format `bstatecode` and `constatecode` as '<GST_STATE_CODE>-<ABBR>-<State Name>' "
        "(e.g., '33-TN-Tamil Nadu') when the state or GSTIN is present.\n"
        "5. Keep `podate` in DD-MM-YYYY format as printed on the PO.\n"
        "6. Keep `consigneeno` and `conqty` as strings (e.g., '1').\n"
        "7. PRODUCT LIST: Extract ONLY real item codes and their exact per-consignee quantities from "
        "that consignee's delivery table (NEVER include years like '2026-2027', PO numbers, or S.No as quantities).\n"
        "8. CONSIGNEE ADDRESS (Universal Indian Address Hierarchy):\n"
        "   - `consigneename`: Extract the top recipient/branch/company name if printed above the street address "
        "(e.g., 'BRANCH MANAGER-CHENNAI CC BANK-Arumbakkam-Branch'), and do NOT repeat it in `conaddress1`. "
        "Keep ONLY the recipient/designation/branch name in `consigneename` (e.g., 'O/o The Member (Technical)'). "
        "NEVER include Building, Floor, Block, Wing, Tower, or Campus names—put those in `conaddress1`. "
        "Leave as '' if the address starts directly with a door/street/plot number (e.g., 'No. 69, Anna Salai') or a lab/department/hospital unit.\n"
        "   - `condepartment`: Extract any Lab, Department, Wing, Section, Hospital, College, or Government Office/Institution unit "
        "(e.g., 'C&DST Lab (TB), Central laboratory, Government hospital of thoracic medicine'). Otherwise set to ''.\n"
        "   - `conaddress1`: Most specific physical location after removing any prefix or `condepartment` — Building/Flat/House/Door/Plot/S.F. No. + Street/Road "
        "(or Campus/Locality name if no door/plot number exists, e.g., 'Tambaram sanatorium').\n"
        "   - `conaddress2`: Broader locality — Area, Nagar, Colony, Village, Post, Landmark, Neighborhood, or short city-zone if printed (e.g., 'Guindy', 'Chennai-47').\n"
        "   - `conaddress3`: City/Town (+ District/State if needed) with PIN code attached (e.g., 'Trichy - 620021', 'Chennai - 600 040.', 'Chennai - 600 047.').\n"
        "   - Do NOT force 3 parts: if an address only has 2 meaningful components, leave the unused field as '' instead of inventing data.\n"
        "   - `condistrict`: '<District>, <State> -' (use the actual District, not just the town—e.g., 'Chennai, Tamil Nadu -', 'Thanjavur, Tamil Nadu -').\n"
        "   - `contaluk`: Extract Taluk if explicitly printed (e.g., 'Musiri'), otherwise ''.\n"
        "9. Leave `maincategory`, `subcategory`, `salesperson`, and `popdf` as null unless explicitly printed.\n"
        "10. Output ONLY valid JSON. No markdown, no explanations."
    )
    if vendor_hint:
        prompt += f"\n\nIMPORTANT VENDOR MEMORY (apply these past human corrections):\n{vendor_hint}"
    return prompt


def _clean_consignee_fields(data: dict) -> dict:
    street_prefix_re = re.compile(
        r"^(?:no\.|no\b|plot\b|flat\b|door\b|s\.?f\.?(?:\s|no)|shop\b|building\b|floor\b|\d+[\s,/\-])",
        re.I,
    )
    loc_re = re.compile(
        r"\b(?:building|floor|campus|block|tower|complex|wing|room|hall|annex|"
        r"road|street|salai|nagar|plot|flat|main|cross|lane|colony|layout|"
        r"enclave|phase|sector|industrial\s+estate)\b|"
        r"\b(?:door\s+)?no\.(?=\s|\d|$)|\b(?:door\s+)?no\s+\d+",
        re.I,
    )
    for entry in data.get("jrctally", []):
        cname = " ".join(str(entry.get("consigneename") or "").split()).strip(" ,-")
        caddr1 = str(entry.get("conaddress1") or "").strip()
        if cname:
            # Anti-leakage: move street/door/plot markers back to conaddress1 (protects numbered companies like '3M India')
            if street_prefix_re.match(cname):
                entry["conaddress1"] = (
                    f"{cname}, {caddr1}"
                    if caddr1 and not caddr1.lower().startswith(cname.lower())
                    else (caddr1 or cname)
                )
                cname = ""
            # Anti-duplication: strip consigneename if repeated at the start of conaddress1
            elif caddr1.lower().startswith(cname.lower()):
                entry["conaddress1"] = caddr1[len(cname):].lstrip(" ,-\n")

        # Smart comma-split: move Building/Floor/Campus/Block/locality parts out of consigneename into conaddress1
        if cname and "," in cname:
            parts = [p.strip() for p in cname.split(",") if p.strip()]
            cut_idx = next((i for i, p in enumerate(parts) if i > 0 and loc_re.search(p)), None)
            if cut_idx is not None:
                cname = ", ".join(parts[:cut_idx])
                moved = ", ".join(parts[cut_idx:])
                caddr1 = str(entry.get("conaddress1") or "").strip()
                caddr1 = (
                    f"{moved}, {caddr1}"
                    if caddr1 and not caddr1.lower().startswith(moved.lower())
                    else (caddr1 or moved)
                )
                entry["conaddress1"] = caddr1

        entry["consigneename"] = cname
    return data


def _extract_with_groq(raw_text: str, system_prompt: str) -> Tuple[Optional[dict], Optional[str]]:
    client = Groq(api_key=GROQ_API_KEY, timeout=30.0)
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"--- PURCHASE ORDER DOCUMENT ---\n{raw_text}"},
        ],
    )
    content = response.choices[0].message.content
    parsed = JRCTallyOutput.model_validate_json(content)
    validation_error = validate_po_data(parsed)
    return _clean_consignee_fields(parsed.model_dump()), validation_error


def _extract_with_gemini(raw_text: str, system_prompt: str) -> Tuple[Optional[dict], Optional[str]]:
    client = genai.Client(api_key=GEMINI_API_KEY, http_options={"timeout": 30000})
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=f"{system_prompt}\n\n--- PURCHASE ORDER DOCUMENT ---\n{raw_text}",
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=JRCTallyOutput,
            temperature=0.0,
        ),
    )
    parsed = JRCTallyOutput.model_validate_json(response.text)
    validation_error = validate_po_data(parsed)
    return _clean_consignee_fields(parsed.model_dump()), validation_error


def extract_po_with_gemini(
    file_path: str,
    vendor_hint: Optional[str] = None,
) -> Tuple[Optional[dict], Optional[str]]:
    """
    Layout-aware PO extractor:
    1. Extracts layout + tables via pdfplumber.
    2. Primary LLM: Groq (llama-3.3-70b-versatile) with strict JSON mode.
    3. Fallback LLM: Gemini if Groq is unavailable.
    """
    raw_text = extract_text_from_pdf(file_path)
    if not raw_text:
        return None, "PDF contains no selectable text (may be a scanned image)."

    system_prompt = _build_system_prompt(vendor_hint)

    # Primary: Groq
    if GROQ_API_KEY:
        try:
            print(f"[extractor] Extracting via Groq ({GROQ_MODEL})...")
            data, val_err = _extract_with_groq(raw_text, system_prompt)
            print("[extractor] Groq extraction succeeded.")
            return data, val_err
        except Exception as exc:
            print(f"[extractor] Groq failed ({exc}), falling back to Gemini...")
            time.sleep(1)

    # Fallback: Gemini
    if GEMINI_API_KEY and GEMINI_API_KEY != "PASTE_YOUR_GEMINI_API_KEY_HERE":
        try:
            print(f"[extractor] Extracting via Gemini ({GEMINI_MODEL})...")
            return _extract_with_gemini(raw_text, system_prompt)
        except Exception as exc:
            return None, f"Extraction failed (Groq + Gemini): {exc}"

    return None, "No valid GROQ_API_KEY or GEMINI_API_KEY configured in .env"