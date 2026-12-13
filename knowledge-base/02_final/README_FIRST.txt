DTI6302 Project 6 — Member 2 Final v2
Mac instructions

1. Extract the complete project folder. Confirm that the Terminal prompt shows (dti6302-final).
2. From the folder, run python -u build_vector_store.py --check-only to validate local files.
3. Run python -u build_vector_store.py. Enter the shared project API key when prompted (hidden input).
4. The script performs read-only verification of the 12 midterm primary-store file IDs, remote filenames and sizes. It then uploads 27 additional text files and creates a separate 39-file store with static 800/160 chunking. Existing stores are not modified or deleted.
5. Once all 39 files are indexed and six smoke tests pass, vector_store_final_800/Member3_Handoff_Final.zip is generated. Send this ZIP to Member 3 rather than the entire working package.
6. If interrupted or an error occurs, retain vector_store_final_800/state.json and all outputs, and report the terminal results. Do not delete the state or copy the working directory again. The script supports resuming and duplicate prevention. Success is not claimed before actual API execution.

Only the 39 .txt files listed in the manifest under corpus/ will be uploaded. Do not index evaluation/ or audit/.
The two midterm stores and evaluation records remain unchanged; evaluation/midterm_baseline/ preserves historical raw results and Excel files.
See QUALITY_REPORT.txt for scope, processing and unverified content.
The script passed local input validation, syntax checks and simulated end-to-end API tests (27 new files, 12 reused, 39 indexed, six smoke tests, handoff archive creation and duplicate-free resumption). Simulation does not establish actual API or retrieval success.
The formal 39-question retrieval evaluation will be conducted separately. Do not treat smoke-test results as a complete evaluation.
