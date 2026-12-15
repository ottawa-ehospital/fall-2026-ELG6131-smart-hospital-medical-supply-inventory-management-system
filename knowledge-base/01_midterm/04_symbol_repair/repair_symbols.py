"""Apply reviewed, page-specific repairs. Python standard library only."""
import argparse
import hashlib
import json
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent

def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, help='Member2_MVP folder')
    args = parser.parse_args()
    root = args.root
    if root is None:
        root = next((p for p in (BASE, *BASE.parents) if p.name.lower() == 'member2_mvp'), None)
    if root is None:
        raise ValueError('Place this package inside Member2_MVP, or pass --root.')
    root = root.resolve()
    source = root / 'DTI6302_Header_Fix_v1' / 'candidates'
    config = json.loads((BASE / 'reviewed_repairs.json').read_text(encoding='utf-8'))
    texts, original_bytes = {}, {}
    print('[1/4] Checking all 39 input files...', flush=True)
    for name, expected in config['input_sha256_lf'].items():
        path = source / name
        original_bytes[name] = path.read_bytes()
        text = path.read_text(encoding='utf-8')
        if digest(text) != expected:
            raise ValueError(f'Input differs from reviewed version: {path}. No repair output was written. Re-extract the original Header_Fix ZIP, then retry.')
        texts[name] = text
    before = texts.copy()
    log = []
    print('[2/4] Applying reviewed repairs to E022, PDF page 6...', flush=True)
    for rule in config['repairs']:
        name = rule['file']
        text = texts[name]
        marker = f"[Evidence ID: {Path(name).stem} | Source file: {Path(name).stem}.pdf | PDF page: {rule['pdf_page']}]"
        if text.count(marker) != 1:
            raise ValueError('Missing or duplicate page marker: ' + marker)
        start = text.index(marker)
        end = text.find('[Evidence ID:', start + len(marker))
        if end < 0:
            end = len(text)
        page = text[start:end]
        if page.count(rule['old']) != rule['expected_count']:
            raise ValueError('Unexpected replacement count: ' + rule['old'])
        page = page.replace(rule['old'], rule['new'])
        texts[name] = text[:start] + page + text[end:]
        log.append(rule)
    print('[3/4] Checking page markers, digits and untouched content...', flush=True)
    markers = re.compile(r'\[Evidence ID: [^\n]+\]')
    for name in texts:
        if markers.findall(before[name]) != markers.findall(texts[name]):
            raise ValueError('Page markers changed: ' + name)
        if re.findall(r'\d+', before[name]) != re.findall(r'\d+', texts[name]):
            raise ValueError('Digits changed: ' + name)
        if name != 'E022.md' and before[name] != texts[name]:
            raise ValueError('Unexpected document change: ' + name)
    output = root / 'cleaning' / ('symbol_repair_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    output.mkdir(parents=True, exist_ok=False)
    candidates = output / 'candidates'
    candidates.mkdir()
    for name, text in texts.items():
        data = text.replace('\n', '\r\n').encode('utf-8') if name == 'E022.md' else original_bytes[name]
        (candidates / name).write_bytes(data)
    report = {
        'status': 'PARTIAL_REPAIR_NOT_APPROVED_FOR_INDEXING',
        'scope': 'E022 PDF page 6 Table 2 numeric signs and its mean/SD note only',
        'review_basis': config['review_basis'],
        'changes': log,
        'replacement_occurrences': sum(x['expected_count'] for x in log),
        'replacement_characters_before': sum(t.count('\ufffd') for t in before.values()),
        'replacement_characters_after': sum(t.count('\ufffd') for t in texts.values()),
        'page_markers': sum(len(markers.findall(t)) for t in texts.values()),
        'input_directory': str(source),
        'output_sha256_lf': {n: digest(t) for n, t in texts.items()},
        'limitations': [
            'Other pages, other symbol defects and table structure remain under review.',
            'Absence of replacement characters does not establish extraction accuracy.',
            'No clinical validation or indexing approval is implied.'
        ]
    }
    (output / 'repair_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    archive = output.with_suffix('.zip')
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
        for path in sorted(output.rglob('*')):
            if path.is_file():
                z.write(path, path.relative_to(output))
    print('[4/4] DONE - partial repair complete; not yet approved for indexing.', flush=True)
    print('Repaired symbols:', report['replacement_characters_before'] - report['replacement_characters_after'])
    print('RESULT ZIP:', archive, flush=True)
    print('Original input files were not modified.', flush=True)

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('ERROR:', exc, file=sys.stderr, flush=True)
        sys.exit(1)
