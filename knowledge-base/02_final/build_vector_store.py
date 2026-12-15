#!/usr/bin/env python3
"""DTI6302 Member2 Final v2: reuse 12 uploaded files, upload 27 new texts, build a separate 800/160 store and run 6 smoke queries.
Run inside the DTI6302_Final_v2 package. No key is written or printed.
API schemas checked against official OpenAI documentation on 2026-11-28. Adapted from the previously executed MVP builder.
No real API test was possible in the authoring environment.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import uuid
import zipfile

EXPECTED = {f'E{i:03d}' for i in range(1,40)}
OLD_EXPECTED = {'E003','E006','E008','E009','E011','E015','E016','E025','E034','E036','E038','E039'}
OLD_STORE = 'vs_6ae3722c32bc819193abca0fc6fa1a9b'
CHUNK = {'type':'static','static':{'max_chunk_size_tokens':800,'chunk_overlap_tokens':160}}
SMOKE_IDS = ['Q01','Q06','Q24','Q29','Q38','Q39']

class Stop(Exception):
    pass

def now():
    return datetime.now(timezone.utc).isoformat()

def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def write_json(path, value):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temp, path)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

@contextmanager
def lock_run(path):
    # OS lock releases even when the process crashes; the file itself is retained.
    handle = path.open('a+b')
    try:
        handle.seek(0, 2)
        if handle.tell() == 0:
            handle.write(b'0'); handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Stop('Another copy is running. Use only one terminal for this script.')
        yield
    finally:
        handle.close()

def validate(root):
    manifest = read_json(root/'manifest.json')
    docs = manifest['documents']
    if len(docs) != 39 or {d['evidence_id'] for d in docs} != EXPECTED:
        raise Stop('Expected exactly E001–E039. No uploads performed.')
    for d in docs:
        path = root/d['file']
        if path.resolve() != (root/'corpus'/f"{d['evidence_id']}.txt").resolve():
            raise Stop('Unexpected corpus path. No uploads performed.')
        if digest(path) != d['sha256']:
            raise Stop(f"Checksum mismatch: {d['evidence_id']}. Restore the verified corpus first.")
    sources = {s['evidence_id']:s for s in read_json(root/'sources.json')}
    questions = {q['question_id']:q for q in read_json(root/'evaluation/questions.json')}
    if set(sources) != EXPECTED or set(questions) != {f'Q{i:02d}' for i in range(1,40)} or any(q['primary_evidence_id'] != f'E{int(qid[1:]):03d}' for qid,q in questions.items()):
        raise Stop('Source catalog or smoke questions are incomplete.')
    oldmap = read_json(root/'old_file_id_map.json')
    if len(oldmap)!=12 or {r['evidence_id'] for r in oldmap} != OLD_EXPECTED or len({r['file_id'] for r in oldmap}) != 12:
        raise Stop('Historical file mapping is incomplete or duplicated.')
    by_id={d['evidence_id']:d for d in docs}
    if any(r['sha256'] != by_id[r['evidence_id']]['sha256'] for r in oldmap):
        raise Stop('Historical file checksums differ from v1. No uploads performed.')
    if {p.name for p in (root/'corpus').iterdir() if p.is_file()} != {f'{e}.txt' for e in EXPECTED}:
        raise Stop('Unexpected corpus file set.')
    return manifest, sources, questions

class Builder:
    def __init__(self, root, client, manifest, sources, questions):
        self.root, self.client = root, client
        self.manifest, self.sources, self.questions = manifest, sources, questions
        self.out = root/'vector_store_final_800'
        self.out.mkdir(exist_ok=True)
        self.statefile = self.out/'state.json'
        identity = {name:digest(root/name) for name in
                    ['manifest.json','sources.json','evaluation/questions.json','old_file_id_map.json']}
        if self.statefile.exists():
            self.state = read_json(self.statefile)
            if self.state['input_hashes'] != identity or self.state['chunking_strategy'] != CHUNK:
                raise Stop('Inputs/settings changed since this run. Keep state.json; ask for review.')
        else:
            self.state = {'schema_version':1,'run_id':uuid.uuid4().hex,
                          'created_at':now(),'input_hashes':identity,
                          'corpus_version':manifest['corpus_version'],
                          'chunking_strategy':CHUNK,'files':{},'vector_store_id':None,
                          'pending':None,'status':'PREPARED'}
            self.save()

    def save(self):
        self.state['updated_at'] = now()
        write_json(self.statefile, self.state)

    def mutate(self, pending, call):
        self.state['pending'] = pending
        self.save()
        try:
            result = call()
        except Exception as exc:
            # Definitive rejections can be retried after the cause is fixed.
            # Network/timeouts/server failures remain pending for reconciliation.
            if getattr(exc, 'status_code', None) in (400,401,403,404,413,422,429):
                self.state['pending'] = None
                self.save()
            raise
        return result

    def recover(self):
        p = self.state.get('pending')
        if not p:
            return
        print('Recovering the previous interrupted API operation...', flush=True)
        if p['kind'] == 'upload':
            matches = [f for f in self.client.files.list(purpose='assistants',limit=100)
                       if f.filename == p['filename'] and f.bytes == p['bytes']]
            if len(matches) == 1:
                self.state['files'][p['evidence_id']] = {'file_id':matches[0].id,
                    'remote_filename':p['filename'],'sha256':p['sha256']}
            else:
                raise Stop('Interrupted upload cannot be reconciled uniquely. Keep state.json and send the terminal result; do not delete state or upload again.')
        else:
            matches = [v for v in self.client.vector_stores.list(limit=100)
                       if (v.metadata or {}).get('run_id') == self.state['run_id']]
            if len(matches) != 1:
                raise Stop('Interrupted store creation cannot be reconciled uniquely. Keep state.json and ask for review; no duplicate store was created.')
            self.state['vector_store_id'] = matches[0].id
        self.state['pending'] = None
        self.save()

    def verify_and_reuse_old(self):
        # Strictly read-only: the existing main store remains intact.
        historical = read_json(self.root/'old_file_id_map.json')
        expected = {r['file_id'] for r in historical}
        v = self.client.vector_stores.retrieve(vector_store_id=OLD_STORE)
        files = list(self.client.vector_stores.files.list(vector_store_id=OLD_STORE,limit=100))
        if v.status != 'completed' or len(files)!=12 or {f.id for f in files}!=expected or any(f.status!='completed' for f in files):
            raise Stop('Original store differs from the verified historical mapping; no new uploads started.')
        if self.state.get('vector_store_id') == OLD_STORE:
            raise Stop('State unexpectedly points to the old store; refusing to continue.')
        by_id={d['evidence_id']:d for d in self.manifest['documents']}
        for r in historical:
            e=r['evidence_id']
            remote=self.client.files.retrieve(r['file_id'])
            if remote.filename != r['remote_filename'] or remote.bytes != by_id[e]['bytes']:
                raise Stop(f'Historical remote file metadata differs for {e}; no new upload started.')
            if e in self.state['files'] and self.state['files'][e]['file_id']!=r['file_id']:
                raise Stop(f'Saved mapping differs for {e}. Keep state and ask for review.')
        for r in historical:
            e=r['evidence_id']
            self.state['files'][e]={k:r[k] for k in ('file_id','remote_filename','sha256')}
            self.state['files'][e]['origin']='reused_midterm_v1'
        self.save()
        print('Original main store: 12/12 matches; reusing the uploaded files.',flush=True)

    def upload_and_create(self):
        self.verify_and_reuse_old()
        self.recover()
        for index, d in enumerate(self.manifest['documents'], 1):
            eid = d['evidence_id']
            if eid in self.state['files']:
                print(f'  [{index}/39] {eid}: reusing saved file ID', flush=True)
                continue
            name = f"{eid}__{self.state['run_id']}.txt"
            path = self.root/d['file']
            p = {'kind':'upload','evidence_id':eid,'filename':name,
                 'bytes':path.stat().st_size,'sha256':d['sha256']}
            print(f'  [{index}/39] Uploading {eid}...', flush=True)
            with path.open('rb') as handle:
                f = self.mutate(p, lambda: self.client.files.create(
                    file=(name,handle,'text/plain'),purpose='assistants'))
            self.state['files'][eid] = {'file_id':f.id,'remote_filename':name,'sha256':d['sha256']}
            self.state['pending'] = None
            self.save()
        if not self.state['vector_store_id']:
            print('Creating vector store: 800 tokens / 160 overlap...', flush=True)
            v = self.mutate({'kind':'create_store'}, lambda: self.client.vector_stores.create(
                name='DTI6302 Adult Depression Final v2 - 800-160',
                file_ids=[f['file_id'] for f in self.state['files'].values()],
                chunking_strategy=CHUNK,
                metadata={'run_id':self.state['run_id'],'corpus_version':self.state['corpus_version']}))
            self.state['vector_store_id'] = v.id
            self.state['pending'] = None
            self.save()
        if self.state['vector_store_id'] == OLD_STORE or self.state['vector_store_id'] == 'vs_6ae37a17a7488191a87ed9c9ed1c1f78':
            raise Stop('Unexpected original vector store ID. Refusing to continue.')
        print('Vector store ID: '+self.state['vector_store_id'], flush=True)

    def wait_for_index(self, seconds=1200):
        vsid = self.state['vector_store_id']
        deadline = time.monotonic() + seconds
        expected = {f['file_id'] for f in self.state['files'].values()}
        while True:
            v = self.client.vector_stores.retrieve(vector_store_id=vsid)
            files = list(self.client.vector_stores.files.list(vector_store_id=vsid,limit=100))
            details = [f.model_dump(mode='json') for f in files]
            write_json(self.out/'index_status.json', {'checked_at':now(),
                       'vector_store':v.model_dump(mode='json'),'files':details})
            completed = sum(f.status == 'completed' for f in files)
            print(f'  Indexing: {completed}/39 completed; store={v.status}', flush=True)
            if v.status == 'expired' or any(f.status in ('failed','cancelled') for f in files):
                raise Stop('Indexing failed/cancelled/expired. See index_status.json; no success reported.')
            actual = {f.id for f in files}
            if actual - expected:
                raise Stop('Unexpected files in this store. Stop and review index_status.json.')
            if v.status == 'completed' and actual == expected and completed == 39:
                if any(f.model_dump(mode='json').get('chunking_strategy') != CHUNK for f in files):
                    raise Stop('Server chunk settings differ or cannot be verified. See index_status.json.')
                self.state['status'] = 'INDEXED_39_OF_39'
                self.save()
                return
            if time.monotonic() >= deadline:
                raise Stop('Indexing is still pending after 20 minutes. Rerun the same command to resume.')
            time.sleep(5)

    def smoke(self):
        mapping = {f['file_id']:eid for eid,f in self.state['files'].items()}
        records = []
        for qid in SMOKE_IDS:
            q = self.questions[qid]
            result = self.client.vector_stores.search(
                vector_store_id=self.state['vector_store_id'],query=q['query'],
                max_num_results=50,rewrite_query=False,
                ranking_options={'ranker':'auto','score_threshold':0.0})
            hits = [h.model_dump(mode='json') for h in result.data]
            ordered = []
            for hit in hits:
                eid = mapping.get(hit['file_id'])
                if eid is None:
                    raise Stop('Search returned an unrecognized file ID.')
                hit['evidence_id'] = eid
                if eid not in ordered:
                    ordered.append(eid)
            expected = q['primary_evidence_id']
            ok = expected in ordered[:5] and any(
                h['evidence_id'] == expected and any(c.get('text','').strip() for c in h['content'])
                for h in hits)
            records.append({'question_id':qid,'query':q['query'],'expected_source':expected,
                            'top5_distinct_sources_from_50_chunks':ordered[:5],
                            'passed':ok,'hits':hits})
            print(f"  {qid}: {'PASS' if ok else 'REVIEW'}; expected={expected}; sources={','.join(ordered[:5])}", flush=True)
            write_json(self.out/'smoke_results.json',{'checked_at':now(),'records':records,
                'smoke_question_ids':SMOKE_IDS,
                'method':'First five distinct sources in up to 50 ranked chunks; expected source and nonempty text required. Development smoke test, not clinical validation.',
                'search':{'max_num_results':50,'rewrite_query':False,'ranker':'auto','score_threshold':0.0}})
        return all(r['passed'] for r in records)

    def handoff(self):
        folder = self.out/'Member3_Handoff_Final'
        folder.mkdir(exist_ok=True)
        vsid = self.state['vector_store_id']
        config = f'OPENAI_VECTOR_STORE_ID={vsid}\nENABLE_VECTOR_STORE_SYNC=false\n'
        (folder/'backend_config.txt').write_text(config,encoding='utf-8')
        mapping = [{'evidence_id':eid,**f,'title':self.sources[eid]['title'],
                    'year':self.sources[eid]['year'],'source_url':self.sources[eid]['source_url']}
                   for eid,f in sorted(self.state['files'].items())]
        write_json(folder/'file_id_map.json', mapping)
        write_json(folder/'store_info.json', {'vector_store_id':vsid,
            'corpus_version':self.state['corpus_version'],'chunking_strategy':CHUNK,
            'created_at':self.state['created_at'],'checked_at':now(),
            'status':'39_INDEXED_AND_6_SMOKE_QUERIES_PASSED','old_store_unchanged':OLD_STORE,
            'reused_files':12,'new_files':27,
            'member3_access':'NOT_YET_VERIFIED','chatbot_end_to_end':'NOT_YET_VERIFIED'})
        for name in ['sources.json','SOURCE_LIST.md','QUALITY_REPORT.txt','manifest.json']:
            shutil.copyfile(self.root/name,folder/name)
        for name in ['index_status.json','smoke_results.json']:
            shutil.copyfile(self.out/name,folder/name)
        (folder/'README_HANDOFF.txt').write_text(f'''Member 2 -> Member 3: Final v2 vector store handoff
Generated: {now()}
Scope: adult depression; clinician users; 37 research papers and 2 guidelines; voice is outside this handoff.
Vector store ID: {vsid}
Chunking: 800 tokens; 160-token overlap; see file_id_map.json for sources and file IDs.
Verified: all 39 files indexed; the expected sources for six development questions appeared among the first five distinct retrieved sources.
Retrieval: deduplicate up to 50 chunks in returned order and take the first five sources; query rewrite disabled, ranker=auto.
This is an integration-readiness check, not a full retrieval evaluation or clinical accuracy validation.

Integration steps (based on the instructor-provided backend/server.js)
1. Use credentials authorized for the OpenAI project containing this store; a store ID alone does not grant access. Keep the existing midterm store configuration for rollback.
2. Add or update the two lines from backend_config.txt in the existing backend .env, retaining your own key and PORT.
3. Restart the backend, test via POST /chatbot, and verify that the returned vector_store_id matches the ID above.
4. Verify that answers use file_search, that cited sources correspond to file_id_map.json, and that citations display correctly in the frontend.
5. Record Member 3 access, retrieval and interface test results. These have not yet been verified on Member 3's computer.
Do not put keys in handoff archives, screenshots, the frontend or repositories. This package contains no keys.

Scope and next steps
Only cleaned body text is indexed; questions and reference answers were not uploaded to the vector store.
Unverified tables/figures and quarantined pages are outside the current evidence coverage; see QUALITY_REPORT.txt.
Member 2 will next run the formal 39-question retrieval evaluation, summarize the original 12 and additional 27 questions separately, and prepare PPT materials. Midterm stores remain unchanged; the new store reuses 12 midterm cloud files and adds 27.
Integration can begin now without waiting for Member 2 to complete the remaining evaluation.
''',encoding='utf-8-sig')
        archive = self.out/'Member3_Handoff_Final.zip'
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for path in sorted(folder.iterdir()):
                if path.is_file():
                    z.write(path,path.name)
        self.state['status'] = 'READY_FOR_MEMBER3_ACCESS_TEST'
        self.save()
        (self.out/'CURRENT_STATUS.txt').write_text(
            f'Updated: {now()}\n39 documents indexed; 6 smoke checks passed.\n'
            'Next: send Member3_Handoff_Final.zip to Member3, verify their access/integration.\n'
            'Then evaluate the 39 original ground-truth questions on the final store.\n'
            'Chatbot integration, citations and clinical correctness are NOT yet verified.\n',encoding='utf-8')
        print('\nSUCCESS: 39/39 indexed; 6/6 smoke checks passed.',flush=True)
        print('HANDOFF READY: '+str(archive.resolve()),flush=True)

def safe_error(exc):
    # Do not print the exception body: authentication errors may echo credentials.
    status = getattr(exc,'status_code',None)
    name = type(exc).__name__
    message = f'API/runtime error: {name}; HTTP={status if isinstance(status,int) else "n/a"}.'
    hint = {401:'Check the locally saved API key.',403:'Ask the project owner to check permissions.',
            404:'Check that the same OpenAI project still contains the saved resources.',
            429:'Check quota/billing or retry later if rate-limited.'}.get(status,
            'Keep vector_store_final_800/state.json and share this terminal result for review.')
    return message+' '+hint

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file',default=None,help='Optional local .env; otherwise read API key without echo.')
    parser.add_argument('--check-only',action='store_true',help='Validate local inputs; no API calls or key needed.')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    print('[1/5] Checking the 39 corpus files...',flush=True)
    manifest,sources,questions = validate(root)
    if args.check_only:
        print('LOCAL CHECK PASS: 39 checksums; 39 source IDs; 39 questions; 12 old file mappings. No API calls.')
        return 0
    from dotenv import dotenv_values
    from openai import OpenAI
    from getpass import getpass
    env = {}
    if args.env_file:
        envpath = Path(args.env_file)
        if not envpath.is_absolute():
            envpath = root/envpath
        if not envpath.is_file():
            raise Stop('Specified local .env not found.')
        env = dotenv_values(envpath,interpolate=False)
    key = (env.get('OPENAI_API_KEY') or '').strip() or getpass('Enter API Key (hidden): ').strip()
    if not key or key.startswith('<'):
        raise Stop('API key missing. Do not share the key.')
    out = root/'vector_store_final_800'
    out.mkdir(exist_ok=True)
    with lock_run(out/'run.lock'):
        # Explicit endpoint: do not silently inherit a different OPENAI_BASE_URL.
        with OpenAI(api_key=key,base_url='https://api.openai.com/v1',
                    organization=env.get('OPENAI_ORG_ID') or None,
                    project=env.get('OPENAI_PROJECT_ID') or None,
                    timeout=60.0,max_retries=0) as client:
            b = Builder(root,client,manifest,sources,questions)
            print('[2/5] Reusing 12 historical files; uploading/resuming 27 new texts; creating one separate store...',flush=True)
            b.upload_and_create()
            print('[3/5] Waiting for all 39 files to finish indexing...',flush=True)
            b.wait_for_index()
            print('[4/5] Running six retrieval smoke checks...',flush=True)
            if not b.smoke():
                b.state['status'] = 'INDEXED_BUT_SMOKE_NEEDS_REVIEW'
                b.save()
                raise Stop('Indexing completed, but one or more retrieval checks need review. Send the terminal result and smoke_results.json. Do not rebuild the store.')
            print('[5/5] Preparing the Member3 handoff...',flush=True)
            b.handoff()
    return 0

if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print('\nStopped. Keep vector_store_final_800; rerun the same command to resume.',flush=True)
        sys.exit(130)
    except Stop as exc:
        print('\nSTOP: '+str(exc),flush=True)
        sys.exit(2)
    except Exception as exc:
        print('\nSTOP: '+safe_error(exc),flush=True)
        sys.exit(1)
