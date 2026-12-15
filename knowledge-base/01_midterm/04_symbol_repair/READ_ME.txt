DTI6302 — Verified symbol repair v1

Objective: Repair the negative signs and ± symbols in Table 2 on PDF page 6 of E022, as well as the mean/SD note on that page, after checking the original page image. This is not a complete cleaning result or approval for indexing.

No dependency installation, API key, network access or PDF re-extraction is required.
Input: Member2_MVP\DTI6302_Header_Fix_v1\candidates (39 files).
The script checks the hashes of all input texts (allowing for Windows/Linux line-ending differences). A mismatch stops execution without overwriting inputs.
Output: Member2_MVP\cleaning\symbol_repair_<timestamp> and a ZIP of the same name.
The output contains all 39 candidate documents and repair_report.json. Thirty-eight documents are copied unchanged; only verified, page-specific replacements are applied to E022.
Identical numbers on other pages are not modified. The original batch and Header_Fix files are retained.

Instructions:
1. Extract the package to Member2_MVP\DTI6302_Symbol_Repair_v1.
2. Open Anaconda Prompt and run:
conda activate dti6302
cd /d "E:\Courses\DTI6302e Health_m Health_Telemedicine\project\Member2_MVP"
python -u "DTI6302_Symbol_Repair_v1\repair_symbols.py"
3. After [4/4] DONE appears, keep the ZIP identified by RESULT ZIP for verification.

If a version mismatch is reported, do not manually change hashes or bypass checks. Re-extract the original Header_Fix ZIP to restore candidate files and rerun.
When viewing .md files, use Notepad's syntax view; do not save changes introduced by switching to formatted view.

Current stage: Batch extraction of 39 documents and 1,007 pages has been verified on Member 2's Windows computer. Journal names have been partially repaired; body symbols and table quality remain under review. Indexing, chunking comparison and retrieval evaluation have not started.
This package is an extensible rule executor with the first set of verified rules. Other encoding errors may remain. Do not upload scripts or reports from this package into the evidence index.
