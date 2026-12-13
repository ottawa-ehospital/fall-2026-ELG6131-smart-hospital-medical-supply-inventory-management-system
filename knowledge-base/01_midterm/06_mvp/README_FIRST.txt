DTI6302 — Member 2 MVP working package v1
Updated: 2026-10-29

Current deliverable: a bounded text corpus of 10 research papers and two clinical guidelines.
Intended users: clinicians. Population: adults with depression.
This is neither the full 39-document collection nor a complete transcription of every PDF.

Current instructions
1. Extract the package to Member2_MVP and ensure verify_package.py is located at:
   Member2_MVP\DTI6302_MVP_v1\verify_package.py
   Avoid duplicate nested folders with the same name.
2. Open Anaconda Prompt and run each line:

conda activate dti6302
cd /d "E:\Courses\DTI6302e Health_m Health_Telemedicine\project\Member2_MVP\DTI6302_MVP_v1"
python -u verify_package.py --pdf-root "..\..\Yupu Zhao_Part1_Midterm\Yupu Zhao_Part1_Midterm\Final Evidence Collection"

3. Progress should display [1/4] through [4/4], followed by:
   PASS: 12 documents; 22 supporting passages retained.
   PDF hashes: 12 matched.
   Results are saved in LOCAL_CHECK.txt in the current folder. Return the last few terminal lines.
   If FAIL appears, return the original error message. Do not reinstall dependencies or rerun old repair packages.

This command requires no network, OpenAI calls or credentials. It does not create a vector store or modify original PDFs.
No .cmd file needs to be run and no security controls need to be disabled.
Existing frontend and backend windows may remain as they are; offline validation is independent of them.

File purposes
- corpus: the only indexing input folder; it should contain exactly 12 .txt files beginning with E.
- sources.json / SOURCE_LIST.md: ID, title, authors, year, link, population and source hash.
- evaluation/questions.json: 12 Member 1 questions, target sources and reference answers. For evaluation only; do not upload to the evidence store.
- audit: pre-cleaning text, previous quarantine records, before/after edits, processing records for 313 pages and review scope. For traceability only; do not index.
- PROJECT_STATUS.txt: current progress and next steps, to be updated later.
- QUALITY_REPORT.txt: check results and coverage limitations.
- build_corpus.py: reproducible build script, not normally needed; it does not overwrite original files.
- verify_package.py: offline validation script to run now.

Next stage
After local validation, create the first vector store and conduct basic retrieval checks.
Prepare the handoff immediately after confirming that Member 3 can access the store in the same OpenAI project, retrieve evidence and cite sources.
Member 2 will then continue the second chunk-size comparison, Recall@5/MRR evaluation, results tables and PPT materials.
Do not delay handoff until all evaluation is complete. Store creation and indexing incur API-related usage; detailed instructions will follow in the next stage.

Evidence boundaries
Retain body text, conclusions and limitations; remove reference lists, author affiliations, publisher sidebars and other non-body content.
The initial version does not index unverified table structures, figure text or known damaged pages. Original material remains in audit records and PDFs.
CANMAT graphical evidence grades were not transcribed; they cannot be inferred from this plain-text version.
The VA/DoD workflow uses the authors' description in Appendix G (PDF pages 122–124), not a reconstructed flowchart.
This stage used automated checks and targeted visual verification of original PDFs, rather than full word-by-word human review or clinical expert certification.
File integrity and retained supporting passages do not guarantee retrieval hits or correct answers.

Credentials and handoff
This package contains no keys; do not share credentials.
Only the necessary deliverables will later be shared with Member 3. API keys must not be written into README files, code or handoff ZIPs.
Keep earlier extraction and repair files without deleting or overwriting them.
