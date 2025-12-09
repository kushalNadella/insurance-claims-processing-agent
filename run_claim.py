from claims_processor import InsuranceClaimsProcessor
import json

processor = InsuranceClaimsProcessor()
result = processor.process_claim("claim.pdf", is_pdf=True)
print(json.dumps(result, indent=2))
