#!/usr/bin/env python3
"""DTI6302: compare 800/160 and 400/80 on the same 12 development queries.
Place beside build_vector_store.py in DTI6302_MVP_v1. Reuses uploaded file IDs.
Writes vector_comparison/ and updates PROJECT_STATUS.txt. Never edits the
800/160 store or backend .env. No model-generated answer or clinical grading.
"""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import sys
import time
import uuid
import zipfile

EXPECTED = {'E003','E006','E008','E009','E011','E015','E016','E025','E034','E036','E038','E039'}
SETTINGS = {
    '800_160': {'type':'static','static':{'max_chunk_size_tokens':800,'chunk_overlap_tokens':160}},
    '400_80': {'type':'static','static':{'max_chunk_size_tokens':400,'chunk_overlap_tokens':80}},
}
SEARCH = {'max_num_results':50,'rewrite_query':False,
          'ranking_options':{'ranker':'auto','score_threshold':0.0}}
METRICS = ['source_hit_at_1','source_hit_at_5','source_mrr_at_5',
           'chunk_source_hit_at_5','chunk_source_mrr_at_5']

class Stop(Exception): pass

def now(): return datetime.now(timezone.utc).isoformat()
def load(path): return json.loads(path.read_text(encoding='utf-8-sig'))
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def dump(path, value):
    temp = path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    os.replace(temp,path)

def check_inputs(root):
    manifest = load(root/'manifest.json')
    source_list = load(root/'sources.json')
    questions = load(root/'evaluation/questions.json')
    baseline = load(root/'vector_store_800/state.json')
    docs = manifest['documents']
    if len(docs) != 12 or {d['evidence_id'] for d in docs} != EXPECTED:
        raise Stop('The agreed 12-document manifest is required.')
    if baseline.get('status') != 'READY_FOR_MEMBER3_ACCESS_TEST':
        raise Stop('The first store must have passed its indexing and smoke checks first.')
    if baseline['chunking_strategy'] != SETTINGS['800_160']:
        raise Stop('Unexpected baseline chunk settings.')
    if set(baseline['files']) != EXPECTED or len({f['file_id'] for f in baseline['files'].values()}) != 12:
        raise Stop('Baseline file ID mapping is incomplete or duplicated.')
    for d in docs:
        path = root/'corpus'/f"{d['evidence_id']}.txt"
        if (root/d['file']).resolve() != path.resolve():
            raise Stop('Unexpected corpus path.')
        if sha(path) != d['sha256'] or baseline['files'][d['evidence_id']]['sha256'] != d['sha256']:
            raise Stop('Corpus differs from the handed-off version. No API changes made.')
    hashes = {n:sha(root/n) for n in ['manifest.json','sources.json','evaluation/questions.json']}
    if baseline['input_hashes'] != hashes:
        raise Stop('The source catalog or questions changed since the first build.')
    if (len(questions) != 12 or len({q['question_id'] for q in questions}) != 12
        or {q['primary_evidence_id'] for q in questions} != EXPECTED
        or len(source_list) != 12 or {s['evidence_id'] for s in source_list} != EXPECTED):
        raise Stop('Expected 12 unique development questions and matching source records.')
    if any(q.get('additional_evidence_ids') for q in questions):
        raise Stop('This evaluator expects exactly one primary relevance label per question.')
    return manifest,questions,baseline,hashes

def score_hits(hits, expected, mapping):
    distinct=[]; annotated=[]
    for rank,hit in enumerate(hits,1):
        if hit['file_id'] not in mapping:
            raise Stop('A result contains an unknown file ID. Review the store contents.')
        eid=mapping[hit['file_id']]
        text='\n'.join(c.get('text','') for c in hit.get('content',[]) if c.get('type')=='text')
        if not text.strip():
            raise Stop('A search hit has no usable text. No metric is reported for this query.')
        annotated.append({**hit,'chunk_rank':rank,'evidence_id':eid})
        if eid not in distinct: distinct.append(eid)
    sr=distinct.index(expected)+1 if expected in distinct else None
    cr=next((h['chunk_rank'] for h in annotated if h['evidence_id']==expected),None)
    return {'source_hit_at_1':int(sr==1),'source_hit_at_5':int(sr is not None and sr<=5),
        'source_mrr_at_5':1/sr if sr is not None and sr<=5 else 0.0,
        'chunk_source_hit_at_5':int(cr is not None and cr<=5),
        'chunk_source_mrr_at_5':1/cr if cr is not None and cr<=5 else 0.0,
        'expected_source_rank_in_50_chunks':sr,'first_expected_chunk_rank':cr,
        'top5_distinct_sources':distinct[:5],'distinct_sources_returned':len(distinct),
        'chunks_returned':len(hits)},annotated

class Comparison:
    def __init__(self,root,client,manifest,questions,baseline,hashes):
        self.root,self.client,self.manifest,self.questions,self.baseline=root,client,manifest,questions,baseline
        self.out=root/'vector_comparison';self.out.mkdir(exist_ok=True)
        self.statepath=self.out/'state.json'
        identity={'input_hashes':hashes,'baseline_store_id':baseline['vector_store_id'],
                  'file_ids':{eid:f['file_id'] for eid,f in baseline['files'].items()},
                  'chunk_settings':SETTINGS,'search':SEARCH,'protocol_version':1}
        self.mapping={fid:eid for eid,fid in identity['file_ids'].items()}
        if self.statepath.exists():
            self.state=load(self.statepath)
            if self.state['identity']!=identity:
                raise Stop('Inputs or evaluation settings changed. Keep the saved run and ask for review.')
        else:
            self.state={'identity':identity,'run_id':uuid.uuid4().hex,'created_at':now(),
                'comparison_store_id':None,'pending_create':False,'records':{},'status':'PREPARED'}
            self.save()
        previous=root/'PROJECT_STATUS.txt'
        if previous.exists() and not (self.out/'PROJECT_STATUS_before_comparison.txt').exists():
            shutil.copyfile(previous,self.out/'PROJECT_STATUS_before_comparison.txt')

    def save(self):
        self.state['updated_at']=now();dump(self.statepath,self.state)

    def progress(self,stage):
        self.state['status']=stage;self.save()
        status=f'''DTI6302 Member 2 / Current progress
Updated (UTC): {now()}
Scope: adult depression; clinician MVP users; 10 research papers and 2 guidelines.

Completed
- Cleaned 12 bounded body texts, retaining IDs, titles, years, links and original PDF page numbers; Windows validation passed.
- 800/160 vector store: 12/12 files indexed, 3/3 basic retrieval checks passed.
- Member3_Handoff.zip checked; handoff to Member 3 confirmed via Teams.

Current stage: {stage}
800/160 store ID: {self.baseline['vector_store_id']}
400/80 store ID: {self.state['comparison_store_id'] or 'Not yet created/recorded'}
Saved retrieval runs: {len(self.state['records'])}/24 (12 questions x 2 configurations).
Evaluation: deduplicate sources from up to 50 chunks and take the first five; one primary relevant-source label per question; Hit@5 equals Recall@5 under this single-label definition; truncated MRR@5.
Supplementary metric: whether any of the first five raw chunks comes from the expected document. None of these metrics measures answer accuracy.

Remaining work
- Check results for both configurations and whether retrieved chunks contain the evidence needed to answer; record issues and repairs where needed.
- Prepare Member 2 final evaluation tables, methods/limitations and PPT materials.
- Obtain Member 3 feedback on project access, chatbot integration, citation display and end-to-end tests.
Earlier successful patient database queries do not establish that the latest integrated group application passes end-to-end testing.

Constraints
The 12 questions are a development set matched to the corpus, not an independent blind test; other potentially relevant sources are not exhaustively labelled.
The cleaned corpus excludes unverified tables/figures and recorded quarantined pages; see QUALITY_REPORT.txt.
The 800/160 handoff store remains unchanged; the evaluation script does not modify backend .env.
'''
        temp=self.root/'PROJECT_STATUS.txt.tmp'
        temp.write_text(status,encoding='utf-8-sig');os.replace(temp,self.root/'PROJECT_STATUS.txt')

    def check_index(self,vsid,label,wait):
        deadline=time.monotonic()+1200
        while True:
            v=self.client.vector_stores.retrieve(vector_store_id=vsid)
            files=list(self.client.vector_stores.files.list(vector_store_id=vsid,limit=100))
            detail=[f.model_dump(mode='json') for f in files]
            dump(self.out/f'index_{label}.json',{'checked_at':now(),'vector_store':v.model_dump(mode='json'),'files':detail})
            ids={f.id for f in files}
            if ids-set(self.mapping): raise Stop('Unexpected extra files in '+label+'.')
            done=sum(f.status=='completed' for f in files)
            print(f'  {label}: {done}/12 indexed; store={v.status}',flush=True)
            if v.status=='expired' or any(f.status in ('failed','cancelled') for f in files):
                raise Stop('Indexing failed/cancelled/expired in '+label+'. Keep all files for review.')
            if v.status=='completed' and ids==set(self.mapping) and done==12:
                if any(f.get('chunking_strategy')!=SETTINGS[label] for f in detail):
                    raise Stop('Unverified or incorrect server chunk settings in '+label+'.')
                return
            if not wait: raise Stop('Baseline is not ready or its files changed; no new store created.')
            if time.monotonic()>=deadline:
                raise Stop('Indexing still pending after 20 minutes. Rerun the same command to resume.')
            time.sleep(5)

    def create_comparison(self):
        if self.state['pending_create']:
            print('Reconciling previous store creation...',flush=True)
            matches=[v for v in self.client.vector_stores.list(limit=100)
                     if (v.metadata or {}).get('comparison_run_id')==self.state['run_id']]
            if len(matches)!=1:
                raise Stop('Interrupted creation cannot be reconciled uniquely. Keep state.json and ask for review; do not create another store.')
            self.state['comparison_store_id']=matches[0].id
            self.state['pending_create']=False;self.save()
        if not self.state['comparison_store_id']:
            self.state['pending_create']=True;self.save()
            try:
                store=self.client.vector_stores.create(
                    name='DTI6302 Adult Depression MVP v1 - 400-80 comparison',
                    file_ids=list(self.mapping),chunking_strategy=SETTINGS['400_80'],
                    metadata={'comparison_run_id':self.state['run_id'],
                              'corpus_version':self.manifest['corpus_version']})
            except Exception as exc:
                if getattr(exc,'status_code',None) in (400,401,403,404,413,422,429):
                    self.state['pending_create']=False;self.save()
                raise
            self.state['comparison_store_id']=store.id
            self.state['pending_create']=False;self.save()
        print('  Comparison store ID: '+self.state['comparison_store_id'],flush=True)

    def evaluate(self):
        stores={'800_160':self.baseline['vector_store_id'],'400_80':self.state['comparison_store_id']}
        total=0
        # Alternate which configuration goes first to reduce simple order effects.
        for i,q in enumerate(self.questions):
            for label in (['800_160','400_80'] if i%2==0 else ['400_80','800_160']):
                total+=1;key=label+':'+q['question_id']
                if key in self.state['records']:
                    print(f"  [{total}/24] {q['question_id']} {label}: using saved result",flush=True)
                    continue
                print(f"  [{total}/24] {q['question_id']} {label}: searching...",flush=True)
                started=now();timer=time.perf_counter()
                result=self.client.vector_stores.search(vector_store_id=stores[label],query=q['query'],**SEARCH)
                seconds=time.perf_counter()-timer
                metrics,hits=score_hits([x.model_dump(mode='json') for x in result.data],q['primary_evidence_id'],self.mapping)
                self.state['records'][key]={'question_id':q['question_id'],'query':q['query'],
                    'expected_source':q['primary_evidence_id'],'configuration':label,
                    'vector_store_id':stores[label],'started_at':started,'elapsed_seconds':seconds,
                    'metrics':metrics,'hits':hits}
                self.save()
                print('    expected-source rank='+str(metrics['expected_source_rank_in_50_chunks'])+
                      '; source Hit@5='+str(metrics['source_hit_at_5']),flush=True)
        self.progress('All 24 retrieval runs completed; exporting results; human passage review remains pending')

    def export(self):
        records=list(self.state['records'].values())
        expected={label+':'+q['question_id'] for label in SETTINGS for q in self.questions}
        if set(self.state['records'])!=expected: raise Stop('Incomplete evaluation; refusing to report 24-query completion.')
        rows=[];summary={}
        for label in SETTINGS:
            selected=[r for r in records if r['configuration']==label]
            summary[label]={'questions':len(selected),**{k:statistics.mean(r['metrics'][k] for r in selected) for k in METRICS},
                            'median_latency_seconds':statistics.median(r['elapsed_seconds'] for r in selected)}
        for r in sorted(records,key=lambda r:(r['question_id'],r['configuration'])):
            rows.append({'question_id':r['question_id'],'configuration':r['configuration'],
                'expected_source':r['expected_source'],**r['metrics'],
                'top5_distinct_sources':' | '.join(r['metrics']['top5_distinct_sources']),
                'elapsed_seconds':round(r['elapsed_seconds'],3)})
        with (self.out/'per_question_metrics.csv').open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
        dump(self.out/'summary.json',{'generated_at':now(),'protocol':self.state['identity'],'metrics':summary,
             'limitations':'Development set; one primary source label/query; no exhaustive relevance judgments; source hit is not passage support or answer correctness.'})
        dump(self.out/'retrieval_results.json',{'search':SEARCH,'records':records})
        lines=['DTI6302: Chunking comparison results (automated metrics; passage review pending)','',
               'Same 12-source corpus and 12 questions; 800/160 vs 400/80, both with 20% overlap.',
               'One retrieval per question per configuration, up to 50 chunks; query rewrite disabled, ranker=auto, score threshold=0.',
               'For a fair comparison, all 12 questions for 800/160 were rerun in this round; the earlier three smoke-test results were not reused.','']
        for label,s in summary.items():
            lines += [label,f"  Source Hit@1: {s['source_hit_at_1']:.4f}",
                f"  Source Hit@5 / single-label Recall@5: {s['source_hit_at_5']:.4f}",
                f"  Source MRR@5: {s['source_mrr_at_5']:.4f}",
                f"  Expected-source Hit@5 among the first five raw chunks: {s['chunk_source_hit_at_5']:.4f}",
                f"  Expected-source MRR@5 among the first five raw chunks: {s['chunk_source_mrr_at_5']:.4f}",
                f"  Median request latency (seconds): {s['median_latency_seconds']:.3f}",'']
        lines += ['Metric definitions:',
            'Source ranking: deduplicate up to 50 chunks by first appearance and take the first five distinct sources.',
            'Each question has one primary relevant-source label; source Hit@5 equals Recall@5 under this single-label definition.',
            'MRR@5: assign 1/rank if the primary source ranks 1–5, or 0 if it ranks lower or is absent; average over 12 questions.',
            'The supplementary chunk metric checks only the expected source ID; it does not establish that a chunk contains the correct answer.',
            'A blank rank means the expected source was absent from the up to 50 returned chunks, not from the entire store.','',
            'Interpretation limits:',
            'Only 12 development questions matched to the selected corpus; their supporting passages were used during cleaning checks. This is not an independent test set.',
            'Other potentially relevant sources were not exhaustively labelled, so a missed designated ID is not necessarily a clinical error.',
            'A source hit does not establish sufficient passage evidence or chatbot answer correctness. See passage_review.md.',
            'Chunk size and absolute overlap both vary between configurations; the overlap ratio remains 20%. This compares configurations.',
            'ranker=auto does not fix the server-side version; only one run was performed and latency includes network effects, so stable speed differences are not established.',
            'Tied high scores on a small sample do not establish a superior configuration; do not automatically replace the 800/160 store used by Member 3.','',
            'Next: return Evaluation_Results.zip for verification, then review passages and prepare final results tables and PPT materials.']
        (self.out/'RESULTS_SUMMARY.txt').write_text('\n'.join(lines),encoding='utf-8-sig')
        review=['# Retrieved passage review (not yet scored)','',
            'For each question, list the reference evidence and the first five raw chunks from both configurations. Human judgment: sufficient / partial / insufficient; note missing information.',
            'Answers and supporting passages remain in local evaluation files and were not uploaded to the vector store.',
            'Record page numbers only from markers actually present in chunks; do not guess missing page numbers.','']
        for q in self.questions:
            review += [f"## {q['question_id']} — {q['primary_evidence_id']}",'',q['query'],'',
                '### Reference answer (Member 1 development label)','',q['expected_answer'],'',
                '### Reference supporting passages and page numbers','',q['supporting_passage'],'']
            for label in SETTINGS:
                r=self.state['records'][label+':'+q['question_id']]
                review += [f'### {label}','',
                    'Human review: pending. Missing information / incorrect associations / page traceability: pending.','']
                for hit in r['hits'][:5]:
                    review += [f"#### Chunk {hit['chunk_rank']} / {hit['evidence_id']} / score={hit.get('score')}",'']
                    review += ['> '+line for line in '\n'.join(c.get('text','') for c in hit['content']).splitlines()]
                    review.append('')
        (self.out/'passage_review.md').write_text('\n'.join(review),encoding='utf-8')
        self.progress('Both stores, 24 retrieval runs, automated metrics and exports completed; passage review / final report / PPT pending')
        archive=self.out/'Evaluation_Results.zip'
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for name in ['summary.json','retrieval_results.json','per_question_metrics.csv',
                         'RESULTS_SUMMARY.txt','passage_review.md','index_800_160.json','index_400_80.json']:
                z.write(self.out/name,name)
            for name in ['PROJECT_STATUS.txt','manifest.json','sources.json','QUALITY_REPORT.txt','evaluation/questions.json']:
                z.write(self.root/name,name)
            z.write(Path(__file__).resolve(),'compare_retrieval.py')
        print('\nCOMPARISON COMPLETE: 12 questions x 2 configurations = 24 saved results.',flush=True)
        for label,s in summary.items():
            print(f"  {label}: source Hit@5={s['source_hit_at_5']:.4f}; source MRR@5={s['source_mrr_at_5']:.4f}",flush=True)
        print('PASSAGE REVIEW: still pending; source hits are not answer correctness.',flush=True)
        print('RESULTS ZIP: '+str(archive.resolve()),flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file',default='../../Example-Chatbot-main_/Example-Chatbot-main/backend/.env')
    parser.add_argument('--check-only',action='store_true')
    args=parser.parse_args();root=Path(__file__).resolve().parent
    print('[1/5] Checking corpus, questions and the handed-off store record...',flush=True)
    inputs=check_inputs(root)
    if args.check_only:
        print('LOCAL CHECK PASS. No API calls.');return 0
    try:
        from build_vector_store import lock_run
    except ImportError:
        raise Stop('Place compare_retrieval.py beside the existing build_vector_store.py.')
    from dotenv import dotenv_values
    from openai import OpenAI
    envpath=Path(args.env_file)
    if not envpath.is_absolute():envpath=root/envpath
    if not envpath.is_file():raise Stop('Backend .env not found. Use --env-file with its path.')
    env=dotenv_values(envpath,interpolate=False);key=(env.get('OPENAI_API_KEY') or '').strip()
    if not key:raise Stop('OPENAI_API_KEY is missing from the local backend .env.')
    out=root/'vector_comparison';out.mkdir(exist_ok=True)
    with lock_run(out/'run.lock'):
        with OpenAI(api_key=key,base_url='https://api.openai.com/v1',
                    organization=env.get('OPENAI_ORG_ID') or None,project=env.get('OPENAI_PROJECT_ID') or None,
                    timeout=60.0,max_retries=0) as client:
            b=Comparison(root,client,*inputs);b.progress('Chunking comparison started; checking the handoff store')
            b.check_index(b.baseline['vector_store_id'],'800_160',False)
            print('[2/5] Creating/resuming 400/80 store using the SAME 12 file IDs...',flush=True)
            b.create_comparison();b.progress('400/80 store created; waiting for indexing')
            print('[3/5] Waiting for the 400/80 index...',flush=True)
            b.check_index(b.state['comparison_store_id'],'400_80',True)
            print('[4/5] Running/resuming 24 retrieval requests...',flush=True)
            b.evaluate()
            print('[5/5] Exporting metrics, raw results and review material...',flush=True)
            b.export()
    return 0

if __name__=='__main__':
    try:sys.exit(main())
    except KeyboardInterrupt:
        print('\nSTOPPED. Keep vector_comparison; run the same command to resume.');sys.exit(130)
    except Stop as exc:
        print('\nSTOP: '+str(exc));sys.exit(2)
    except Exception as exc:
        # Never print raw API exception bodies: they may contain credentials.
        code=getattr(exc,'status_code',None)
        print(f'\nSTOP: {type(exc).__name__}; HTTP={code if isinstance(code,int) else "n/a"}.')
        print('Keep vector_comparison and share this terminal result. Do not delete state.json or rebuild the first store.')
        sys.exit(1)
