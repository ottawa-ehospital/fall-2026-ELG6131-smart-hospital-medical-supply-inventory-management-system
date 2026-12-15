"""Rebuild the bounded MVP text corpus from bundled, hash-checked candidates.
Standard library only. No API calls. Never modifies PDFs or source candidates.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
MARKER = re.compile(r'\[Evidence ID: (E\d{3}) \| Source file: (E\d{3}\.pdf) \| PDF page: (\d+)\]')
END = {
    'E003': (13, '# **Role of funding**'),
    'E006': (8, '## ARTICLE INFORMATION'),
    'E008': (10, '# **Contributors**'),
    'E009': (8, '# **Contributors**'),
    'E011': (8, '**Supplementary material.**'),
    'E015': (9, '# authoRs'),
    'E016': (6, '**Contributors**'),
    'E025': (6, '# **Patient and public involvement**'),
    'E034': (9, 'Supplementary material.'),
    'E036': (12, '# Additional file'),
    'E038': (41, '## Acknowledgements'),
}
FIRST = {'E003':'#### A B S T R A C T','E006':'**IMPORTANCE**','E008':'## **Summary**',
         'E009':'## **Summary**','E011':'## **Abstract**','E015':'Context:',
         'E025':'#### A B S T R A C T','E034':'## Abstract','E036':'## Abstract'}
HEADERS = re.compile(r'(?im)^(?:_N\.A\. Nunez et al\._ ˜|Research Original Investigation|'
    r'Original Investigation Research|Internet-Based Cognitive Behavioral Therapy for Depression|jamapsychiatry\.com|'
    r'\*\*\d+ JAMA Psychiatry\*\* April 2021 Volume 78, Number 4|'
    r'\*\*\(Reprinted\) JAMA Psychiatry\*\* April 2021 Volume 78, Number 4.*|'
    r'\*\*JAMA Psychiatry\*\* April 2021 Volume 78, Number 4.*|'
    r'\*\*\d+\*\*\s+\*\*JAMA Psychiatry\*\*.*|'
    r'Kamp _et al\._|Epidemiology and Psychiatric Sciences|'
    r'SPORTS HEALTH|vol\. 16 • no\. 2|Correia et al\.|Mar • Apr 2024|'
    r'Recchia F, et al\. Br J Sports Med.*|\d+ of 7|'
    r'_?Y\. Furukawa et al\._?|_?Journal of Affective Disorders 367 \(2024\) 359–366_?|'
    r'Psychological Medicine|Joost Gülpen _et al\._|Joost Gülpen et al\.|'
    r'La Revue Canadienne de Psychiatrie|The Canadian Journal of Psychiatry 69\(9\)|'
    r'February 2022|<mark>\d+</mark>|\*\*\d+\*\*|\d{1,3})\s*$')
TABLE = re.compile(r'^\|[^\n]*(?:\n\|[^\n]*)*',re.M)

def digest(t): return hashlib.sha256(t.encode('utf-8')).hexdigest()
def write_json(p,obj): p.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')

def build(output):
    if output.exists(): raise ValueError('Output exists. Use a new empty output path.')
    sources=json.loads((BASE/'sources.json').read_text(encoding='utf-8'))
    loaded={}
    for s in sources:
        p=BASE/'audit/input_candidates'/f"{s['evidence_id']}.md"
        raw=p.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=s['candidate_sha256']:
            raise ValueError('Input checksum mismatch: '+p.name)
        loaded[s['evidence_id']]=raw.decode('utf-8')
    (output/'corpus').mkdir(parents=True)
    (output/'audit').mkdir()
    operations=[]; page_audit=[]; inventory=[]
    for index,s in enumerate(sources,1):
        eid=s['evidence_id']; text=loaded[eid]; matches=list(MARKER.finditer(text)); parts=[]; kept_pages=[]
        print(f'[{index}/12] Cleaning {eid}',flush=True)
        for i,m in enumerate(matches):
            pg=int(m[3]); original=text[m.end():matches[i+1].start() if i+1<len(matches) else len(text)]
            body=original
            def changed(new,reason):
                nonlocal body
                if body!=new:
                    operations.append(dict(evidence_id=eid,pdf_page=pg,reason=reason,before_sha256=digest(body),after_sha256=digest(new),before=body,after=new))
                    body=new
            def position(token):
                if body.count(token)!=1: raise ValueError(f'Boundary not unique: {eid} p{pg} {token!r}')
                return body.index(token)
            def before(token,reason): changed(body[:position(token)],reason)
            def after(token,reason): changed(body[position(token):],reason)
            def remove_between(start,end,reason):
                a=position(start); b=position(end)
                if b<=a:raise ValueError('Reversed boundary')
                changed(body[:a]+body[b:],reason)
            def exact(old,new,reason):
                if body.count(old)!=1:raise ValueError(f'Repair not unique: {eid} p{pg} {old!r}')
                changed(body.replace(old,new),reason)

            excluded=None
            if eid in END and pg>END[eid][0]: excluded='BIBLIOGRAPHY_OR_BACK_MATTER_AFTER_BODY'
            if eid=='E038' and pg==1: excluded='TITLE_AND_AUTHOR_PAGE_METADATA_IN_SOURCE_HEADER'
            if eid=='E038' and pg in [4,7]: excluded='PREVIOUSLY_REVIEWED_PAGE_DEFECT'
            if eid=='E039':
                if pg in [18,24]: excluded='PREVIOUSLY_REVIEWED_PAGE_DEFECT'
                elif pg==21: excluded='FLOWCHART_REPLACED_BY_AUTHOR_TEXT_ON_P122_124'
                elif pg not in ({1}|set(range(6,11))|set(range(16,21))|set(range(22,72))|{122,123,124}):
                    excluded='OUTSIDE_MVP_MAIN_BODY_AND_ALGORITHM_TEXT_COVERAGE'
            if excluded:
                changed('',excluded)
            else:
                if eid in END and pg==END[eid][0]:before(END[eid][1],'END_OF_BODY_KEEP_CONCLUSIONS_REMOVE_BACK_MATTER')
                if pg==1 and eid in FIRST:after(FIRST[eid],'REMOVE_TITLE_AUTHORS_AFFILIATIONS_KEEP_ABSTRACT')
                if eid=='E003' and pg==1:before('- ☆ Dr Mehak Pahwa','REMOVE_PUBLICATION_FOOTNOTES')
                if eid=='E006' and pg==1:before('_JAMA Psychiatry_ .','REMOVE_PUBLICATION_SIDEBAR')
                if eid=='E008' and pg==1:before('**Funding National Institute','REMOVE_PUBLICATION_SIDEBAR')
                if eid=='E008' and pg==2:after('#### **Research in context**','REMOVE_CONTINUED_AFFILIATIONS')
                if eid=='E009' and pg==1:remove_between('**_Lancet Psychiatry_ 2019;','## **Introduction**','REMOVE_SIDEBAR_KEEP_INTRODUCTION')
                if eid=='E011' and pg==1:remove_between('© The Author(s), 2024.','## **Introduction**','REMOVE_COPYRIGHT_SIDEBAR')
                if eid=='E034' and pg==1:
                    changed(re.sub(r'(?m)^© The Author\(s\), 2025\..*\n?', '',body),'REMOVE_COPYRIGHT_SIDEBAR')
                if eid=='E015' and pg==1:before('*Address correspondence','REMOVE_PUBLICATION_FOOTNOTES')
                if eid=='E025' and pg==1:before('* Corresponding author at:','REMOVE_PUBLICATION_FOOTNOTES')
                if eid=='E036' and pg==1:
                    remove_between('> * Correspondence:','disease burden [5, 6].','REMOVE_INTRUDING_AFFILIATION_KEEP_SENTENCE_CONTINUATION')
                    before('> © The Author(s).','REMOVE_COPYRIGHT_FOOTER')
                if eid=='E016' and pg==1:
                    a=position('# **ABSTRACT**'); b=position('# **INTRODUCTION**')
                    c=position('alone.<sup>3</sup>'); d=position('\n\nFrancesco Recchia,')
                    intro=body[b:body.index('\n\n1 of 7',b)].rstrip()
                    changed(body[a:b].rstrip()+'\n\n'+intro+' '+body[c:d].removeprefix('> ').strip()+'\n','VISUALLY_VERIFIED_COLUMN_ORDER_ABSTRACT_THEN_INTRODUCTION_CONTINUATION; OMIT_DUPLICATE_SIDEBAR')
                if eid=='E006' and pg==2:
                    a=position('epressionisamajorpublichealthissue'); b=position('Over the past 20 years')
                    corrected='Depression is a major public health issue, taking an enormous toll on individuals, public health care systems, and society as a whole.<sup>1-3</sup> Broadly accessible treatment is required to reduce this burden.<sup>4</sup> Both psychotherapy and pharmacotherapy can treat depression effectively.<sup>5</sup> Nevertheless, psychotherapy is unavailable to most of the world’s population owing to costs, availability of trained clinicians, and stigma.<sup>6</sup> Further, the current coronavirus disease 2019 (COVID-19) pandemic has displaced and dislocated mental health services, while social and community containment measures, associated distress, loss, and potential financial difficulties are likely to be long lasting and impactful.<sup>7,8</sup>\n\n'
                    changed(body[:a]+corrected+body[b:],'VISUALLY_VERIFIED_DROP_CAP_SPACING_AND_DUPLICATE_LINE_REPAIR')
                if eid=='E015' and pg==2:
                    exact('orldwide, about 1 in 6 people suffers from some type of mental disorder during their lifetime.<sup>24</sup> W According to the World Health Organization,<sup>51</sup>', 'Worldwide, about 1 in 6 people suffers from some type of mental disorder during their lifetime.<sup>24</sup> According to the World Health Organization,<sup>51</sup>', 'VISUALLY_VERIFIED_DROP_CAP_ORDER_REPAIR')
                if eid=='E038' and pg==2:
                    after('## Abstract','REMOVE_RUNNING_HEADER')
                    remove_between('## Résumé','# Introduction','REMOVE_DUPLICATE_FRENCH_ABSTRACT_AND_KEYWORDS')
                if eid=='E039' and pg==10:before('# **V.  Guideline Development Team**','REMOVE_ADMINISTRATIVE_DEVELOPMENT_TEAM')
                # Conservative scope: tabular cell alignment/evidence icons have not been verified.
                changed(TABLE.sub('[MVP omission: table content is excluded; consult this PDF page for the original table.]',body),'HOLD_UNVERIFIED_TABLES_WITH_EXPLICIT_NOTICE')
                changed(re.sub(r'<!--.*?-->','[MVP omission: previously quarantined figure/text block; consult the source PDF.]',body,flags=re.S),'RETAIN_NOTICE_FOR_PRIOR_QUARANTINED_BLOCK')
                changed(HEADERS.sub('',body),'REMOVE_RECOGNIZED_RUNNING_HEADERS_FOOTERS_AND_PAGE_NUMBERS')
                if eid=='E025':
                    changed(re.sub(r'(?m)^_Y\. Furukawa et al\..*Journal of Affective Disorders(?: 367 \(2024\) 359–366)?_\s*$', '',body),'REMOVE_COMBINED_RUNNING_AUTHOR_AND_JOURNAL_HEADER')
                changed(re.sub(r'(?m)^© 2021 American Medical Association\..*$', '',body),'REMOVE_REPEATED_DOWNLOAD_FOOTER')
                changed(re.sub(r'(?m)^Downloaded from jamanetwork\..*$', '',body),'REMOVE_REPEATED_DOWNLOAD_FOOTER')
                changed(body.replace('\u00ad','').replace('\u200b',''),'REMOVE_SOFT_HYPHEN_ZERO_WIDTH_SPACE')
                changed(re.sub(r'\n{3,}','\n\n',body).strip(),'NORMALIZE_BLANK_LINES')
                if '\ufffd' in body:raise ValueError(f'Unresolved replacement character: {eid} p{pg}')
            page_audit.append(dict(evidence_id=eid,pdf_page=pg,status='INCLUDED_WITH_RECORDED_EXCLUSIONS' if body else 'EXCLUDED',reason=excluded,source_pdf_sha256=s['pdf_sha256'],input_body_sha256=digest(original),output_body_sha256=digest(body),characters=len(body),headings=re.findall(r'(?m)^#+ .+$',body)))
            if body:
                kept_pages.append(pg)
                note='\n[Transcription note: graphic evidence-level symbols are not represented; do not infer evidence grades from this text.]' if eid=='E038' else ''
                parts.append(m[0]+note+'\n\n'+body)
        header=(f"# {eid}: {s['title']}\n\nEvidence ID: {eid}\nTitle: {s['title']}\nAuthors: {s['authors']}\nPublication year: {s['year']}\nSource URL: {s['source_url']}\nOriginal PDF: {s['pdf_filename']}\nCorpus version: DTI6302-MVP-v1\nPopulation and interpretation limits: {s['population_and_limits']}\nCoverage: bounded text edition; references, publication administration, unverified tables/figures and recorded held pages are excluded. Original page numbers are preserved. This is not a complete transcription.\n\n")
        final=header+'\n\n'.join(parts)+'\n'
        (output/'corpus'/f'{eid}.txt').write_text(final,encoding='utf-8')
        inventory.append(dict(evidence_id=eid,file=f'corpus/{eid}.txt',sha256=digest(final),bytes=len(final.encode()),source_pdf_sha256=s['pdf_sha256'],source_pages=len(matches),included_pages=kept_pages,excluded_pages=[r['pdf_page'] for r in page_audit if r['evidence_id']==eid and r['status']=='EXCLUDED']))
    for filename,rows in [('operations.jsonl',operations),('page_audit.jsonl',page_audit)]:
        (output/'audit'/filename).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    write_json(output/'manifest.json',dict(corpus_version='DTI6302-MVP-v1',status='PREPARED_FOR_MVP_INDEXING; API_AND_RETRIEVAL_NOT_YET_VERIFIED',documents=inventory,source_count=12,research_papers=10,guidelines=2,source_pages=sum(r['source_pages'] for r in inventory),included_page_segments=sum(len(r['included_pages']) for r in inventory),validation_limits='Automated screening plus targeted visual comparison; no exhaustive manual/clinical validation. Evaluation questions are development queries for selected sources, not a held-out benchmark.'))
    print('BUILD COMPLETE. No API calls were made.',flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:build(args.output)
    except (ValueError,OSError) as exc:parser.exit(1,'BUILD FAILED: '+str(exc)+'\n')
