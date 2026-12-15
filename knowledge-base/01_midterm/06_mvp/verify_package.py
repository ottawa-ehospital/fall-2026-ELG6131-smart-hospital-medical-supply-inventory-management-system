"""Offline integrity and passage-coverage checks. No third-party packages or API key."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

BASE=Path(__file__).resolve().parent
EXPECTED='E003 E006 E008 E009 E011 E015 E016 E025 E034 E036 E038 E039'.split()
def read_json(p):return json.loads(p.read_text(encoding='utf-8'))
def norm(t):
    # Only known HTML tags: do not consume mathematical < signs as tags.
    t=re.sub(r'</?(?:sup|sub|u|mark|b|i|em|strong)(?:\s[^>]*)?>|<br\s*/?>','',t)
    return re.sub(r'[^a-z0-9]','',t.lower())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(condition,message):
    if not condition:raise ValueError(message)

def verify(pdf_root=None):
    m=read_json(BASE/'manifest.json');sources=read_json(BASE/'sources.json')
    sm={s['evidence_id']:s for s in sources}
    need(sorted(sm)==EXPECTED,'Source list differs from approved 12 IDs.')
    need(sorted(d['evidence_id'] for d in m['documents'])==EXPECTED,'Manifest IDs differ.')
    print('[1/4] Checking the 12 corpus files and checksums...',flush=True)
    need(sorted(p.name for p in (BASE/'corpus').iterdir())==[e+'.txt' for e in EXPECTED],
         'corpus must contain exactly the 12 approved text files, with no extra files.')
    texts={};page_count=0
    for d in m['documents']:
        eid=d['evidence_id'];p=BASE/d['file']
        need(sha(p)==d['sha256'],'Modified or damaged corpus file: '+p.name)
        need(sha(BASE/'audit/input_candidates'/f'{eid}.md')==sm[eid]['candidate_sha256'],'Input candidate changed: '+eid)
        texts[eid]=p.read_text(encoding='utf-8')
    print('[2/4] Checking source headers and original PDF page markers...',flush=True)
    for d in m['documents']:
        eid=d['evidence_id'];t=texts[eid];s=sm[eid]
        need(f"Publication year: {s['year']}" in t and s['source_url'] in t and s['title'] in t,'Source header incomplete: '+eid)
        markers=re.findall(r'\[Evidence ID: (E\d{3}) \| Source file: (E\d{3}\.pdf) \| PDF page: (\d+)\]',t)
        need(all(x[0]==eid and x[1]==eid+'.pdf' for x in markers),'Cross-document marker: '+eid)
        need([int(x[2]) for x in markers]==d['included_pages'],'Page order/count differs: '+eid)
        need('\ufffd' not in t and '<!--' not in t,'Unresolved extraction marker: '+eid)
        need(not re.search(r'(?mi)^#+\s*\**references\**\s*$',t),'Reference section remains: '+eid)
        page_count+=len(markers)
        if pdf_root is not None:
            p=pdf_root/s['pdf_filename']
            need(p.is_file(),'Source PDF not found: '+str(p))
            need(sha(p)==s['pdf_sha256'],'Source PDF version differs: '+s['pdf_filename'])
    need(page_count==m['included_page_segments'],'Total page segment mismatch.')
    print('[3/4] Checking passage coverage for 12 development questions...',flush=True)
    qs=read_json(BASE/'evaluation/questions.json');passages=0
    need(len(qs)==12 and {q['primary_evidence_id'] for q in qs}==set(EXPECTED),'Question/source mapping differs.')
    for q in qs:
        eid=q['primary_evidence_id'];t=texts[eid]
        pages=[int(x) for x in re.findall(r'P\d+:\s*(\d+)',q['pdf_pages'])]
        need(all(f'PDF page: {n}]' in t for n in pages),'Supporting page omitted: '+q['question_id'])
        quoted=re.findall('“(.*?)”',q['supporting_passage'],re.S)
        need(bool(quoted),'No supporting passages: '+q['question_id'])
        for passage in quoted:
            need(norm(passage) in norm(t),'Supporting passage differs: '+q['question_id'])
            passages+=1
    print('[4/4] Checking audit completeness and source hashes...',flush=True)
    rows=[json.loads(l) for l in (BASE/'audit/page_audit.jsonl').read_text(encoding='utf-8').splitlines()]
    need(len(rows)==m['source_pages'],'Source page audit incomplete.')
    for d in m['documents']:
        rows_e=[r for r in rows if r['evidence_id']==d['evidence_id']]
        need([r['pdf_page'] for r in rows_e]==list(range(1,d['source_pages']+1)),'Source page coverage gap.')
        need(all(r['source_pdf_sha256']==d['source_pdf_sha256'] for r in rows_e),'PDF hash differs in audit.')
    result=dict(status='PASS_OFFLINE_PACKAGE_CHECK',documents=12,source_pages=m['source_pages'],included_page_segments=page_count,questions=12,supporting_passages_present=passages,local_pdf_hashes_checked=pdf_root is not None,api_called=False,vector_store_created=False,retrieval_evaluated=False,limits='Integrity and normalized passage presence only; not full clinical accuracy or retrieval quality validation.')
    (BASE/'LOCAL_CHECK.txt').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8-sig')
    print(f'PASS: 12 documents; {passages} supporting passages retained.',flush=True)
    print('PDF hashes: '+('12 matched.' if pdf_root else 'not checked locally (no --pdf-root supplied).'),flush=True)
    print('No API calls. No vector store created. Saved: LOCAL_CHECK.txt',flush=True)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--pdf-root',type=Path)
    a=p.parse_args()
    try:verify(a.pdf_root)
    except (OSError,ValueError,KeyError) as exc:
        print('FAIL: '+str(exc),file=sys.stderr,flush=True);sys.exit(1)
