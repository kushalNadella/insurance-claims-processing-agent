import json
import re
from datetime import datetime
from typing import List, Dict, Tuple
import os

# Optional PDF support: pip install PyPDF2
try:
    import PyPDF2
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False


class InsuranceClaimsProcessor:
    """
    Autonomous Insurance Claims Processing Agent (PDF + TEXT)
    """

    def __init__(self):
        self.claim_type_limits = {
            "auto": 50000,
            "health": 100000,
            "property": 500000,
            "life": 1000000,
        }

    # ------------------------------------------------------------------
    # PDF TEXT EXTRACTION
    # ------------------------------------------------------------------
    def extract_text_from_pdf(self, pdf_path: str) -> str:
        if not PDF_AVAILABLE:
            raise ImportError("PyPDF2 is required. Install it with: pip install PyPDF2")

        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF not found: {pdf_path}")

        text = ""
        with open(pdf_path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            for page in reader.pages:
                page_text = page.extract_text() or ""
                text += page_text + "\n"
        return text

    # ------------------------------------------------------------------
    # FIELD EXTRACTION
    # ------------------------------------------------------------------
    def extract_fields(self, fnol_text: str) -> Dict:
        text = fnol_text

        def safe_extract(patterns: List[str], default: str = "") -> str:
            for pattern in patterns:
                m = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
                if m and m.group(1):
                    return m.group(1).strip()
            return default

        extracted = {
            # Policy Information
            "policy_number": safe_extract([
                r"policy\s*(?:number|no|#)\s*:\s*([A-Z0-9\-]{6,30})"
            ]),
            "policyholder_name": safe_extract([
                r"(?:policyholder|insured)\s*name\s*:\s*([A-Za-z\s]+)"
            ]),
            "effective_date": safe_extract([
                r"effective\s*date\s*:\s*(\d{4}-\d{2}-\d{2})"
            ]),
            "expiry_date": safe_extract([
                r"(?:expiry|expiration)\s*date\s*:\s*(\d{4}-\d{2}-\d{2})"
            ]),

            # Incident
            "incident_date": safe_extract([
                r"incident\s*date\s*:\s*(\d{4}-\d{2}-\d{2})"
            ]),
            "incident_time": safe_extract([
                r"(?:incident\s*time|time\s*of\s*loss)\s*:\s*([\d:]+\s*(?:am|pm|AM|PM)?)"
            ]),
            "incident_location": safe_extract([
                r"(?:location|place\s*of\s*loss)\s*:\s*([^\n]+)"
            ]),
            "incident_description": safe_extract([
                r"(?:description|details)\s*:\s*([^\n]+)"
            ], "Incident reported"),

            # Parties
            "claimant_name": safe_extract([
                r"claimant\s*:\s*([A-Za-z\s]+)"
            ]),
            "third_parties": re.findall(
                r"third\s*party\s*:\s*([^\n,]+)", text, re.IGNORECASE
            ),

            # Contact
            "contact_phone": safe_extract([
                r"(?:phone|contact\s*number)\s*:\s*(\d{3}[- ]?\d{3}[- ]?\d{4}|\d{10})"
            ]),
            "contact_email": safe_extract([
                r"email\s*:\s*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[A-Za-z]{2,})"
            ]),
            "contact_address": safe_extract([
                r"address\s*:\s*([^\n]+)"
            ]),

            # Asset
            "asset_type": safe_extract([
                r"(?:asset\s*type|vehicle\s*type|property\s*type)\s*:\s*([^\n,]+)"
            ]),
            "asset_id": safe_extract([
                r"(?:vin|asset\s*id|registration|id)\s*:\s*([A-Z0-9]{6,25})"
            ]),
            "estimated_damage": safe_extract([
                r"(?:estimated\s*damage|damage\s*amount|claim\s*amount)\s*:\s*\$?([0-9,\.]+)"
            ]),

            # Claim
            "claim_type": safe_extract([
                r"claim\s*type\s*:\s*([A-Za-z]+)"
            ]),
            "claim_id": safe_extract([
                r"claim\s*(?:id|number)\s*:\s*([A-Z0-9\-]{6,30})"
            ]),
            "attachments": re.findall(
                r"(?:attachments?|documents?|files?|report|photo)\s*:\s*([^\n,]+)",
                text,
                re.IGNORECASE,
            ),
        }

        # Robust numeric conversion for estimated_damage
        raw_damage = extracted.get("estimated_damage", "")

        if isinstance(raw_damage, (int, float)):
            extracted["estimated_damage"] = float(raw_damage)
        elif isinstance(raw_damage, str):
            cleaned = re.sub(r"[^0-9.,]", "", raw_damage)
            cleaned = cleaned.replace(",", "")
            try:
                extracted["estimated_damage"] = float(cleaned) if cleaned else 0.0
            except ValueError:
                extracted["estimated_damage"] = 0.0
        else:
            extracted["estimated_damage"] = 0.0

        # Default claimant to policyholder
        if not extracted.get("claimant_name"):
            extracted["claimant_name"] = extracted.get("policyholder_name")

        return extracted

    # ------------------------------------------------------------------
    # VALIDATION
    # ------------------------------------------------------------------
    def validate_data(self, data: Dict) -> Tuple[bool, List[str]]:
        issues: List[str] = []

        critical = [
            ("claim_id", "Claim ID"),
            ("claim_type", "Claim Type"),
            ("policy_number", "Policy Number"),
            ("policyholder_name", "Policyholder Name"),
            ("incident_date", "Incident Date"),
            ("claimant_name", "Claimant Name"),
        ]
        for key, label in critical:
            if not data.get(key):
                issues.append(f"❌ Missing {label}")

        # Amount
        amount = float(data.get("estimated_damage") or 0)
        if amount <= 0:
            issues.append("❌ Invalid Claim Amount")

        # Documents
        if not data.get("attachments"):
            issues.append("❌ No Supporting Documents")

        # Simple date check
        if data.get("incident_date"):
            try:
                inc = datetime.strptime(data["incident_date"], "%Y-%m-%d")
                days_old = (datetime.now() - inc).days
                if days_old < 0:
                    issues.append("❌ Incident date in future")
                elif days_old > 30:
                    issues.append(f"⚠️ Late reporting: {days_old} days after incident")
            except ValueError:
                issues.append("❌ Invalid incident date format")

        is_valid = not any(msg.startswith("❌") for msg in issues)
        if not issues:
            issues.append("✅ All checks passed")
        return is_valid, issues

    # ------------------------------------------------------------------
    # FRAUD / RISK
    # ------------------------------------------------------------------
    def detect_fraud(self, data: Dict) -> Tuple[bool, List[str]]:
        flags: List[str] = []
        blob = f"{data.get('incident_description','')} {data.get('incident_location','')}".lower()

        for kw in ["fraud", "staged", "inconsistent", "suspicious", "false", "fake"]:
            if kw in blob:
                flags.append(f"Suspicious keyword: '{kw}'")

        claim_type = (data.get("claim_type") or "").lower()
        limit = self.claim_type_limits.get(claim_type, 50000)
        amount = float(data.get("estimated_damage") or 0)
        if amount > 0.95 * limit:
            flags.append("Claim near policy limit")

        if (data.get("claimant_name") or "").lower() != (data.get("policyholder_name") or "").lower():
            flags.append("Claimant differs from policyholder")

        if not flags:
            flags.append("No fraud indicators")
            return False, flags
        return True, flags

    # ------------------------------------------------------------------
    # ROUTING
    # ------------------------------------------------------------------
    def classify_workflow(self, amount: float, has_fraud: bool) -> str:
        if has_fraud:
            return "INVESTIGATION_FLAG"
        if amount < 2500:
            return "FAST_TRACK"
        if amount < 10000:
            return "STANDARD"
        return "MANUAL_REVIEW"

    # ------------------------------------------------------------------
    # APPROVAL SCORING
    # ------------------------------------------------------------------
    def predict_approval(self, data: Dict) -> Dict:
        score = 100
        factors: List[str] = []

        claim_type = (data.get("claim_type") or "").lower()
        limit = self.claim_type_limits.get(claim_type, 50000)
        amount = float(data.get("estimated_damage") or 0)

        if amount > limit:
            score -= 60
            factors.append(f"🔴 Exceeds claim limit ({limit})")
        elif amount > 0.75 * limit:
            score -= 15
            factors.append("🟡 High claim relative to limit")
        elif amount > 0:
            score += 10
            factors.append("✅ Amount within reasonable range")

        doc_count = len(data.get("attachments", []))
        if doc_count >= 4:
            score += 25
            factors.append(f"✅ Comprehensive documentation ({doc_count} docs)")
        elif doc_count == 3:
            score += 15
            factors.append("✅ Good documentation (3 docs)")
        elif doc_count == 2:
            score += 5
            factors.append("🟡 Minimal documentation (2 docs)")
        elif doc_count == 0:
            score -= 20
            factors.append("🔴 Missing supporting documents")

        if (data.get("policy_number") or "").startswith("POL"):
            score += 10
            factors.append("✅ Valid policy format")

        if data.get("contact_phone") or data.get("contact_email"):
            score += 5
            factors.append("✅ Contact information provided")

        key_fields = [
            data.get("policy_number"),
            data.get("policyholder_name"),
            data.get("incident_date"),
            data.get("claim_type"),
            data.get("asset_type"),
        ]
        if all(key_fields):
            score += 10
            factors.append("✅ All mandatory fields provided")

        score = max(0, min(100, score))

        if score >= 75:
            decision = "APPROVED"
            detail = "Meets all approval criteria"
        elif score < 50:
            decision = "REJECTED"
            detail = "Fails key validation criteria"
        else:
            decision = "PENDING"
            detail = "Requires additional review or documentation"

        return {
            "score": score,
            "decision": decision,
            "detail": detail,
            "factors": factors,
        }

    # ------------------------------------------------------------------
    # MAIN PIPELINE
    # ------------------------------------------------------------------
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

        result = {
            "metadata": {
                "claimId": extracted.get("claim_id"),
                "timestamp": datetime.now().isoformat(),
                "processorVersion": "3.0",
                "inputType": "PDF" if is_pdf else "TEXT",
            },
            "extractedFields": extracted,
            "validation": {
                "isValid": is_valid,
                "issues": validation_issues,
            },
            "fraudDetection": {
                "suspicious": has_fraud,
                "redFlags": fraud_flags,
            },
            "recommendedRoute": workflow,
            "approvalPrediction": prediction,
        }
        return result


# ----------------------------------------------------------------------
# Example usage
# ----------------------------------------------------------------------
if __name__ == "__main__":
    SAMPLE_FNOL = """
    FNOL Submission Form

    POLICY INFORMATION
    Policy Number: POL-2024-567890
    Policyholder Name: John Smith
    Effective Date: 2023-01-15
    Expiry Date: 2025-12-31

    INCIDENT INFORMATION
    Incident Date: 2025-12-01
    Incident Time: 2:30 PM
    Location: Highway 101, San Francisco, CA
    Description: Multi-vehicle collision. Vehicle struck from behind while stationary.

    INVOLVED PARTIES
    Claimant: John Smith
    Third Party: Vehicle 2 (Unknown driver)
    Phone: 415-555-0123
    Email: john.smith@email.com
    Address: 123 Main Street, San Francisco, CA

    ASSET DETAILS
    Asset Type: 2022 Honda Civic
    Asset ID: 12345ABC678901DEF
    Estimated Damage: $8,500

    CLAIM DETAILS
    Claim Type: Auto
    Claim ID: CLM-2025-001234
    Attachments: Police Report #PR-2025-98765, Medical Bills ($2,100), Repair Estimate ($8,500), Scene Photos
    """

    processor = InsuranceClaimsProcessor()
    result = processor.process_claim("claim.pdf", is_pdf=True)
    print(json.dumps(result, indent=2))
