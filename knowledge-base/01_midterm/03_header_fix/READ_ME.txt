DTI6302 Stage 2: Journal-name encoding correction v1
Input: batch_results_20261029_004108_841696.zip
This step only corrects Journal of A�ective Disorders to Journal of Affective Disorders.
The correct full journal name was found in each document's raw.txt, and the affected pages were confirmed to contain the corresponding journal header. No other content was changed.
Corrections: 40; affected documents: E005, E025, E026.
All 39 candidate documents and 1,007 page provenance markers were retained. Remaining U+FFFD replacement characters: 424.
The character count is not an error-page count and does not cover all possible character errors.

Usage: extract to a separate DTI6302_Header_Fix_v1 folder under Member2_MVP.
No command is required. Original batch results are not overwritten. changes.json records each correction.
All text remains pending review and must not be directly uploaded to the vector store.
Tables, flowcharts and numerical symbols in the body have not yet been repaired. Do not replace all � characters with the same symbol.
