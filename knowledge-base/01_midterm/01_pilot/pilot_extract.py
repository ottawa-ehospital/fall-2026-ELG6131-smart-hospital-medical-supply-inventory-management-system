"""DTI6302 Member 2: nine-page extraction pilot, not the final evidence index.

Run in the dti6302 environment: python pilot_extract.py
Requires PyMuPDF 2.0. Reads original PDFs; writes only into Member2_MVP/pilot.
No OpenAI calls. No credentials. No clinical validation or automatic approval.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import re
import sys
import time
import zipfile

SCRIPT_VERSION = "1.0"
SAMPLES = {
    "E001": {"pages": [1, 7, 11], "purpose": "Article text; wide study table; adverse-event table"},
    "E038": {"pages": [3, 4, 7], "purpose": "CANMAT guideline: text, headings, evidence and screening tables"},
    "E039": {"pages": [17, 18, 24], "purpose": "VA/DoD guideline: text, flowchart, recommendation table"},
}
MD_OPTIONS = {
    "use_ocr": False,
    "header": True,
    "footer": True,
    "write_images": False,
    "embed_images": False,
    "force_text": True,
    "show_progress": False,
}


def save_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def text_diagnostics(raw: str, md: str) -> dict:
    # These are screening signals, never a pass/fail judgement about accuracy.
    raw_numbers = set(re.findall(r"\d+(?:\.\d+)?", raw))
    md_numbers = set(re.findall(r"\d+(?:\.\d+)?", md))
    return {
        "raw_characters": len(raw),
        "markdown_characters": len(md),
        "raw_replacement_characters": raw.count("\ufffd"),
        "markdown_replacement_characters": md.count("\ufffd"),
        "raw_line_end_hyphens": len(re.findall(r"[A-Za-z]-\s*\n\s*[A-Za-z]", raw)),
        "markdown_table_lines": sum(bool(re.match(r"^\s*\|.*\|\s*$", line)) for line in md.splitlines()),
        "raw_numeric_tokens_not_in_markdown": sorted(raw_numbers - md_numbers),
        "heading_candidates": re.findall(r"^#{1,6}\s+(.+)$", md, flags=re.MULTILINE),
    }


def run() -> int:
    root = Path(__file__).resolve().parent
    default_source = root.parent / "Yupu Zhao_Part1_Midterm" / "Yupu Zhao_Part1_Midterm" / "Final Evidence Collection"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=default_source, help="Folder containing E001.pdf, E038.pdf, E039.pdf")
    parser.add_argument("--output", type=Path, default=root / "pilot", help="Parent of a new timestamped results folder")
    args = parser.parse_args()
    try:
        import pymupdf
    except ImportError:
        print("ERROR: PyMuPDF is unavailable. Run: conda activate dti6302", flush=True)
        return 2
    installed = version("pymupdf")
    if installed != "2.0" or not hasattr(pymupdf.Document, "to_markdown"):
        print(f"ERROR: This pilot was prepared for PyMuPDF 2.0; found {installed}. Send this message for review.", flush=True)
        return 2
    source = args.source.expanduser().resolve()
    output = args.output.expanduser().resolve()
    if output == source or source in output.parents:
        print("ERROR: Output must be outside the original PDF folder.", flush=True)
        return 2
    files = {eid: source / f"{eid}.pdf" for eid in SAMPLES}
    missing = [str(path) for path in files.values() if not path.is_file()]
    if missing:
        print("ERROR: Missing input files:\n" + "\n".join(missing), flush=True)
        print("Extract this script directly into Member2_MVP, or supply --source with the PDF folder path.", flush=True)
        return 2

    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
    run_dir = output / f"run_{stamp}"
    run_dir.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    manifest = {
        "script_version": SCRIPT_VERSION,
        "script_sha256": sha256(Path(__file__).resolve()),
        "created_at": datetime.now().astimezone().isoformat(),
        "python_version": platform.python_version(),
        "platform": platform.system(),
        "pymupdf_version": installed,
        "source_directory": str(source),
        "scope": "3 PDFs, 9 selected pages only; NOT a full-corpus extraction",
        "page_numbering": "pdf_page is 1-based file position; printed page labels are separate",
        "markdown_options": MD_OPTIONS,
        "human_review_status": "PENDING",
        "documents": [],
        "pages": [],
    }
    print("DTI6302 stage 2: extraction pilot (3 documents / 9 pages)", flush=True)
    print("Original PDFs are read-only. Results are NOT approved evidence for indexing.", flush=True)
    print(f"Output: {run_dir}", flush=True)
    completed = 0
    for eid, sample in SAMPLES.items():
        src = files[eid]
        doc_info = {"evidence_id": eid, "source_filename": src.name, "source_sha256": sha256(src), **sample}
        manifest["documents"].append(doc_info)
        try:
            with pymupdf.open(src) as doc:
                if doc.needs_pass:
                    raise ValueError("PDF is password protected")
                doc_info["total_pdf_pages"] = len(doc)
                for n in sample["pages"]:
                    completed += 1
                    print(f"[{completed}/9] {eid} PDF page {n}: extracting ...", flush=True)
                    rec = {"evidence_id": eid, "source_filename": src.name, "pdf_page": n,
                           "human_review_status": "PENDING", "status": "ERROR", "flags": []}
                    page_dir = run_dir / eid
                    page_dir.mkdir(exist_ok=True)
                    prefix = f"{eid}_p{n:03d}"
                    marker = f"[Evidence ID: {eid} | Source file: {src.name} | PDF page: {n}]\n\n"
                    try:
                        if n < 1 or n > len(doc):
                            raise ValueError(f"Requested page {n} is outside this PDF")
                        page = doc[n - 1]
                        rec["printed_page_label"] = page.get_label() or None
                        raw = page.get_text()
                        (page_dir / f"{prefix}_raw.txt").write_text(marker + raw, encoding="utf-8")
                        page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False).save(str(page_dir / f"{prefix}.png"))
                        md = doc.to_markdown(pages=[n - 1], **MD_OPTIONS)
                        if not isinstance(md, str):
                            raise TypeError("Expected Markdown string from PyMuPDF")
                        (page_dir / f"{prefix}_layout.md").write_text(marker + md, encoding="utf-8")
                        rec.update(text_diagnostics(raw, md))
                        rec["status"] = "EXTRACTED_REVIEW_PENDING"
                        if len(raw.strip()) < 100:
                            rec["flags"].append("LITTLE_RAW_TEXT: inspect page image; no OCR in this pilot")
                        if len(md.strip()) < 100:
                            rec["flags"].append("LITTLE_MARKDOWN_TEXT")
                        if rec["raw_numeric_tokens_not_in_markdown"]:
                            rec["flags"].append("NUMERIC_TOKEN_DIFFERENCE: may be formatting; compare source image")
                        if rec["raw_replacement_characters"] or rec["markdown_replacement_characters"]:
                            rec["flags"].append("REPLACEMENT_CHARACTERS")
                        if (eid, n) == ("E039", 18):
                            rec["flags"].append("FLOWCHART: text extraction does not validate arrows or branch logic")
                        rec["flags"].append("MANUAL_CHECK: wording, numbers, reading order, table cells, headers and footers")
                        print(f"  extracted: raw={len(raw)} chars, markdown={len(md)} chars; review pending", flush=True)
                    except Exception as exc:
                        rec["error"] = f"{type(exc).__name__}: {exc}"
                        print(f"  ERROR: {rec['error']}", flush=True)
                    manifest["pages"].append(rec)
        except Exception as exc:
            doc_info["error"] = f"{type(exc).__name__}: {exc}"
            print(f"ERROR reading {eid}: {doc_info['error']}", flush=True)

    extracted = sum(p["status"] == "EXTRACTED_REVIEW_PENDING" for p in manifest["pages"])
    manifest["summary"] = {"expected_pages": 9, "extracted_pages": extracted,
                           "elapsed_seconds": round(time.monotonic() - started, 2),
                           "run_status": "EXTRACTION_COMPLETE_REVIEW_PENDING" if extracted == 9 else "INCOMPLETE"}
    save_json(run_dir / "manifest.json", manifest)
    fields = ["evidence_id", "pdf_page", "status", "raw_characters", "markdown_characters",
              "markdown_table_lines", "raw_line_end_hyphens", "flags", "error"]
    with (run_dir / "page_checks.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for rec in manifest["pages"]:
            writer.writerow({**rec, "flags": " | ".join(rec["flags"])})
    report = ["DTI6302 Member 2 — Small-sample document extraction check", "",
              "Current stage: Stage 2, extraction-method validation. Full cleaning, indexing and retrieval evaluation have not started.",
              f"Successfully exported: {extracted}/9 pages; human quality review of all pages remains pending.",
              "Samples: E001 pages 1/7/11; E038 pages 3/4/7; E039 pages 17/18/24.",
              "PDF page numbers are counted from the first page of the file and may differ from printed journal page numbers.", "",
              "File descriptions:", "*_raw.txt: plain-text extraction for comparison.",
              "*_layout.md: candidate Markdown preserving layout structure, pending human review.",
              "*.png: corresponding original PDF page images for checking tables, numbers and reading order.",
              "manifest.json: source-file hashes, page numbers, environment versions, settings and review flags.",
              "page_checks.csv: page-level execution status and items requiring review.", "",
              "No additional body text, references, headers or footers were removed; no language-model rewriting or completion was applied.",
              "Converter-generated Markdown may omit content; successful generation alone does not establish accuracy.",
              "Numerical differences are review flags only; matching numbers do not establish correct table associations.",
              "Flowchart arrows and branches require separate verification; this pilot does not reconstruct flowchart logic.",
              "Population information is retained during extraction; applicability to adults still requires review.", "",
              "Next: review the generated pilot_results_*.zip for quality comparison.",
              "After review and rule selection, prepare the batch script for all 39 documents.", ""]
    for rec in manifest["pages"]:
        report.append(f"{rec['evidence_id']} / PDF {rec['pdf_page']}: {rec['status']}")
        if "error" in rec:
            report.append("  " + rec["error"])
    for item in manifest["documents"]:
        if "error" in item:
            report.append(item["evidence_id"] + ": " + item["error"])
    (run_dir / "CHECK_REPORT.txt").write_text("\n".join(report), encoding="utf-8-sig")
    archive = output / f"pilot_results_{stamp}.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(run_dir.rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(run_dir))
    print(f"\nExtracted {extracted}/9 pages. Human review remains PENDING.", flush=True)
    print(f"SEND THIS ZIP: {archive}", flush=True)
    return 0 if extracted == 9 else 1


if __name__ == "__main__":
    try:
        raise SystemExit(run())
    except KeyboardInterrupt:
        print("\nStopped. Partial files remain in the new run folder; originals are unchanged.")
        raise SystemExit(130)
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", flush=True)
        raise SystemExit(1)
