from pathlib import Path
import json,re,hashlib,unicodedata,csv,shutil,fitz
W=Path(__file__).parent
old=W/'DTI6302_MVP_v1/DTI6302_MVP_v1'; prior=W/'DTI6302_Consolidated_Cleaning_v1/results'; pdfs=W/'Yupu Zhao_Part1_Midterm/Yupu Zhao_Part1_Midterm/Final Evidence Collection'; out=W/'DTI6302_Final_v2_draft'
(out/'corpus').mkdir(parents=True,exist_ok=True); (out/'audit').mkdir(exist_ok=True); (out/'evaluation').mkdir(exist_ok=True)
load=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
write=lambda p,v:p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf8')
hashfile=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
oldman=load(old/'manifest.json'); docs=oldman['documents']; sources=load(old/'sources.json'); oldids={s['evidence_id'] for s in sources}; oldqs=load(old/'evaluation/questions.json'); qs={q['primary_evidence_id']:q for q in oldqs}
for d in docs:
 src=old/d['file']; assert hashfile(src)==d['sha256']; shutil.copy2(src,out/d['file'])
meta=load(W/'Evidence Metadata.json'); gold=load(W/'Final Clinician Ground Truth.json'); mr={r[0]:dict(zip(meta[0][:12],r[:12])) for r in meta[1:40]}; qr={r[3]:r for r in gold[1:40]}
priority={(r['evidence_id'],int(r['pdf_page'])):r['status'] for r in csv.DictReader((prior/'priority_review.csv').open(encoding='utf-8-sig'))}
endpages={'E001':15,'E002':11,'E004':18,'E005':9,'E007':48,'E010':12,'E012':6,'E013':7,'E014':12,'E017':14,'E018':9,'E019':18,'E020':14,'E021':13,'E022':11,'E023':16,'E024':11,'E026':12,'E027':9,'E028':12,'E029':8,'E030':14,'E031':21,'E032':7,'E033':19,'E035':8,'E037':24}
# Preserve known body end, cut administrative/reference material only after visible section header.
stop=re.compile(r'(?im)^#{1,6}\s*[*_ ]*(?:references(?: to studies included in this review)?|bibliography|acknowledg(?:e)?ments|author contributions|declaration of competing interest|conflict of interest(?: statement)?|supporting information|supplementary material|<u>AUTHOR AFFILIATIONS</u>|appendix A\. Supplementary data)\b[^\n]*')
mark=re.compile(r'\[Evidence ID: (E\d{3}) \| Source file: (E\d{3}\.pdf) \| PDF page: (\d+)\]')
table=re.compile(r'(?m)^\|[^\n]*(?:\n\|[^\n]*)*')
# Comparison normalization only, never used to change indexed source. Keep signs and digits in strict check.
def norm(t,strict=False):
 t=unicodedata.normalize('NFKC',t).casefold(); t=re.sub(r'</?(?:sup|sub|mark|br|u|b|i|em|strong)(?:\s+[^>]*)?\s*/?>','',t,flags=re.I); t=re.sub(r'[-\u00ad]\s*\n\s*(?=[a-z])','',t); t=t.replace('−','-').replace('–','-').replace('—','-'); return re.sub(r'[^a-z0-9%+\-<>=.]' if strict else r'[^a-z0-9]','',t)
def passages(r):
 return [(int(n),int(p),s.strip().strip('“”')) for n,p,s in re.findall(r'P(\d+) — PDF page (\d+)[^\n]*\n([\s\S]+?)(?=\n\s*P\d+ — PDF page|\Z)',r[6])]
def jointext(t):
 t=unicodedata.normalize('NFKC',t); t=re.sub(r'(?<=[a-z])[-\u00ad] *\n(?=[a-z])','',t); return re.sub(r'\s+',' ',t).strip()
def rawslice(t,start,end=None):
 a=t.index(start); b=t.index(end,a+len(start)) if end else len(t); return jointext(t[a:b])
# Recovered source passages from PDF extraction, not the question/answer workbook.
fixes={('E001',1):'abstract',('E017',1):'abstract',('E017',2):'population',('E019',1):'abstract',('E021',10):'source',('E022',1):'abstract',('E022',7):'source',('E029',1):'abstract'}
rows=[]; checks=[]; ops=[]
for e in sorted(mr):
 if e in oldids:continue
 r=mr[e]; q=qr[e]; p=pdfs/(e+'.pdf'); d=fitz.open(p); cand=prior/'review_candidates'/f'{e}.md'; text=cand.read_text(); mm=list(mark.finditer(text)); pages={int(m[3]):text[m.end():mm[i+1].start() if i+1<len(mm) else len(text)] for i,m in enumerate(mm)}; assert len(pages)==len(d)
 raw0=d[0].get_text(); doilist=re.findall(r'10\.\d{4,9}/[^\s<>]+',raw0); doi=r['DOI'] or (doilist[0].strip('.,;\x08)') if doilist else None); doi={'E001':'10.1016/j.ebiom.2025.106023','E028':'10.2196/51110','E022':'10.1111/pcn.13811'}.get(e,doi); url=r['Source URL'] or ('https://doi.org/'+doi if doi else None); assert url
 # The following scope notes come from supplied sources, not generated clinical recommendations.
 scope={'E001':'Includes MDD, TRD and bipolar depression; early-phase and short-term evidence; consult study population and limits.','E017':'Participants meeting clinical thresholds for depression; no age or comorbidity exclusion in visual abstract (PDF p2). Do not assume adult-only evidence.','E024':'Adults with insomnia; none of the trials recruited a clinically defined depression population (PDF p1 and p10).','E027':'Major depressive episodes, including bipolar depression; mixed populations and limited evidence.','E028':'Includes young people or adult participants (PDF p1); not restricted to adults with diagnosed MDD.'}.get(e,'Adult-depression collection scope; this is not a guarantee of an adult-only or diagnosed-MDD sample. Consult the original study eligibility, results, and limitations before applying the findings.')
 sources.append(dict(evidence_id=e,title=r['Title'],authors=r['Authors'],year=int(r['Year']),category=r['Category'],document_type=r['Document Type'],doi=doi,source_url=url,source_url_basis='Member 1 metadata or DOI printed in supplied PDF; not live-link checked',pdf_filename=p.name,pdf_sha256=hashfile(p),candidate_sha256=hashfile(cand),population_and_limits=scope,member1_original_metadata=r))
 ps=passages(q); gp={x[1] for x in ps}; output=[]; kept=[]
 for pg,body in pages.items():
  original=body; why=[]; raw=d[pg-1].get_text(); status=priority.get((e,pg)); excluded=None
  if pg>endpages[e] or (e=='E007' and pg<5): excluded='outside bounded main body / references / back matter'
  elif status and pg not in gp: excluded='unresolved prior extraction defect; consult original PDF'
  if excluded: rows.append([e,pg,'excluded',excluded]);continue
  if pg==endpages[e]:
   matches=list(stop.finditer(body));
   if matches: body=body[:matches[0].start()];why.append('cut back matter')
  # For E007, avoid tables/summary-of-findings graph-like pages; main results and discussion retained.
  if e=='E007' and 8<=pg<=22 and pg not in gp:
   rows.append([e,pg,'excluded','Cochrane summary-of-findings tables; consult original PDF']);continue
  if (e,pg)==('E005',9): body=rawslice(raw,raw.splitlines()[0],'CRediT authorship contribution statement');why.append('restore conclusion and limitations from original page before administrative section')
  if (e,pg)==('E021',10): body=rawslice(raw,'The funnel plot','FIGURE 6');why.append('restore prose in reading order from original PDF')
  if (e,pg)==('E026',1): body=rawslice(raw,'A B S T R A C T','* Corresponding authors.');why.append('restore source abstract previously misclassified as table')
  if (e,pg)==('E027',1): body=rawslice(raw,'s u m m a r y','© 2022 The Authors')+'\n\n'+rawslice(raw,'Introduction\n','Abbreviations:');why.append('restore source abstract previously misclassified as table')
  if (e,pg)==('E022',7): body=rawslice(raw,raw.splitlines()[0],'Study or Subgroup');why.append('restore prose before forest plot; no plot data indexed')
  if (e,pg)==('E001',1): body=rawslice(raw,'Summary\n','Funding The funder')+'\n\n'+rawslice(raw,'Introduction\n','*Corresponding author');why.append('visual check: recover summary/intro from original PDF')
  if (e,pg)==('E024',1): body=body.replace('�','−');why.append('six visually confirmed minus signs restored')
  if (e,pg)==('E024',10): body=body.replace('�','−');why.append('three visually confirmed minus signs restored')
  if (e,pg)==('E027',8): body=body.replace('- �','-');why.append('visually confirmed bullet glyphs; no numeric replacement')
  if (e,pg)==('E029',7): body=body.replace('�','−').replace('¼','=' );why.append('visual check: three minus signs and equals restored')
  if (e,pg)==('E029',1): body=rawslice(raw.replace('\x01','−'),'s u m m a r y','© 2021 The Authors')+'\n\n'+rawslice(raw,'Introduction\n','Abbreviations:');why.append('visual check: summary re-extracted, nine minus signs restored')
  if (e,pg)==('E017',1): body=rawslice(raw,'ABSTRACT\n','Introduction\n')+'\n\n'+rawslice(raw,'Introduction\n','WHAT IS ALREADY KNOWN ON THIS TOPIC');why.append('original PDF abstract restored in reading order')
  if (e,pg)==('E017',2):
   # visual abstract population field, checked against rendered page; use only the text field, not graph values.
   body=rawslice(raw,'suggest a combination','Visual abstract')+'\n\nVisual abstract — Population: '+rawslice(raw,'Participants with depression','Study design')+'\n\n[Omitted: visual abstract graph; consult original PDF.]'
   why.append('visual abstract population text restored from original figure')
  if (e,pg)==('E019',1):
   # PDF has normal abstract reading order; keep source abstract, remove boilerplate after it.
   a=re.search(r'(?im)^abstract\s*$',raw); b=re.search(r'(?im)^introduction\s*$',raw[a.end():]) if a else None
   if a and b: body=jointext(raw[a.start():a.end()+b.start()])+'\n\n'+rawslice(raw,'Introduction\n','Exercise for patients with major');why.append('original abstract and introduction recovered; avoid duplicate or interleaved columns')
  if (e,pg)==('E022',1): body=rawslice(raw,'Combination therapy with antidepressants and sleep medi-','Keywords:')+'\n\n'+rawslice(raw,'Major depressive disorder (MDD) is a mental disorder','1 Department of');why.append('original PDF abstract and introduction restored')
  # A candidate's unverified tables and prior held blocks never reintroduced.
  body,n=table.subn('[Omitted: unverified table; see original PDF page.]',body)
  if n:why.append(f'{n} table block(s) excluded')
  body,n=re.subn(r'<!--.*?-->','[Omitted: previously quarantined extraction block; see original PDF.]',body,flags=re.S)
  if n:why.append(f'{n} prior held block(s) excluded')
  body=re.sub(r'(?im)^.*(?:Downloaded from .*?Wiley|Downloaded from jamanetwork|Downloaded from https://onlinelibrary\.wiley).*$', '',body)
  body=re.sub(r'(?m)^\s*(?:<mark>\d+</mark>|\d{1,3})\s*$','',body)
  # no uncontrolled replacement of symbols: quarantine any remaining defective paragraph.
  paragraphs=re.split(r'\n\s*\n',body); bad=[x for x in paragraphs if '\ufffd' in x or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]',x)]
  if bad: body='\n\n'.join('[Omitted: unresolved extraction characters; see original PDF.]' if x in bad else x for x in paragraphs);why.append(f'{len(bad)} unresolved paragraphs excluded')
  body=body.strip();
  if not body or len(norm(body))<20: rows.append([e,pg,'excluded','empty after cleanup']);continue
  output.append(f'[Evidence ID: {e} | Source file: {e}.pdf | PDF page: {pg}]\n\n{body}');kept.append(pg);rows.append([e,pg,'retained_candidate','; '.join(why) or 'inherited candidate; not visual full-page review'])
  if why:ops.append(dict(evidence_id=e,pdf_page=pg,operations=why,before_sha256=hashlib.sha256(original.encode()).hexdigest(),after_sha256=hashlib.sha256(body.encode()).hexdigest()))
  for n,g,s in ps:
   if g!=pg:continue
   checks.append([e,q[0],n,pg,norm(s) in norm(body),norm(s,True) in norm(body,True),norm(s) in norm(raw),''])
 header=f"# {e}: {r['Title']}\n\nEvidence ID: {e}\nTitle: {r['Title']}\nAuthors: {r['Authors']}\nPublication year: {r['Year']}\nSource URL: {url}\nOriginal PDF: {e}.pdf\nCorpus version: DTI6302-Final-v2 draft\nPopulation and interpretation limits: {scope}\nCoverage: bounded text edition; tables, unverified figures, held material and bibliography excluded. Consult original PDF for omitted information.\n\n"
 fp=out/'corpus'/f'{e}.txt';fp.write_text(header+'\n\n'.join(output)+'\n');docs.append(dict(evidence_id=e,file=f'corpus/{e}.txt',sha256=hashfile(fp),bytes=fp.stat().st_size,source_pdf_sha256=hashfile(p),source_pages=len(d),included_pages=kept,excluded_pages=sorted(set(pages)-set(kept))))
 qs[e]=dict(question_id=q[0],query=q[2],primary_evidence_id=e,additional_evidence_ids=[],supporting_passage=q[6],gold_pdf_pages=q[7],expected_answer=q[8],verification_status=q[9])
for name,head,data in [('page_audit.csv',['evidence_id','pdf_page','status','reason'],rows),('passage_checks.csv',['evidence_id','question_id','passage','pdf_page','normalized_text_match','strict_numeric_punctuation_match','raw_pdf_normalized_match','notes'],checks)]:
 with (out/'audit'/name).open('w',encoding='utf-8-sig',newline='') as f:w=csv.writer(f);w.writerow(head);w.writerows(data)
write(out/'audit/operations.json',ops);write(out/'manifest.json',dict(corpus_version='DTI6302-Final-v2-draft',status='OFFLINE DRAFT; QA PENDING; DO NOT INDEX',documents=sorted(docs,key=lambda x:x['evidence_id']),source_count=39,research_papers=37,guidelines=2,source_pages=sum(x['source_pages'] for x in docs)));write(out/'sources.json',sorted(sources,key=lambda x:x['evidence_id']));write(out/'evaluation/questions.json',[qs[e] for e in sorted(qs)]);shutil.copy2(W/'Member3_Handoff/file_id_map.json',out/'old_file_id_map.json')
print('documents',len(docs),'questions',len(qs),'pages',len(rows),'retained',sum(x[2]=='retained_candidate' for x in rows),'gold matches',sum(x[4] for x in checks),len(checks),'strict',sum(x[5] for x in checks));print('unmatched:');print(*[x for x in checks if not x[4]],sep='\n');print('strict unmatched:');print(*[x for x in checks if x[4] and not x[5]],sep='\n')
