"""Reproduce the consolidated review package without APIs or third-party modules.
Outputs are review candidates, NOT approved indexing inputs.
"""
import argparse
import collections
import csv
import hashlib
import json
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
MARKER = re.compile(r'\[Evidence ID: (E\d{3}) \| Source file: (E\d{3}\.pdf) \| PDF page: (\d+)\]')
PICTURE = re.compile(r'<!-- Start of picture text -->.*?<!-- End of picture text -->', re.S)
TABLE = re.compile(r'^\|[^\n]*(?:\n\|[^\n]*)*', re.M)

def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

def run(input_zip, output):
    rules = json.loads((BASE / 'rules.json').read_text(encoding='utf-8'))
    metadata = json.loads((BASE / 'source_page_metadata.json').read_text(encoding='utf-8'))
    meta = {(r['evidence_id'], r['pdf_page']): r for r in metadata}
    print('[1/4] Verifying 39 input documents...', flush=True)
    documents = {}
    with zipfile.ZipFile(input_zip) as z:
        if z.testzip() is not None:
            raise ValueError('Input ZIP is damaged.')
        for name, expected in rules['input_sha256_lf'].items():
            text = z.read('candidates/' + name).decode('utf-8').replace('\r\n', '\n')
            if sha(text) != expected:
                raise ValueError('Input version mismatch: ' + name)
            documents[name] = text
    if output.exists():
        raise ValueError('Output already exists; choose a new output folder.')
    print('[2/4] Applying page-specific verified repairs...', flush=True)
    repaired, changes, quarantine, audit, segments, outputs = {}, [], [], [], [], {}
    old_bad = sum(t.count('\ufffd') for t in documents.values())
    for name, text in documents.items():
        eid = Path(name).stem
        matches = list(MARKER.finditer(text))
        if not matches or text[:matches[0].start()].strip():
            raise ValueError('Unexpected preamble or absent page markers: ' + name)
        if [int(m[3]) for m in matches] != list(range(1, len(matches) + 1)):
            raise ValueError('Unexpected page order: ' + name)
        new_doc, kept_doc = [], []
        for i, m in enumerate(matches):
            page_num = int(m[3])
            if m[1] != eid or m[2] != eid + '.pdf':
                raise ValueError('Source marker mismatch.')
            stop = matches[i+1].start() if i+1 < len(matches) else len(text)
            body = text[m.end():stop]
            info = meta[eid, page_num]
            for rule in rules['repairs']:
                if rule['evidence_id'] == eid and rule['pdf_page'] == page_num:
                    if body.count(rule['old']) != rule['count']:
                        raise ValueError('Repair count mismatch: ' + str(rule))
                    body = body.replace(rule['old'], rule['new'])
                    changes.append(rule)
            new_doc.append(m[0] + body)
            spans = []
            # Whole-page holds are reserved for previously reviewed defects;
            # flags alone are never treated as proof of a damaged page.
            if info.get('known_issue'):
                spans.append((0, len(body), 'KNOWN_REVIEWED_PAGE_DEFECT', info['known_issue']))
            else:
                pictures = list(PICTURE.finditer(body))
                for pic in pictures:
                    reason = 'PICTURE_TEXT_CORRUPTED' if '\ufffd' in pic[0] else 'PICTURE_RELATIONS_UNVERIFIED'
                    spans.append((pic.start(), pic.end(), reason,
                                  'Hold extracted picture text until labels, arrows and spatial relations are checked; this is not a claim that every picture is wrong.'))
                for table in TABLE.finditer(body):
                    if any(table.start() < p.end() and table.end() > p.start() for p in pictures):
                        continue
                    # Remove only the outer delimiters; leading/trailing empty
                    # cells are meaningful and must not be stripped away.
                    widths = []
                    for line in table[0].splitlines():
                        cells = re.split(r'(?<!\\)\|', line.strip())
                        cells = cells[1:]
                        if line.rstrip().endswith('|'):
                            cells = cells[:-1]
                        widths.append(len(cells))
                    if '\ufffd' in table[0] or len(set(widths)) != 1:
                        reason = 'TABLE_UNRESOLVED_SYMBOL' if '\ufffd' in table[0] else 'TABLE_COLUMN_COUNT_REVIEW'
                        spans.append((table.start(), table.end(), reason,
                                      'Temporary hold of the complete table block; original data retained. Column-count variation is a review trigger, not proof of incorrect values.'))
            spans.sort()
            cursor, pieces = 0, []
            for start, end, reason, detail in spans:
                if start < cursor:
                    raise ValueError('Overlapping quarantine spans.')
                pieces.append(body[cursor:start])
                content = body[start:end]
                qid = f'{eid}-p{page_num:04d}-q{len(pieces):03d}'
                quarantine.append({'quarantine_id': qid, 'evidence_id': eid,
                    'pdf_page': page_num, 'source_filename': info['source_filename'],
                    'source_sha256': info['source_sha256'], 'reason': reason,
                    'detail': detail, 'body_start': start, 'body_end': end,
                    'content_sha256': sha(content), 'text': content,
                    'decision': 'TEMPORARY_HOLD_NOT_PERMANENT_DELETION',
                    'indexing_approved': False})
                pieces.append('\n\n<!-- EXTRACTION HOLD: ' + qid + '; consult quarantine.jsonl and original PDF. -->\n\n')
                cursor = end
            pieces.append(body[cursor:])
            kept = ''.join(pieces)
            # Save ranges so quarantined text can be reunited with the full repaired source.
            segments.append({'evidence_id': eid, 'pdf_page': page_num,
                             'repaired_body_sha256': sha(body), 'held_ranges': [[a,b] for a,b,_,_ in spans]})
            retained_bad = kept.count('\ufffd')
            issues = list(info['flags'])
            if retained_bad:
                status = 'HOLD_UNRESOLVED_TEXT_SYMBOLS'
            elif info.get('known_issue'):
                status = 'HOLD_KNOWN_PAGE_DEFECT'
            else:
                status = 'CANDIDATE_PENDING_REVIEW'
            # No page is silently approved based on heuristics.
            audit.append({'evidence_id': eid, 'pdf_page': page_num,
                'source_sha256': info['source_sha256'], 'status': status,
                'indexing_approved': False, 'held_blocks': len(spans),
                'remaining_replacement_chars': retained_bad,
                'table_still_present': bool(TABLE.search(kept)),
                'previous_flags': ';'.join(issues),
                'scope_review_pending': True,
                'note': info.get('known_issue') or ''})
            kept_doc.append(m[0] + kept)
        repaired[name] = ''.join(new_doc)
        outputs[name] = ''.join(kept_doc)
        if re.findall(r'\d+', repaired[name]) != re.findall(r'\d+', text):
            raise ValueError('Repair changed digits: ' + name)
        if [m[0] for m in MARKER.finditer(outputs[name])] != [m[0] for m in matches]:
            raise ValueError('Page markers changed: ' + name)
    print('[3/4] Writing candidates, reversible holds and audit records...', flush=True)
    output.mkdir(parents=True)
    for folder, data in [('repaired_full', repaired), ('review_candidates', outputs)]:
        target = output / folder
        target.mkdir()
        for name, content in data.items():
            (target/name).write_text(content, encoding='utf-8')
    with (output/'page_audit.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w=csv.DictWriter(f, fieldnames=list(audit[0]));w.writeheader();w.writerows(audit)
    with (output/'priority_review.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w=csv.DictWriter(f, fieldnames=list(audit[0]));w.writeheader()
        w.writerows(r for r in audit if r['status'].startswith('HOLD_'))
    for filename, records in [('quarantine.jsonl',quarantine),('page_segments.jsonl',segments)]:
        (output/filename).write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in records),encoding='utf-8')
    write_json(output/'new_repairs.json',changes)
    report = {'status':'REVIEW_PACKAGE_NOT_APPROVED_FOR_INDEXING',
        'documents':len(outputs), 'pages':len(audit),
        'new_symbols_repaired':old_bad-sum(t.count('\ufffd') for t in repaired.values()),
        'full_repaired_remaining_replacement_chars':sum(t.count('\ufffd') for t in repaired.values()),
        'retained_candidate_replacement_chars':sum(t.count('\ufffd') for t in outputs.values()),
        'quarantined_replacement_chars':sum(r['text'].count('\ufffd') for r in quarantine),
        'quarantined_blocks':len(quarantine),
        'pages_with_quarantine':sum(bool(r['held_blocks']) for r in audit),
        'quarantine_reason_counts':dict(collections.Counter(r['reason'] for r in quarantine)),
        'page_status_counts':dict(collections.Counter(r['status'] for r in audit)),
        'input_sha256_lf':rules['input_sha256_lf'],
        'review_candidates_sha256_lf':{n:sha(t) for n,t in outputs.items()},
        'all_indexing_approved_false':all(not r['indexing_approved'] for r in audit),
        'limitations':[
            'Automatic routing is not a complete manual quality review.',
            'Picture text is held conservatively, including possibly correct text.',
            'Unresolved prose is retained and its page held, never silently removed.',
            'Non-U+FFFD errors such as 1/4 signs decoded as equals or e decoded as minus may remain.',
            'Tables with consistent column counts can still have incorrect semantic alignment.',
            'Omitted figure/table context can affect nearby prose. Context review is still required.',
            'Population eligibility, section provenance, metadata and retrieval evaluation remain pending.'
        ]}
    assert report['full_repaired_remaining_replacement_chars'] == report['retained_candidate_replacement_chars'] + report['quarantined_replacement_chars']
    assert report['documents']==39 and report['pages']==1007
    write_json(output/'summary.json',report)
    print('[4/4] DONE: consolidated review package created.',flush=True)
    print(json.dumps({k:report[k] for k in ['documents','pages','new_symbols_repaired','quarantined_blocks','page_status_counts']},indent=2))
    return report

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True,help='The previously verified symbol_repair ZIP')
    parser.add_argument('--output',type=Path,default=BASE/('rerun_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')))
    args=parser.parse_args()
    try:
        run(args.input,args.output)
    except Exception as e:
        print('ERROR:',e,file=sys.stderr,flush=True)
        sys.exit(1)
