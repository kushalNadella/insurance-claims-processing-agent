# insurance-claims-processing-agent
Autonomous rule-based  insurance claim processor
# InsuranceClaimsProcessor – PDF + Text FNOL Engine

This module implements a lightweight, rule‑based insurance claims processing engine that can work on either raw FNOL text or directly on a claim PDF (via PyPDF2).

It is designed as a backend component that:
- Extracts key fields from FNOL content
- Validates data
- Detects simple fraud / risk signals
- Classifies workflow route
- Computes an approval score and decision

---

## 1. Features

- **Dual input modes**
  - Text FNOL (plain string)
  - PDF FNOL (path to `.pdf` file, using PyPDF2)
- **Field extraction**
  - Policy information: policy number, policyholder name, effective/expiry dates
  - Incident information: date, time, location, description
  - Parties: claimant, third parties
  - Contact details: phone, email, address
  - Asset details: type, ID/VIN, estimated damage
  - Claim details: claim type, claim ID, attachments/documents
- **Robust amount parsing**
  - Handles values such as `8500`, `8,500`, `$8,500.00`
- **Validation**
  - Critical mandatory fields
  - Claim amount presence and positivity
  - Existence of supporting documents
  - Basic incident date checks (future date, late reporting)
- **Fraud / risk heuristics**
  - Suspicious keywords in description / location
  - Amount near policy limits per claim type
  - Claimant vs policyholder mismatch
- **Workflow routing**
  - `FAST_TRACK` (< 2,500)
  - `STANDARD` (2,500–10,000)
  - `MANUAL_REVIEW` (> 10,000)
  - `INVESTIGATION_FLAG` (any fraud flags)
- **Approval scoring**
  - Score from 0–100 with detailed factors
  - Decisions: `APPROVED`, `PENDING`, `REJECTED`

---

## 2. Requirements

- Python 3.8+
- Libraries:
  - `PyPDF2` (optional, for PDF mode)

Install:
pip install PyPDF2



If `PyPDF2` is not installed, PDF mode will raise an `ImportError`.

---

## 3. Code Structure

### 3.1. Class: `InsuranceClaimsProcessor`

**Constructor**

processor = InsuranceClaimsProcessor()


Initializes `claim_type_limits`:

- `auto`: 50,000  
- `health`: 100,000  
- `property`: 500,000  
- `life`: 1,000,000  

### 3.2. PDF text extraction

def extract_text_from_pdf(self, pdf_path: str) -> str:


- Verifies PyPDF2 availability
- Checks file existence
- Reads all pages of `pdf_path` and concatenates text

### 3.3. Field extraction

def extract_fields(self, fnol_text: str) -> Dict:
...



- Uses regex patterns (and `safe_extract`) to pull:
  - `policy_number`, `policyholder_name`
  - `effective_date`, `expiry_date`
  - `incident_date`, `incident_time`, `incident_location`, `incident_description`
  - `claimant_name`, `third_parties`
  - `contact_phone`, `contact_email`, `contact_address`
  - `asset_type`, `asset_id`, `estimated_damage`
  - `claim_type`, `claim_id`, `attachments`
- Normalizes `estimated_damage` as a `float`
- Defaults `claimant_name` to `policyholder_name` when missing

### 3.4. Validation

def validate_data(self, data: Dict) -> Tuple[bool, List[str]]:
...


Checks:

- Critical keys: `claim_id`, `claim_type`, `policy_number`, `policyholder_name`, `incident_date`, `claimant_name`
- Non‑zero `estimated_damage`
- At least one attachment
- Incident date:
  - Future date → error
  - Older than 30 days → warning

Returns:

- `is_valid`: `True` if no `❌` errors
- `issues`: list of messages (errors/warnings/success)

### 3.5. Fraud / risk detection

def detect_fraud(self, data: Dict) -> Tuple[bool, List[str]]:


- Keyword scan for: `fraud`, `staged`, `inconsistent`, `suspicious`, `false`, `fake`
- Amount vs claim type limit:
  - `> 95%` of limit → “Claim near policy limit”
- Claimant vs policyholder name mismatch

Returns:

- `suspicious` boolean
- `redFlags` list

### 3.6. Workflow routing

def classify_workflow(self, amount: float, has_fraud: bool) -> str:
...


- If `has_fraud` → `INVESTIGATION_FLAG`
- Else:
  - `< 2500` → `FAST_TRACK`
  - `< 10000` → `STANDARD`
  - `>= 10000` → `MANUAL_REVIEW`

### 3.7. Approval scoring
def predict_approval(self, data: Dict) -> Dict:


Components:

- Amount vs limit (up to −60 / +10)
- Documentation count (−20 to +25)
- Policy and contact info (+15 max)
- Completeness of key fields (+10)

Outputs:

{
"score": int,
"decision": "APPROVED" | "PENDING" | "REJECTED",
"detail": str,
"factors": List[str]
}


---

## 4. Main Pipeline

def process_claim(self, input_source: str, is_pdf: bool = False) -> Dict:
if is_pdf:
fnol_text = self.extract_text_from_pdf(input_source)
else:
fnol_text = input_source

extracted = self.extract_fields(fnol_text)
is_valid, validation_issues = self.validate_data(extracted)
has_fraud, fraud_flags = self.detect_fraud(extracted)
amount = float(extracted.get("estimated_damage") or 0)
workflow = self.classify_workflow(amount, has_fraud)
prediction = self.predict_approval(extracted)

return {
    "metadata": {...},
    "extractedFields": extracted,
    "validation": {...},
    "fraudDetection": {...},
    "recommendedRoute": workflow,
    "approvalPrediction": prediction,
}


`metadata` includes:

- `claimId`
- `timestamp` (ISO format)
- `processorVersion` (`"3.0"`)
- `inputType` (`"PDF"` / `"TEXT"`)

---

## 5. Usage Examples

### 5.1. From PDF file

from claims_processor import InsuranceClaimsProcessor # adjust filename as needed

processor = InsuranceClaimsProcessor()
result = processor.process_claim("claim.pdf", is_pdf=True)
print(json.dumps(result, indent=2))


### 5.2. From raw FNOL text

SAMPLE_FNOL = """...your FNOL text..."
processor = InsuranceClaimsProcessor()
result = processor.process_claim(SAMPLE_FNOL, is_pdf=False)
print(json.dumps(result, indent=2))


---

## 6. Extending / Integrating

- Wrap `process_claim` in Flask/FastAPI to expose a JSON API:
  - frontend uploads PDF
  - backend returns structured JSON with decision, score, route
- Connect JSON output to a web UI (auto‑fill fields, show scoring factors, etc.).

---

## 7. Limitations

- Regex‑based extraction; depends on FNOL layout consistency.
- Incident date expected in `YYYY-MM-DD` for validation.
- Uses rule‑based scoring, not a trained ML model.
- PDF extraction assumes text‑based PDFs (not scanned images).
