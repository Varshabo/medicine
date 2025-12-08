%%writefile streamlit_app.py
import streamlit as st
import pandas as pd
import re
from PIL import Image
import pytesseract
from io import BytesIO

st.set_page_config(page_title="Drug Analysis Demo", layout="wide")

# ----- Mock drug DB and simple interaction rules -----
# Extend this dictionary for your hackathon (strengths, routes could be improved)
DRUG_DB = {
    "paracetamol": {"class": "analgesic"},
    "ibuprofen": {"class": "NSAID"},
    "aspirin": {"class": "NSAID"},
    "amoxicillin": {"class": "antibiotic"},
    "metformin": {"class": "antidiabetic"},
    "atorvastatin": {"class": "statin"},
    "warfarin": {"class": "anticoagulant"},
    "omeprazole": {"class": "PPI"},
}

# Pairs that are considered problematic (very simplified)
INTERACTIONS = {
    ("warfarin", "aspirin"): "Increased bleeding risk",
    ("warfarin", "ibuprofen"): "Increased bleeding risk",
    ("metformin", "contrast"): "Risk of lactic acidosis with contrast (note)",
    ("atorvastatin", "amoxicillin"): "No common major interaction (example entry)",
}

# ----- Helpers -----
def clean_text(t: str) -> str:
    return re.sub(r'[^A-Za-z0-9\.\,\s\-\/]', ' ', t).lower()

def extract_drug_tokens(text: str):
    text = clean_text(text)
    found = []
    for name in DRUG_DB.keys():
        # simple word boundary matching
        if re.search(r'\b' + re.escape(name) + r'\b', text):
            found.append(name)
    return list(dict.fromkeys(found))  # unique, preserve order

def parse_prescription_text(text: str):
    # naive parsing: lines -> try to extract drug + strength (digits + mg)
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    entries = []
    for ln in lines:
        drugs = extract_drug_tokens(ln)
        strength = None
        m = re.search(r'(\d+\s*(?:mg|mcg|g|ml))', ln, re.IGNORECASE)
        if m:
            strength = m.group(1)
        if drugs:
            for d in drugs:
                entries.append({
                    "raw_line": ln,
                    "drug": d,
                    "strength_guess": strength or "",
                    "route": "",     # placeholder
                    "frequency": "", # placeholder
                })
        else:
            # fallback: keep line as note
            entries.append({
                "raw_line": ln,
                "drug": "",
                "strength_guess": "",
                "route": "",
                "frequency": "",
            })
    return entries

def check_interactions(drug_list):
    alerts = []
    dlower = [d.lower() for d in drug_list]
    for a in range(len(dlower)):
        for b in range(a+1, len(dlower)):
            pair = (dlower[a], dlower[b])
            # try both orders
            if pair in INTERACTIONS:
                alerts.append((pair, INTERACTIONS[pair]))
            elif (pair[1], pair[0]) in INTERACTIONS:
                alerts.append(((pair[1], pair[0]), INTERACTIONS[(pair[1], pair[0])]))
    return alerts

# ----- Streamlit UI -----
st.title("Hackathon — Streamlit Drug Analysis Demo")
col1, col2 = st.columns([1,2])

with col1:
    st.header("Input")
    input_mode = st.radio("Input type", ["Paste prescription text", "Upload image (photo)"])
    prescription_text = ""
    uploaded_file = None

    if input_mode == "Paste prescription text":
        prescription_text = st.text_area("Paste prescription here", height=220)
    else:
        uploaded_file = st.file_uploader("Upload prescription photo (jpg/png)", type=["jpg","jpeg","png"])
        if uploaded_file is not None:
            img = Image.open(uploaded_file).convert("RGB")
            st.image(img, caption="Uploaded image", use_column_width=True)
            # OCR
            try:
                ocr_conf = st.checkbox("Run OCR to extract text (pytesseract)", value=True)
                if ocr_conf:
                    ocr_text = pytesseract.image_to_string(img)
                    st.subheader("OCR extracted text (editable)")
                    prescription_text = st.text_area("OCR text", value=ocr_text, height=220)
            except Exception as e:
                st.error(f"OCR failed: {e}")
                prescription_text = st.text_area("If OCR fails, paste text here", height=220)

    # quick buttons
    if st.button("Analyze"):
        if not prescription_text.strip():
            st.warning("Please provide prescription text (paste or OCR).")
        else:
            st.session_state['last_text'] = prescription_text

with col2:
    st.header("Analysis & Results")
    text_to_use = st.session_state.get('last_text', prescription_text)
    if not text_to_use:
        st.info("Awaiting prescription input and click Analyze.")
    else:
        st.subheader("Raw prescription (cleaned)")
        st.code(clean_text(text_to_use)[:2000])  # show a preview

        entries = parse_prescription_text(text_to_use)
        if entries:
            df = pd.DataFrame(entries)
            st.subheader("Structured extraction")
            st.dataframe(df)

            # detected drugs
            detected = [r['drug'] for r in entries if r['drug']]
            st.subheader(f"Detected drugs ({len(detected)})")
            if detected:
                st.write(", ".join(detected))
            else:
                st.write("No known drugs detected in our database. Extend DRUG_DB to add more.")

            # interaction check
            st.subheader("Interaction check")
            alerts = check_interactions(detected)
            if alerts:
                for pair, reason in alerts:
                    st.error(f"Interaction: {pair[0]} + {pair[1]} → {reason}")
            else:
                st.success("No major interactions found (based on demo rules).")

            # simple recommendations (demo)
            st.subheader("Recommendations (demo)")
            recs = []
            for d in detected:
                info = DRUG_DB.get(d, {})
                if info.get("class") == "NSAID":
                    recs.append(f"{d}: Avoid combining with anticoagulants; check GI protection.")
                if d == "paracetamol":
                    recs.append(f"{d}: Safe as first-line analgesic at recommended dose; monitor total daily dose.")
                if d == "warfarin":
                    recs.append(f"{d}: Monitor INR; many interactions possible.")
            if recs:
                for r in recs:
                    st.write("- " + r)
            else:
                st.write("No specific recommendations from demo rules. Expand logic for production.")

            # Export structured CSV
            csv = df.to_csv(index=False).encode('utf-8')
            st.download_button("Download extracted CSV", data=csv, file_name="extracted_prescription.csv", mime="text/csv")
        else:
            st.info("No structured entries parsed.")

st.markdown("---")
st.caption("This is a demo app for hackathon use. Extend DRUG_DB, INTERACTIONS, and parsing logic to increase coverage.")
