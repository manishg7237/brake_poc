"""Command line helpers:  python -m backend.cli ingest [--force] | report | eval | export"""
from __future__ import annotations

import argparse
import json
import sys

import pandas as pd

from .api.dependencies import AppState
from .config import Settings
from .evaluation.runner import run_evaluation
from .ingestion.pipeline import run_ingestion


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="backend.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ingest", help="Process the PDF(s) in data/source and build all indexes")
    p.add_argument("--force", action="store_true", help="Re-process even if the PDF hash is unchanged")
    sub.add_parser("report", help="Print the extraction report summary")
    sub.add_parser("eval", help="Run the automated evaluation suite")
    sub.add_parser("export", help="Export specifications, rules and evaluation results to CSV (pandas)")
    a = ap.parse_args(argv)
    s = Settings()
    st = AppState(s)
    if a.cmd == "ingest":
        r = run_ingestion(s, st.db, force=a.force)
        print(json.dumps({k: r[k] for k in ("status", "message", "pages", "chunks", "tables", "facts", "rules", "index") if k in r}, indent=2))
        print(f"\nReport: {s.extracted_dir / 'extraction_report.md'}")
    elif a.cmd == "report":
        print(json.dumps(json.loads((s.extracted_dir / "extraction_report.json").read_text(encoding="utf-8"))["summary"], indent=2))
    elif a.cmd == "eval":
        if not st.ready:
            print("Run ingestion first."); return 2
        summary, results = run_evaluation(st)
        st.db.save_evaluation(summary, results)
        df = pd.DataFrame([{k: r.get(k) for k in ("id", "category", "question", "result", "citation_correct")} for r in results])
        print(df.to_string(index=False)); print("\n", json.dumps(summary, indent=2))
        return 0 if summary["failed"] == 0 else 1
    elif a.cmd == "export":
        k = json.loads((s.processed_dir / "knowledge.json").read_text(encoding="utf-8"))
        specs = pd.DataFrame([f for f in k["facts"] if f["kind"] == "specification"])[
            ["fact_id", "component", "parameter_key", "parameter", "value_text", "value", "unit", "comparator", "printed_page", "pdf_page", "section", "table_id", "flags"]]
        specs["flags"] = specs["flags"].map(", ".join)
        rules = pd.DataFrame(json.loads((s.processed_dir / "maintenance_rules.json").read_text(encoding="utf-8")))[["rule_id", "component", "rule_type", "established", "requirement", "threshold", "unit"]]
        specs.to_csv(s.extracted_dir / "specifications.csv", index=False); rules.to_csv(s.extracted_dir / "maintenance_rules.csv", index=False)
        ev = st.db.latest_evaluation()
        if ev:
            pd.DataFrame([{k: r.get(k) for k in ("id", "category", "question", "expected_answer", "actual_answer", "citation_correct", "result")} for r in ev["results"]]).to_csv(
                s.extracted_dir / "evaluation_results.csv", index=False)
        print(f"Exported CSV files to {s.extracted_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
