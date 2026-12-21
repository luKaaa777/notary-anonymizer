"""Checks what the installed app reported in its test. Run: python packaging/check_smoke.py smoke.json"""

import json
import sys

report = json.load(open(sys.argv[1], encoding="utf-8"))
docx = report["files"]["contract_vanzare.docx"]
scan = report["files"]["procura_speciala_scanat.pdf"]
problems = []
if not report["ok"]:
    problems.append("a file was not produced")
if (report.get("model") or {}).get("state") != "ready":
    problems.append(f"the model did not start: {report.get('model')}")
if "warn_rules_only" in docx["warnings"]:
    problems.append("the deed was read without the model")
for kind in ("nume", "adresa", "cnp"):
    if kind not in docx["items"]:
        problems.append(f"no {kind} found in the deed")
if "warn_ocr" not in scan["warnings"] or "nume" not in scan["items"]:
    problems.append("the scan was not read with OCR")
if problems:
    sys.exit("smoke test: " + "; ".join(problems))
print("smoke test passed:", report["version"])
