import json
import re
import pdfplumber

VALID_CATS = {"CPU", "GPU", "Motherboard", "RAM", "SSD", "PSU", "PC Case"}
parts = []

with pdfplumber.open(next(__import__("glob").glob("*.pdf"))) as pdf:
    for page in pdf.pages:
        tables = page.extract_tables()
        for table in tables:
            for row in table:
                if not row or len(row) < 8:
                    continue
                cells = [re.sub(r"\s+", " ", (c or "").strip()) for c in row]
                cat = cells[0]
                if cat not in VALID_CATS:
                    continue
                price_digits = re.sub(r"[^\d]", "", cells[7])
                if not price_digits:
                    continue
                parts.append({
                    "category": cat,
                    "id": cells[1],
                    "brand": cells[2],
                    "model_name": cells[3],
                    "key_specs": cells[4],
                    "compatibility_tag": cells[5],
                    "workload_tier": cells[6],
                    "price_inr": int(price_digits),
                })

with open("catalog.json", "w") as f:
    json.dump(parts, f, indent=2)

print(f"Successfully extracted {len(parts)} parts into catalog.json!")
