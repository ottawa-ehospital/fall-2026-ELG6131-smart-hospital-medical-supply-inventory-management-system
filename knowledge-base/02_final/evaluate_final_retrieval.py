#!/usr/bin/env python3
"""Read-only Final v2 retrieval evaluation. Run on the Mac with the shared project key."""
import argparse, csv, fcntl, hashlib, json, os, statistics, time, zipfile
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path

STORE = 'vs_6b0b8beaecd481918bc768eeb4cf610b'
OLD = {'E003','E006','E008','E009','E011','E015','E016','E025','E034','E036','E038','E039'}
IDS = {f'E{i:03d}' for i in range(1,40)}
CHUNK = {'type':'static','static':{'max_chunk_size_tokens':800,'chunk_overlap_tokens':160}}
SEARCH = {'max_num_results':50,'rewrite_query':False,'ranking_options':{'ranker':'auto','score_threshold':0.0}}
HASHES = {'manifest.json':'881566e3b432388f0b947a262db47c0ce570f48a8e20d7d0834a6393f0144781','evaluation/questions.json':'d0122a33caf734947602f7414e25a0f4fe73d1834dd0cb38908991ca8dd30f46','vector_store_final_800/Member3_Handoff_Final/file_id_map.json':'b57da1578655223ece27d8ae31e0f78ef29682ada6ca5a339d740fb231039e7b'}
METRICS = ['source_hit_at_1','source_hit_at_5','source_mrr_at_5','chunk_source_hit_at_5','chunk_source_mrr_at_5']
def now(): return datetime.now(timezone.utc).isoformat()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def dump(p,obj):
    tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,p)
def require(ok,msg):
    if not ok: raise ValueError(msg)
def score(hits, expected, mapping):
    distinct=[]; annotated=[]
    for i,h in enumerate(hits,1):
        eid=mapping[h['file_id']]
        require(any(c.get('text','').strip() for c in h.get('content',[])), 'Empty text in search hit.')
        if eid not in distinct: distinct.append(eid)
        annotated.append({**h,'chunk_rank':i,'evidence_id':eid})
    sr=distinct.index(expected)+1 if expected in distinct else None
    cr=next((h['chunk_rank'] for h in annotated if h['evidence_id']==expected),None)
    return {'source_hit_at_1':int(sr==1),'source_hit_at_5':int(sr is not None and sr<=5),'source_mrr_at_5':1/sr if sr is not None and sr<=5 else 0.0,'chunk_source_hit_at_5':int(cr is not None and cr<=5),'chunk_source_mrr_at_5':1/cr if cr is not None and cr<=5 else 0.0,'expected_source_rank_in_50_chunks':sr,'first_expected_chunk_rank':cr,'top5_distinct_sources':distinct[:5],'chunks_returned':len(hits),'distinct_sources_returned':len(distinct)},annotated

def inputs(root):
    for n,h in HASHES.items(): require(sha(root/n)==h, 'Input hash differs: '+n)
    manifest=load(root/'manifest.json'); questions=load(root/'evaluation/questions.json'); files=load(root/'vector_store_final_800/Member3_Handoff_Final/file_id_map.json'); store=load(root/'vector_store_final_800/Member3_Handoff_Final/store_info.json')
    require(store['vector_store_id']==STORE and store['chunking_strategy']==CHUNK,'Unexpected store/configuration.')
    require(len(files)==39 and {f['evidence_id'] for f in files}==IDS and len({f['file_id'] for f in files})==39,'Unexpected file mapping.')
    byid={f['evidence_id']:f for f in files}
    require(len(manifest['documents'])==39 and {d['evidence_id'] for d in manifest['documents']}==IDS,'Unexpected manifest.')
    for d in manifest['documents']:
        require(sha(root/d['file'])==d['sha256']==byid[d['evidence_id']]['sha256'],'Corpus mismatch: '+d['evidence_id'])
    require(len(questions)==39 and {q['question_id'] for q in questions}=={f'Q{i:02d}' for i in range(1,40)} and {q['primary_evidence_id'] for q in questions}==IDS and not any(q.get('additional_evidence_ids') for q in questions),'Unexpected question labels.')
    with zipfile.ZipFile(root/'evaluation/midterm_baseline/Evaluation_Results.zip') as z:
        baseline=json.loads(z.read('summary.json')); oldquestions=json.loads(z.read('evaluation/questions.json'))
    require({q['primary_evidence_id'] for q in oldquestions}==OLD and len(oldquestions)==12,'Unexpected baseline question set.')
    byqid={q['question_id']:q for q in questions}
    require(all(q['query']==byqid[q['question_id']]['query'] and q['primary_evidence_id']==byqid[q['question_id']]['primary_evidence_id'] for q in oldquestions),'Baseline queries differ.')
    require(baseline['protocol']['search']==SEARCH,'Baseline retrieval settings differ.')
    return sorted(questions,key=lambda q:q['question_id']),{f['file_id']:f['evidence_id'] for f in files},baseline

def evaluate(root,client,questions,mapping,baseline):
    out=root/'evaluation_final_800'; out.mkdir(exist_ok=True); recordsdir=out/'records'; recordsdir.mkdir(exist_ok=True)
    identity={'store_id':STORE,'chunking':CHUNK,'search':SEARCH,'hashes':HASHES,'baseline_sha256':sha(root/'evaluation/midterm_baseline/Evaluation_Results.zip'),'protocol_version':1}
    identitypath=out/'protocol.json'
    if identitypath.exists(): require(load(identitypath)==identity,'Existing run uses different settings.')
    else: dump(identitypath,identity)
    v=client.vector_stores.retrieve(vector_store_id=STORE); fs=list(client.vector_stores.files.list(vector_store_id=STORE,limit=100)); details=[f.model_dump(mode='json') for f in fs]
    require(v.status=='completed' and len(fs)==39 and {f.id for f in fs}==set(mapping) and all(f.status=='completed' for f in fs) and all(d.get('chunking_strategy')==CHUNK for d in details),'Live index differs from handoff or is incomplete.')
    dump(out/'index_verified.json',{'checked_at':now(),'store':v.model_dump(mode='json'),'files':details})
    print('LIVE INDEX VERIFIED: 39/39; read-only search begins.',flush=True)
    records=[]
    for i,q in enumerate(questions,1):
        qid=q['question_id']; expected=q['primary_evidence_id']; group='original_12' if expected in OLD else 'new_27'; p=recordsdir/(qid+'.json')
        if p.exists():
            r=load(p); require(r['question_id']==qid and r['query']==q['query'] and r['expected_source']==expected and r['group']==group,'Saved query mismatch: '+qid)
            metrics,hits=score(r['hits'],expected,mapping); require(metrics==r['metrics'],'Saved metrics mismatch: '+qid)
            print(f'[{i}/39] {qid}: resumed',flush=True)
        else:
            started=now(); t=time.perf_counter(); response=client.vector_stores.search(vector_store_id=STORE,query=q['query'],**SEARCH); elapsed=time.perf_counter()-t
            raw=[h.model_dump(mode='json') for h in response.data]; metrics,hits=score(raw,expected,mapping)
            r={'question_id':qid,'query':q['query'],'expected_source':expected,'group':group,'started_at':started,'elapsed_seconds':elapsed,'metrics':metrics,'hits':hits,'response':response.model_dump(mode='json')}; dump(p,r)
            print(f'[{i}/39] {qid}: expected {expected}; source rank={metrics["expected_source_rank_in_50_chunks"]}; chunk rank={metrics["first_expected_chunk_rank"]}',flush=True)
        records.append(r)
    require(len(records)==39,'Incomplete run.')
    def agg(rs): return {'questions':len(rs),**{k:statistics.mean(r['metrics'][k] for r in rs) for k in METRICS},'median_latency_seconds':statistics.median(r['elapsed_seconds'] for r in rs)}
    groups={g:agg([r for r in records if r['group']==g]) for g in ('original_12','new_27')};groups['all_39']=agg(records)
    summary={'generated_at':now(),'protocol':identity,'final_metrics':groups,'historical_midterm_metrics':baseline['metrics'],'limitations':'Development questions used in cleaning checks; single primary source label; no independent holdout or exhaustive relevance judgements. Hit@5 equals Recall@5 for this label only. Ranker auto version may change over time. Passage adequacy and chatbot answer quality not measured by these metrics.'}
    dump(out/'summary.json',summary);dump(out/'retrieval_results.json',{'protocol':identity,'records':records})
    rows=[{'question_id':r['question_id'],'group':r['group'],'expected_source':r['expected_source'],**r['metrics'],'top5_distinct_sources':' | '.join(r['metrics']['top5_distinct_sources']),'elapsed_seconds':r['elapsed_seconds']} for r in records]
    with (out/'per_question_metrics.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    lines=['# Final v2 passage review (unscored)','Review first five raw chunks against reference passages; source rank alone does not establish adequacy. Do not infer missing PDF page markers.','']
    for q,r in zip(questions,records):
        lines.extend([f'## {q["question_id"]} / {q["primary_evidence_id"]}',q['query'],'Reference answer:',q['expected_answer'],'Reference passages:',q['supporting_passage'],'Review: pending.',''])
        for h in r['hits'][:5]: lines.extend([f'### Chunk {h["chunk_rank"]} / {h["evidence_id"]} / score={h.get("score")}','\n'.join(c.get('text','') for c in h['content']),''])
    (out/'passage_review.md').write_text('\n\n'.join(lines),encoding='utf-8')
    archive=out/'Final_Retrieval_Results.zip';tmp=archive.with_suffix('.tmp')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
        for n in ['protocol.json','summary.json','retrieval_results.json','per_question_metrics.csv','passage_review.md','index_verified.json']: z.write(out/n,n)
        z.write(root/'evaluation/questions.json','questions.json');z.write(Path(__file__).resolve(),'evaluate_final_retrieval.py')
    os.replace(tmp,archive)
    print('COMPLETE: 39/39 formal retrieval runs saved.',flush=True)
    for g,s in groups.items(): print(f'{g}: Hit@1={s["source_hit_at_1"]:.4f}; Hit@5={s["source_hit_at_5"]:.4f}; MRR@5={s["source_mrr_at_5"]:.4f}',flush=True)
    print('RESULTS ZIP:',archive,flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path.home()/'Downloads/DTI6302_Final_v2');p.add_argument('--check-only',action='store_true');a=p.parse_args();root=a.root.expanduser().resolve()
    questions,mapping,baseline=inputs(root);print('LOCAL CHECK PASS: 39 files, 39 questions, 12 identical baseline queries.',flush=True)
    if a.check_only:return
    from openai import OpenAI
    out=root/'evaluation_final_800';out.mkdir(exist_ok=True)
    with (out/'run.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        key=getpass('Enter API Key: ').strip();require(bool(key),'No API key entered.')
        with OpenAI(api_key=key,base_url='https://api.openai.com/v1',timeout=90,max_retries=2) as client: evaluate(root,client,questions,mapping,baseline)
if __name__=='__main__':
    try: main()
    except KeyboardInterrupt: print('\nInterrupted. Saved per-question results retained. Rerun the same command.');raise SystemExit(130)
    except Exception as e:
        # Do not print exception payloads that may include credentials or request headers.
        print('STOP:', type(e).__name__, str(e) if isinstance(e,(ValueError,FileNotFoundError,KeyError)) else 'Check local/API access; saved records retained.');raise SystemExit(1)
