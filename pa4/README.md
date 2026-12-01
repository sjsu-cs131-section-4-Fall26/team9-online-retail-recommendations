# PA4 - Full-Data PySpark Pipeline (Team 9)

Dataset: UCI Online Retail II, both workbook sheets combined into one TSV (1,067,371 rows, 93,170,518 bytes).
One row is one invoice line (one product on one invoice). The data has no natural key.

| Role | Person | Notebook sections | Branch |
|---|---|---|---|
| Data Storyteller (DST), preparation lead | Kanishka Yadav | 0-12 (setup, provenance, preparation, Parquet, full-run checks), 17 (charts), 18 (findings) | `pa4-prep` |
| Engineer 1 (ENG1) | Kushan Mehta | 13 (Benchmark Approach 1: PySpark, 8 shuffle partitions) | `pa4-benchmark` |
| Engineer 2 (ENG2) | Lipi Himanshukumar Makwana | 14 (revenue by country), 15 (Benchmark Approach 2: 32 shuffle partitions, comparison) | `pa4-analysis` |
| Project Manager (PM) | Sanjini Shukla | 16 (reproducibility validation) | `pa4-validation` |

## Folder contents

```
pa4/
  README.md
  requirements.txt                 same packages as PA3
  notebooks/pa4_pyspark.ipynb      main notebook (Sections 0-19)
  scripts/xlsx_to_tsv.py           builds the combined TSV from online_retail_II.xlsx
  out/full_run_checks.csv          every check on the full run (row counts, schema, totals, Parquet, analyses)
  out/prepared_schema.csv          schema of the prepared Parquet
  out/quality_checks.csv           data-quality flags (same as PA3)
  out/sample_comparison.csv        20% development sample vs. full data
  out/analysis_1.csv               Analysis 1, stock-code frequency (the benchmark question)
  out/analysis_2.csv               Analysis 2, top 3 stock codes per country (window)
  out/benchmark_full.csv           six timed runs, 3 per approach (Sections 13 and 15)
  out/benchmark_run_log.csv        run order, session, start time, and partitions used after AQE for each run
  out/benchmark_comparison.csv     8 vs. 32 partitions, every output row compared (Section 15)
  out/additional_analysis.csv      completed-purchase revenue by country (Section 14)
  out/figures/                     report figures 1-4 made from the CSVs (Section 17)
```

Generated locally and gitignored: `pa4/data/` (the prepared Parquet and the 20% sample), `pa4/out/sample_run/`, and
`pa4/logs/` (Spark JVM log).

## Environment used for the committed results

| Item | Version or setting |
|---|---|
| Machine | MacBook, Apple silicon (arm64), 10 cores, 24 GB RAM, macOS 27.2, local SSD |
| Python | 3.12.14 |
| Java | OpenJDK 21.0.7 (Temurin) |
| Spark | PySpark 4.3.0, `local[*]` (driver and executors in one JVM on this machine) |
| Spark settings | `spark.sql.shuffle.partitions = 8` for Sections 2-12, session time zone UTC, ANSI mode off, AQE on (Spark default): `spark.sql.adaptive.enabled = true`, `spark.sql.adaptive.coalescePartitions.enabled = true` |
| DuckDB / pandas | 2.0.1 / 2.3.3 |

## Get the input data

1. Download `online_retail_II.xlsx` from the
   [UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/502/online+retail+ii) (CC BY 4.0).
2. Convert both sheets to one TSV (needs `openpyxl`: `pip install openpyxl`):

   ```bash
   python pa4/scripts/xlsx_to_tsv.py online_retail_II.xlsx ../data/online_retail_II_combined.tsv
   ```

   The script reads every column as text, stacks the sheets `Year 2009-2010` and `Year 2010-2011`, removes the
   `.0` pandas adds to `Customer ID`, and replaces tabs and line breaks inside `Description` and `Country` with a
   space. The result must have 1,067,372 lines including the header. Section 1 of the notebook checks this and
   records the file's SHA-256 checksum
   (`b66686d5c7643681cd0155f8b9af3635aedee7a106740b221cdffcf59730177a` for our copy).

## Setup

Same environment as PA3. From the repository root:

```bash
uv venv -p 3.12 .venv                      # or: python3.12 -m venv .venv
uv pip install -r pa4/requirements.txt     # or: .venv/bin/pip install -r pa4/requirements.txt
.venv/bin/python -m ipykernel install --user --name pa3-pyspark --display-name "PA3 (PySpark)"
```

## Regenerate the prepared Parquet and all outputs

The notebook looks for the input in this order: `PA4_DATA_PATH` (or `PA3_DATA_PATH`), then
`online_retail_II_combined.tsv` next to the repository folder or in a `data/` folder next to it, then the committed
1,000-row sample.

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 21)          # macOS; elsewhere, any Java 17 or 21 JDK
export PA4_DATA_PATH=/absolute/path/to/online_retail_II_combined.tsv
cd pa4/notebooks
jupyter nbconvert --to notebook --execute --inplace \
  --ExecutePreprocessor.kernel_name=pa3-pyspark --ExecutePreprocessor.timeout=1800 pa4_pyspark.ipynb
```

Or open `pa4_pyspark.ipynb` in Jupyter with the **PA3 (PySpark)** kernel and choose **Restart & Run All**. The full
run takes under two minutes on the machine above.

**Test on the sample first.** Point `PA4_DATA_PATH` at `pa3/data/sample/online_retail_sample.tsv`. A sample run
writes only to `pa4/out/sample_run/` and `pa4/data/parquet/sample_run/`, so it never overwrites the full-data
results. The checks that only apply to the full data are recorded as `info` instead of being asserted.

## Prepared Parquet (handoff for Sections 13-16)

- Location: `pa4/data/parquet/online_retail_prepared/` (created by Section 6, gitignored)
- 8 Snappy-compressed files, 8,956,113 bytes, 1,067,371 rows, no rows removed
- Layout: `repartitionByRange(8, "invoice_date", "invoice")` then `sortWithinPartitions("invoice_date", "invoice")`.
  This gives the same 8 files on every machine. Keeping each invoice's lines together makes the files as small as
  PA3's; a round-robin `repartition(8)` almost doubled their size. Section 6 explains the choice.
- Read it with `spark.read.parquet(str(PARQUET_DIR))`. Do not call `cache()` before benchmark runs.

| # | Column | Type | Meaning |
|---|---|---|---|
| 1 | `invoice` | string | Invoice number; a leading `C` marks a cancellation |
| 2 | `stock_code` | string | Product code; unchanged (not trimmed or re-cased) |
| 3 | `description` | string | Product name; literal text |
| 4 | `quantity` | int | Units on the invoice line; negative for returns |
| 5 | `invoice_date` | timestamp | Invoice timestamp, UTC session time zone |
| 6 | `price` | double | Price per unit, GBP |
| 7 | `customer_id` | string | Customer identifier; null when missing |
| 8 | `country` | string | Customer's country; unchanged |
| 9 | `revenue` | double | `quantity * price`, GBP; negative for returns |
| 10 | `is_cancellation` | boolean | `invoice` starts with `C` |
| 11 | `flag_missing_customer` | boolean | `customer_id` is null or blank (243,007 rows) |
| 12 | `flag_bad_qty_price` | boolean | `quantity` or `price` is null or <= 0 (25,700 rows) |

The same table is saved as `out/prepared_schema.csv`.

### Check a regenerated Parquet

From `pa4/notebooks/`, with the notebook's Spark session:

```python
p = spark.read.parquet("../data/parquet/online_retail_prepared")
assert p.count() == 1_067_371
assert p.select("stock_code").distinct().count() == 5_305
assert len(list(Path("../data/parquet/online_retail_prepared").glob("*.parquet"))) == 8
```

`out/full_run_checks.csv` lists every other expected value. Each row with `kind = assert` is asserted by the notebook
and has `passed = True`.

## Records excluded by the quality rules

None. All 1,067,371 rows are in the prepared Parquet. Problems are flags, and each analysis chooses its filter:

| Analysis | Filter | Rows |
|---|---|---|
| Analysis 1 (benchmark question), Analysis 2 | none, as in PA2 | 1,067,371 |
| Completed-purchase revenue | `NOT flag_bad_qty_price` | 1,041,671 |
| Customer-level work | `NOT flag_missing_customer` | 824,364 |

## Benchmark setup (Sections 13 and 15)

- Question: Analysis 1 (stock-code frequency) on the full prepared Parquet, no filters, 5,305 output rows.
- Approaches: PySpark with `spark.sql.shuffle.partitions` = 8 vs. 32. Everything else is fixed, including AQE
  (on, with partition coalescing), which can merge small shuffle partitions at run time.
- Timer: from `spark.read.parquet(...)` to `.collect()` of the complete result. SparkSession startup, the data
  preparation, CSV writing, and charting are outside it.
- Three runs per approach, all six in one SparkSession on the machine above, no `cache()` or `persist()`.
- Committed result: both approaches return the same 5,305 rows (`benchmark_comparison.csv`: 0 differing rows,
  `result_verified = True`). AQE coalesced every shuffle to 1 partition in all six runs, so the setting made no
  practical difference; medians were 0.53 s (8) and 0.36 s (32), with overlapping ranges. Section 18 explains.

## AI use

See Section 19 of the notebook.
