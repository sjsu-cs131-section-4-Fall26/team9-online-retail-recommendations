import sys
import pandas as pd

COLS = ["Invoice", "StockCode", "Description", "Quantity",
        "InvoiceDate", "Price", "Customer ID", "Country"]

src, dst = sys.argv[1], sys.argv[2]

sheets = pd.read_excel(src, sheet_name=None, dtype=str, engine="openpyxl")

frames = []
for name, df in sheets.items():
    df = df[COLS]
    print(f"{name!r}: {len(df):,} rows")
    frames.append(df)

full = pd.concat(frames, ignore_index=True)
full["Customer ID"] = full["Customer ID"].str.replace(r"\.0$", "", regex=True)

for c in ("Description", "Country"):
    full[c] = full[c].str.replace(r"[\t\r\n]+", " ", regex=True)

full.to_csv(dst, sep="\t", index=False, na_rep="", lineterminator="\n")

print(f"Total data rows: {len(full):,}  (expect 1,067,371)")
print(f"Expected line count with header: {len(full) + 1:,}  (expect 1,067,372)")
