# DTI6302 Project 6 | Member 2 source-code handoff

## Scope
This archive is for Member 3 to merge into the group source-code submission. It preserves the recovered Member 2 code from the midterm and final phases separately. The two build_vector_store.py files are DIFFERENT versions. Do not overwrite one with the other. It supplements, rather than replaces, the earlier Member3_Handoff.zip and Member3_Handoff_Final.zip (runtime configuration and citation mapping). It does not include Member 1 or Member 3 source code, the original PDFs, full corpus, evaluation answers, raw API outputs, patient records, credentials, or environment directories. No new API operations were performed for this archive.

## Code inventory / execution order
| Phase | File | Purpose / prerequisite |
|---|---|---|
| Midterm | 01_pilot/pilot_extract.py | 9-page extraction pilot; original PDF directory |
| Midterm | 02_batch/batch_extract.py | 39-source batch extraction; original PDFs; RUN_BATCH.cmd is the historical Windows launcher |
| Midterm | 03_header_fix/changes.json | Historical journal-name correction record, not executable; no separate original script recovered |
| Midterm | 04_symbol_repair/repair_symbols.py | Apply reviewed page-specific repairs using reviewed_repairs.json and Header_Fix candidate texts |
| Midterm | 05_consolidated_cleaning/consolidate.py | Consolidate reviewed repairs and quarantine; requires symbol_repair result ZIP, rules.json and source_page_metadata.json |
| Midterm | 06_mvp/build_corpus.py | Rebuild bounded 12-source corpus using original MVP package's supporting data |
| Midterm | 06_mvp/verify_package.py | Offline validation of the MVP corpus and optionally original PDF hashes |
| Midterm | 06_mvp/build_vector_store.py | Create/resume 800/160 vector store and smoke tests |
| Midterm | 06_mvp/compare_retrieval.py | Compare 800/160 vs 400/80 on 12 questions; requires the first builder's original state.json and related inputs |
| Final | audit/prepare_candidate_snapshot.py | Historical offline candidate-generation snapshot; draft only, NOT a final clean-room corpus builder |
| Final | build_vector_store.py | Reuse 12 file IDs, upload 27 new files, create independent 39-file 800/160 store and smoke tests |
| Final | evaluate_final_retrieval.py | Read-only direct retrieval against the recorded final store; 39 queries, grouped metrics, saved raw results |

## Historical inputs and where to place the scripts
The source archive is not a self-contained dataset. Keep the original working packages separately for reproducibility and use only approved corpus files as indexing inputs. Obtain these from the existing group/project archive if needed:
- Member 1: `Yupu Zhao_Part1_Midterm.zip` (PDFs, Evidence Metadata.xlsx, Final Clinician Ground Truth.xlsx).
- `DTI6302_Pilot_Package_v1.zip`, `DTI6302_Batch_Package_v1.zip`, `batch_results_20261029_004108_841696.zip`, `DTI6302_Header_Fix_v1.zip`, `DTI6302_Symbol_Repair_v1.zip`, `symbol_repair_20261029_110031_279503.zip`, `DTI6302_Consolidated_Cleaning_v1.zip`.
- `DTI6302_MVP_v1.zip`: extract original working package; put the four 06_mvp Python scripts beside its manifest.json. The comparison script also requires the original 800/160 builder state (`vector_store_800/state.json`); the handoff ZIP is not a substitute for that state. The historical state itself was not recovered in this source archive.
- `DTI6302_Final_v2.zip`: extract original full working package; put final build_vector_store.py beside its manifest.json and keep its evaluation/midterm_baseline subfolder. The evaluation script defaults to ~/Downloads/DTI6302_Final_v2 and accepts --root. It requires the original final mapping and store_info under vector_store_final_800/Member3_Handoff_Final/ (extract the actual final handoff ZIP there if restoring the layout), and the hashes recorded in the script must match.
- `Evaluation_Results.zip` and `Final_Retrieval_Results.zip`: historical evaluation outputs. No fresh experiment is necessary for submission.

The final candidate snapshot uses a historical directory layout relative to its own path, two intermediate JSON exports of Member 1's spreadsheets, the old handoff mapping, original PDF files, MVP corpus and consolidated candidates. It writes a draft and was followed by additional review/edits. The exact intermediate exports and every ad hoc edit are not supplied as an independently runnable build pipeline. Preserve the approved Final v2 corpus and audit records rather than regenerating it from this snapshot. The header fix likewise has a change log, not recovered standalone code. These limits are explicitly retained for reproducibility honesty.

## Dependencies and safe operation
- Recommended Python 3.13. Midterm batch manifest records Python 3.13.18 / Windows / PyMuPDF 2.0; final local environment was Python 3.13 / macOS arm64, OpenAI SDK 3.60.0 and python-dotenv 1.2.4 as shown in the historical installation output. These are recorded versions, not a verified cross-platform dependency lock. requirements.txt lists the dependency families; the older extraction scripts require the historical PyMuPDF Markdown interface, which may differ in other releases. The final evaluator imports fcntl and expects a POSIX environment (macOS/Linux).
- Historical README files contain Windows paths or former Mac working paths; use the actual project paths or supported command flags. Do not run the historical Windows launcher on macOS.
- `python build_vector_store.py --check-only` (from the appropriate complete working package) and `python evaluate_final_retrieval.py --root <actual-final-root> --check-only` perform local validation. Do not run cloud-writing builders just to merge source code; they may create billable resources. Keep historical vector stores and state unchanged.
- Credentials must be supplied locally using the appropriate shared project key, environment or hidden input according to the original scripts. Never commit .env files or keys. Historical cloud resource IDs are not credentials, but keep course-project configurations within authorized access. Do not publish corpus/PDFs or patient information without permission; never index evaluation answers, audit notes or source code.

## Validation of this source archive
All 11 recovered Python files were syntax-compiled without executing them. The batch script SHA-256 matches the historical batch-run manifest; both comparison/evaluation scripts were matched byte-for-byte to saved result archives. The original scripts were retained unchanged. SOURCE_INVENTORY.csv records their exact origin and hashes. ZIP integrity and a pattern-based API-key scan were checked. No new live API test or full pipeline reproduction was attempted; no claim is made that unsaved transient code was recovered. The final integrated application and GitHub/Brightspace submissions remain Member 3 / Member 1 responsibilities as assigned.
