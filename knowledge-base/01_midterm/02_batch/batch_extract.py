"""DTI6302 Member 2: local batch extraction, conservative cleaning and review queue.

Requires the existing dti6302 environment (PyMuPDF 2.0). No API or credentials.
All outputs are candidates, NOT approved evidence or a vector-store upload folder.
Run with python -u batch_extract.py. See RUN_ME.txt for Windows instructions.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import platform
import re
import sys
import time
import zipfile
import csv

VERSION = "1.0"
EXPECTED_IDS = [f"E{i:03d}" for i in range(1, 40)]
MD_OPTIONS = dict(use_ocr=False, header=True, footer=True, write_images=False,
                  embed_images=False, force_text=True, show_progress=False)
# Observations apply ONLY to the exact source bytes reviewed in the pilot.
PILOT_HASHES = {
    "E001": "ef8d5debd10c5262ebdd4e214bf591b8ae58018c80c5f5a455c4cedad33f6ae0",
    "E038": "e32f9fa8ecf283487a4a028afcf40687ab40efa7ca391ae40991461adcc42778",
    "E039": "543033b6ddbd284d9d6c7695757e754207906b6bf6b3fe8a7de73ecb0270679d",
}
PILOT_ISSUES = {
    ("E001", 1): "Title formatting artifact; publication sidebar interrupts summary",
    ("E001", 7): "Table continuation note merged into final data row",
    ("E001", 11): "Split table header; footnote merged into final data row",
    ("E038", 4): "First/second treatment lines merged; graphical evidence symbols missing",
    ("E038", 7): "Graphical evidence-level symbols missing from prose",
    ("E039", 18): "Flowchart steps/branches absent; source Appendix G contains alternative text",
    ("E039", 24): "Rotated topic labels broken; recommendation 16 split across rows",
}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def locate_root(script):
    # Windows 'Extract all' commonly adds one or more wrapper directories.
    for parent in script.resolve().parents:
        if parent.name.casefold() == "member2_mvp":
            return parent
    return None


def normalize_line(text):
    # Used only to compare whole lines, not to rewrite medical wording.
    text = re.sub(r"</?(?:b|i|u|strong|em)>", "", text)
    text = re.sub(r"^[#>]+\s*", "", text.strip())
    return re.sub(r"\s+", " ", text.replace("**", "").replace("_", "")).strip()


def page_margin_lines(page):
    found = set()
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            box = line["bbox"]
            if box[3] <= page.rect.height * .07 or box[1] >= page.rect.height * .95:
                value = normalize_line("".join(s["text"] for s in line["spans"]))
                if 3 <= len(value) <= 150:
                    found.add(value)
    return found


def clean_markdown(md, current_margins, repeated_margins, printed_label):
    """Drop only repeated whole margin lines and standalone source page numbers.

    No guessed dehyphenation, clinical rewording, table repair, or number changes.
    Every deleted nonblank line is logged; untouched layout.md is kept.
    """
    lines = md.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    nonblank = [i for i, line in enumerate(lines) if line.strip()]
    edge = set(nonblank[:3] + nonblank[-3:])
    result, removed = [], []
    for i, line in enumerate(lines):
        value = normalize_line(line)
        reason = None
        if value in current_margins and value in repeated_margins:
            reason = "repeated_margin_whole_line"
        elif i in edge and (re.fullmatch(r"Page\s+\d+\s+of\s+\d+", value, re.I)
                            or (printed_label and value == printed_label and value.isdigit())):
            reason = "standalone_page_number"
        if reason:
            removed.append({"markdown_line": i + 1, "text": line, "reason": reason})
        else:
            result.append(line.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(result)).strip() + "\n", removed


def image_fraction(page):
    # Largest raster image, not an exact union; vector diagrams can evade this.
    areas = []
    for info in page.get_image_info():
        x0, y0, x1, y1 = info["bbox"]
        width = max(0, min(x1, page.rect.width) - max(0, x0))
        height = max(0, min(y1, page.rect.height) - max(0, y0))
        areas.append(width * height / max(1, page.rect.width * page.rect.height))
    return max(areas, default=0)


def signals(raw, md, fraction):
    flags = []
    table_lines = [line for line in md.splitlines() if re.match(r"^\s*\|.*\|\s*$", line)]
    if table_lines:
        flags.append("TABLE_REVIEW")
        if len({len(line.split("|")) for line in table_lines}) > 1:
            flags.append("TABLE_COLUMN_COUNTS_DIFFER")
    if len(raw.strip()) < 200:
        flags.append("LOW_TEXT")
    if fraction >= .30:
        flags.append("LARGE_IMAGE_REVIEW")
    if len(raw.strip()) >= 200 and len(md.strip()) < .55 * len(raw.strip()):
        flags.append("TEXT_LENGTH_DROP")
    if "\ufffd" in raw + md:
        flags.append("REPLACEMENT_CHARACTER")
    numbers = lambda t: set(re.findall(r"\d+(?:\.\d+)?", t))
    missing = sorted(numbers(raw) - numbers(md))
    if missing:
        flags.append("NUMERIC_TOKEN_DIFFERENCE")
    if re.search(r"\b(?:algorithm|flow\s*chart|flow\s*diagram)\b", raw, re.I):
        flags.append("POSSIBLE_DIAGRAM")
    if re.search(r"\b(?:adolescen\w*|pediatric|paediatric|children|bipolar)\b", raw, re.I):
        flags.append("POPULATION_SCOPE_REVIEW")
    if re.search(r"[A-Za-z]-\s*\n\s*[A-Za-z]", md):
        flags.append("LINE_END_HYPHEN_REVIEW")
    return flags, missing, len(table_lines)


def write_csv(path, records, fields):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for rec in records:
            row = {k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                   for k, v in rec.items()}
            # Prevent Excel from interpreting PDF-derived strings as formulas.
            row = {k: "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v
                   for k, v in row.items()}
            writer.writerow(row)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Override original E001-E039 PDF directory")
    parser.add_argument("--output", type=Path, help="Parent of timestamped batch results")
    parser.add_argument("--ids", nargs="+", help="Optional subset for debugging; default ALL 39")
    args = parser.parse_args()
    root = locate_root(Path(__file__))
    if not args.source and root is None:
        parser.error("Extract the package inside Member2_MVP (subfolders are OK), or provide --source and --output.")
    if not args.output and root is None:
        parser.error("Provide --output when outside Member2_MVP.")
    source = (args.source or root.parent / "Yupu Zhao_Part1_Midterm" /
              "Yupu Zhao_Part1_Midterm" / "Final Evidence Collection").expanduser().resolve()
    output = (args.output or root / "batch").expanduser().resolve()
    if output == source or source in output.parents:
        parser.error("Output must be outside the original PDF directory.")
    ids = args.ids or EXPECTED_IDS
    if len(set(ids)) != len(ids) or any(eid not in EXPECTED_IDS for eid in ids):
        parser.error("--ids must be unique IDs from E001 through E039.")
    missing = [eid for eid in ids if not (source / f"{eid}.pdf").is_file()]
    if missing:
        parser.error(f"Missing PDFs: {', '.join(missing)}\nSource: {source}")
    import pymupdf
    installed = version("pymupdf")
    if installed != "2.0" or not hasattr(pymupdf.Document, "to_markdown"):
        parser.error(f"Expected existing PyMuPDF 2.0; found {installed}. Do not upgrade automatically; send this error.")

    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
    run_dir = output / f"run_{stamp}"
    run_dir.mkdir(parents=True, exist_ok=False)
    manifest = {"script_version": VERSION, "script_sha256": digest(Path(__file__)),
                "started_at": datetime.now().astimezone().isoformat(),
                "python_version": platform.python_version(), "platform": platform.system(),
                "pymupdf_version": installed, "source_directory": str(source),
                "requested_ids": ids, "markdown_options": MD_OPTIONS,
                "scope": "ALL_39" if set(ids) == set(EXPECTED_IDS) else "SUBSET",
                "target_population": "Adults with depression; passage-level applicability NOT adjudicated",
                "target_user": "Doctors", "indexing_approved": False,
                "section_status": "Heading candidates only; inherited headings may be wrong",
                "run_status": "RUNNING", "documents": [], "pages": []}
    start = time.monotonic()
    log = (run_dir / "run_log.txt").open("w", encoding="utf-8", buffering=1)

    def say(message):
        print(message, flush=True)
        log.write(message + "\n")

    say(f"DTI6302 stage 2: {len(ids)} PDFs. Candidates only; no uploads.")
    say(f"Source: {source}\nOutput: {run_dir}")
    say("Each new run uses a new folder. Original PDFs are read-only.")
    save_json(run_dir / "manifest.json", manifest)
    interrupted = False
    try:
        for di, eid in enumerate(ids, 1):
            src = source / f"{eid}.pdf"
            info = {"evidence_id": eid, "source_filename": src.name,
                    "source_sha256": digest(src), "status": "ERROR"}
            manifest["documents"].append(info)
            docdir = run_dir / "documents" / eid
            docdir.mkdir(parents=True)
            say(f"[{di}/{len(ids)}] {eid}: opening and scanning page margins ...")
            try:
                with pymupdf.open(src) as doc:
                    if doc.needs_pass or len(doc) == 0:
                        raise ValueError("Encrypted or empty PDF")
                    info["total_pdf_pages"] = len(doc)
                    info["pilot_source_match"] = info["source_sha256"] == PILOT_HASHES.get(eid)
                    margins = []
                    for pi, page in enumerate(doc, 1):
                        margins.append(page_margin_lines(page))
                        if pi % 50 == 0:
                            say(f"  {eid}: margin scan {pi}/{len(doc)}")
                    counts = Counter(x for values in margins for x in values)
                    repeated = {text for text, count in counts.items() if count >= max(3, math.ceil(len(doc)*.6))}
                    info["repeated_margin_candidates"] = sorted(repeated)
                    sample_pages = {1, (len(doc)+1)//2, len(doc)}
                    section = None
                    section_page = None
                    records = []
                    with (docdir / "raw.txt").open("w", encoding="utf-8") as rawf, \
                         (docdir / "layout.md").open("w", encoding="utf-8") as layoutf, \
                         (docdir / "candidate.md").open("w", encoding="utf-8") as cleanf, \
                         (docdir / "pages.jsonl").open("w", encoding="utf-8") as recordsf:
                        for n, page in enumerate(doc, 1):
                            say(f"  {eid}: page {n}/{len(doc)} ...")
                            rec = {"evidence_id": eid, "source_filename": src.name, "pdf_page": n,
                                   "source_sha256": info["source_sha256"], "status": "ERROR",
                                   "human_review_status": "PENDING", "flags": [], "indexing_approved": False}
                            marker = f"[Evidence ID: {eid} | Source file: {src.name} | PDF page: {n}]\n\n"
                            try:
                                raw = page.get_text()
                                rawf.write(marker + raw + "\n\n")
                                rec["raw_characters"] = len(raw)
                                rec["printed_page_label"] = page.get_label() or None
                                md = doc.to_markdown(pages=[n-1], **MD_OPTIONS)
                                if not isinstance(md, str):
                                    raise TypeError("Expected Markdown string")
                                layoutf.write(marker + md + "\n\n")
                                cleaned, removed = clean_markdown(md, margins[n-1], repeated, rec["printed_page_label"])
                                rec["removed_lines"] = removed
                                fraction = image_fraction(page)
                                flags, missing_numbers, table_count = signals(raw, md, fraction)
                                issue = PILOT_ISSUES.get((eid, n)) if info["pilot_source_match"] else None
                                if issue:
                                    flags.insert(0, "KNOWN_PILOT_ISSUE")
                                    rec["known_issue"] = issue
                                if n in sample_pages:
                                    flags.append("SAMPLE_REVIEW")
                                headings = [normalize_line(h) for h in re.findall(r"^#{1,6}\s+(.+)$", cleaned, re.M)]
                                rec["inherited_heading_candidate"] = section
                                rec["inherited_heading_pdf_page"] = section_page
                                rec["heading_candidates"] = headings
                                # Never guess a section for text preceding the first heading.
                                if headings:
                                    section, section_page = headings[-1], n
                                rec.update(status="EXTRACTED_REVIEW_PENDING", flags=flags,
                                           raw_numeric_tokens_not_in_markdown=missing_numbers,
                                           largest_image_fraction=round(fraction, 4),
                                           markdown_table_lines=table_count,
                                           markdown_characters=len(md), candidate_characters=len(cleaned))
                                cleanf.write(marker + cleaned + "\n")
                            except Exception as exc:
                                rec["error"] = f"{type(exc).__name__}: {exc}"
                                rec["flags"] = ["EXTRACTION_ERROR"]
                                section, section_page = None, None
                                cleanf.write(marker + "[EXTRACTION ERROR: consult original PDF; no usable candidate for this page.]\n\n")
                                say(f"    ERROR: {rec['error']}")
                            records.append(rec)
                            manifest["pages"].append(rec)
                            recordsf.write(json.dumps(rec, ensure_ascii=False) + "\n")
                            recordsf.flush()
                    info["extracted_pages"] = sum(r["status"] == "EXTRACTED_REVIEW_PENDING" for r in records)
                    info["status"] = "EXTRACTED_REVIEW_PENDING" if info["extracted_pages"] == len(doc) else "INCOMPLETE"
                    say(f"  {eid}: exported {info['extracted_pages']}/{len(doc)} pages; review pending")
            except Exception as exc:
                info["error"] = f"{type(exc).__name__}: {exc}"
                say(f"  ERROR reading {eid}: {info['error']}")
            info["source_unchanged"] = digest(src) == info["source_sha256"]
            save_json(run_dir / "manifest.json", manifest)
    except KeyboardInterrupt:
        interrupted = True
        say("Stopped by user; packaging partial results.")

    pages = manifest["pages"]
    complete_docs = sum(d["status"] == "EXTRACTED_REVIEW_PENDING" for d in manifest["documents"])
    complete = complete_docs == len(ids) and all(d.get("source_unchanged") for d in manifest["documents"]) and not interrupted
    manifest["run_status"] = "EXTRACTION_COMPLETE_REVIEW_PENDING" if complete else "INCOMPLETE"
    flag_counts = Counter(flag for p in pages for flag in p["flags"])
    summary = {"requested_documents": len(ids), "completed_documents": complete_docs,
               "recorded_pages": len(pages),
               "extracted_pages": sum(p["status"] == "EXTRACTED_REVIEW_PENDING" for p in pages),
               "flagged_pages": sum(bool(p["flags"]) for p in pages),
               "flag_counts": dict(flag_counts), "elapsed_seconds": round(time.monotonic()-start, 2),
               "run_status": manifest["run_status"], "indexing_approved": False}
    manifest["summary"] = summary
    save_json(run_dir / "manifest.json", manifest)
    fields = ["evidence_id", "pdf_page", "printed_page_label", "status", "human_review_status",
              "flags", "known_issue", "raw_characters", "markdown_characters", "candidate_characters",
              "markdown_table_lines", "largest_image_fraction", "raw_numeric_tokens_not_in_markdown",
              "heading_candidates", "inherited_heading_candidate", "inherited_heading_pdf_page", "error"]
    write_csv(run_dir / "page_checks.csv", pages, fields)
    write_csv(run_dir / "review_queue.csv", [p for p in pages if p["flags"]], fields)
    write_csv(run_dir / "document_inventory.csv", manifest["documents"],
              ["evidence_id", "source_filename", "source_sha256", "total_pdf_pages", "extracted_pages",
               "status", "source_unchanged", "pilot_source_match", "error"])
    note = ["DTI6302 Member 2 — Batch extraction results (all candidates pending review)", "",
            f"Status: {manifest['run_status']}",
            f"Fully exported documents: {complete_docs}/{len(ids)}; successfully extracted pages: {summary['extracted_pages']}/{len(pages)} page records.",
            "Check document counts as well as page counts for completeness; unreadable files may have no page records.",
            f"Pages with review flags: {summary['flagged_pages']}. Flag counts are not error counts.", "",
            "Completed: batch extraction; retained page provenance and candidate headings; recorded file hashes; removed some repeated headers, footers and standalone page numbers.",
            "Not performed: clinical review, automatic table repair, flowchart reconstruction, OCR, upload, chunking or retrieval evaluation.",
            "No candidate.md file is approved for indexing; an absence of flags does not establish accuracy.",
            "Complex tables, numerical associations, graphical evidence grades, cross-page content and section hierarchy still require review.",
            "Population keywords are flags only; entire documents were not removed for mentioning adolescents or bipolar disorder.",
            "Numerical-set comparison checks whether numbers appear, not whether rows, columns, doses, units or negation are correctly associated.",
            "Original PDFs were not modified; raw.txt/layout.md preserve pre-cleaning outputs, and removed lines are recorded in pages.jsonl and manifest.json.", "",
            "Next: review batch_results_*.zip, check completeness and the review queue, then decide which content to index.", "",
            "Flag counts:", *[f"{k}: {v}" for k, v in sorted(flag_counts.items())]]
    (run_dir / "CHECK_REPORT.txt").write_text("\n".join(note) + "\n", encoding="utf-8-sig")
    say(f"\nCompleted documents: {complete_docs}/{len(ids)}; extracted pages: {summary['extracted_pages']}")
    say(f"Status: {manifest['run_status']}")
    log.close()
    archive = output / f"batch_results_{stamp}.zip"
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(run_dir.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(run_dir))
    print(f"SEND THIS ZIP: {archive}", flush=True)
    print("All candidates require review. No OpenAI request was made.", flush=True)
    return 0 if complete else 1


if __name__ == "__main__":
    try:
        raise SystemExit(run())
    except KeyboardInterrupt:
        print("Stopped. Partial output remains; originals are unchanged.", flush=True)
        raise SystemExit(130)
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", flush=True)
        raise SystemExit(1)
