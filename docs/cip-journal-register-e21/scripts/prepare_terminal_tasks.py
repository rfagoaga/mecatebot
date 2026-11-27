#!/usr/bin/env python3
"""Offline CJ7 preparation tools. Never harvests, mutates sources, or merges authorities."""
from __future__ import annotations
import argparse, csv, hashlib, json, re, sqlite3, sys, unicodedata
from collections import defaultdict, Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
import xml.etree.ElementTree as ET

BASE = Path(__file__).resolve().parent
DEFAULT_AIO = BASE / 'AIO-OBSERVATIONS-CLEAN-20261030-002' / 'journal_observations.jsonl'
DEFAULT_HISTORY = Path('/Volumes/Fagoaga Super Naranja/z-PROJECTS/Citation 3.0/work/CJ6-HISTORY-CROSSREF-FULL-20261019-001')
DEFAULT_ANTHRO = BASE / 'anthropology_journal_article_bibliography.csv'


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def norm(value: object) -> str:
    """Case/punctuation insensitive key that retains non-Latin letters."""
    transliteration = str.maketrans({
        'ø':'o','Ø':'o','ł':'l','Ł':'l','đ':'d','Đ':'d','ð':'d','Ð':'d',
        'þ':'th','Þ':'th','æ':'ae','Æ':'ae','œ':'oe','Œ':'oe','ß':'ss',
        'ı':'i','İ':'i','ŋ':'n','Ŋ':'n','ħ':'h','Ħ':'h','ĸ':'k','ŧ':'t','Ŧ':'t',
    })
    s = unicodedata.normalize('NFKD', str(value or '')).translate(transliteration).casefold()
    chars=[]
    for ch in s:
        if unicodedata.combining(ch):
            continue
        chars.append(ch if ch.isalnum() else ' ')
    return ' '.join(''.join(chars).split())

def canon_url(value: str) -> str:
    """Scheme/query/fragment-insensitive comparison key; native URL is stored separately."""
    p = urlsplit(value.strip())
    host = (p.hostname or '').casefold().removeprefix('www.')
    path = re.sub(r'/+', '/', p.path).rstrip('/')
    return host + path

def jsonl(path: Path):
    with path.open(encoding='utf-8') as f:
        for line_no, line in enumerate(f, 1):
            if line.strip():
                yield line_no, json.loads(line)


def aio_records(path: Path):
    for line_no, row in jsonl(path):
        obs = row.get('observation', {})
        cells = obs.get('native_cells', [])
        links = obs.get('links', [])
        title = cells[0] if len(cells) > 0 else ''
        abbrev = cells[1] if len(cells) > 1 else ''
        status = cells[2] if len(cells) > 2 else ''
        current = cells[3] if len(cells) > 3 else ''
        native_urls = sorted({x.get('href', '').strip() for x in links if x.get('href')})
        urls = sorted({canon_url(u) for u in native_urls})
        ids = sorted({re.search(r'/journal/(\d+)', u).group(1) for u in urls if re.search(r'/journal/(\d+)', u)})
        yield {
            'record_id': ('AIO:' + ids[0]) if len(ids)==1 else ('AIO:MULTI:' + '|'.join(ids)) if ids else f'AIO:row-{line_no:04}',
            # AIO catalogue IDs group title variants (former/later titles) under one journal record,
            # so the catalogue ID is not an observation identity. observation_id is per source row.
            'observation_id': f'AIO-OBS:{line_no:05}',
            'catalogue_ids': ids, 'multiple_catalogue_ids': len(ids)>1,
            'source': 'AIO', 'source_row': line_no, 'title': title.strip(),
            'title_norm': norm(title), 'abbreviation': abbrev.strip(),
            'abbreviation_norm': norm(abbrev), 'status': status.strip(),
            'current_title': current.strip(), 'current_title_norm': norm(current),
            'former_title': '', 'issn': '', 'url': urls[0] if urls else '', 'url_native': native_urls[0] if native_urls else '',
            'source_page': row.get('page_url', ''), 'raw_file': row.get('raw_file', ''),
            'raw_sha256': row.get('raw_sha256', ''),
        }


def _obs_view(r):
    return {'observation_id':r.get('observation_id',r['record_id']),'record_id':r['record_id'],'source':r['source'],'source_row':r['source_row'],
            'title':r['title'],'abbreviation':r['abbreviation'],'status':r['status'],'current_title':r['current_title'],
            'former_title':r.get('former_title',''),'issns':r.get('issns',[]),'url':r.get('url',''),'url_native':r.get('url_native',''),
            'source_page':r.get('source_page',''),'raw_file':r['raw_file'],'raw_sha256':r.get('raw_sha256','')}


def _record_pairs(obs, keys_of, keep_pair):
    """Pair records by shared normalized keys, keeping the exact observations that matched.

    Returns {(left_record_id,right_record_id): {'reasons':set, 'observations':{obs_id: obs}}}.
    """
    from itertools import combinations
    buckets=defaultdict(list)
    for r in obs:
        for basis,key in keys_of(r):
            if key: buckets[(basis,key)].append(r)
    pairs=defaultdict(lambda:{'reasons':set(),'observations':{}})
    for (basis,key), rows in sorted(buckets.items()):
        by_rec=defaultdict(list)
        for r in rows: by_rec[r['record_id']].append(r)
        for left,right in combinations(sorted(by_rec),2):
            if not keep_pair(by_rec[left][0],by_rec[right][0]): continue
            p=pairs[(left,right)]
            p['reasons'].add((basis,key))
            for r in by_rec[left]+by_rec[right]: p['observations'][r.get('observation_id',r['record_id']+':'+str(r['source_row']))]=r
    return pairs


def _aio_keys(r):
    return [('title',r['title_norm']),('abbreviation',r['abbreviation_norm']),('current_title',r['current_title_norm']),('catalogue_record_url',r['url'])]


def aio_review(args):
    src=args.input; out=args.out
    if out.exists(): raise SystemExit(f'Output already exists; choose a new path: {out}')
    recs=list(aio_records(src))
    fields=['observation_id','record_id','source','source_row','title','title_norm','abbreviation','abbreviation_norm','status','current_title','current_title_norm','former_title','issn','catalogue_ids','multiple_catalogue_ids','url','url_native','source_page','raw_file','raw_sha256']
    # 1) Cross-catalogue candidates: different AIO catalogue IDs sharing a normalized key.
    pairs=_record_pairs(recs,_aio_keys,lambda a,b:True)
    groups=[]
    for (left,right),p in sorted(pairs.items()):
        groups.append({'candidate_group':f'AIO-{len(groups)+1:05}','candidate_type':'cross_catalogue_identity_candidate',
          'record_ids':[left,right],
          'match_reasons':[{'basis':b,'normalized_value':v} for b,v in sorted(p['reasons'])],
          'matching_observations':[_obs_view(r) for r in sorted(p['observations'].values(),key=lambda r:r['source_row'])],
          'disposition':'manual_review_required','merge_performed':False})
    # 2) Same catalogue ID observed more than once. AIO links title variants to one journal record,
    #    so split exact repeats (same normalized title) from title-variant linkage (different titles).
    occurrences=defaultdict(list)
    for r in recs: occurrences[r['record_id']].append(r)
    within=[]
    for rid, rows in sorted(occurrences.items()):
        if len(rows)<2: continue
        titles={r['title_norm'] for r in rows}
        ctype='aio_catalogue_title_variants' if len(titles)>1 else 'repeated_listing_same_title'
        within.append({'candidate_group':f'AIO-ID-{len(within)+1:05}','candidate_type':ctype,'record_id':rid,
          'observation_count':len(rows),'distinct_normalized_titles':len(titles),
          'observations':[_obs_view(r) for r in rows],
          'note':'AIO itself links these rows to one catalogue record. Title variants are evidence of title history to review, not a confirmed identity or an error.' if ctype=='aio_catalogue_title_variants' else 'Same title listed more than once (e.g. unnumbered and numbered listing pages).',
          'disposition':'manual_review_required','deduplication_performed':False})
    out.mkdir(parents=True,exist_ok=False)
    with (out/'aio_observations_normalized.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows({k:(json.dumps(r[k],ensure_ascii=False) if isinstance(r.get(k),list) else r.get(k,'')) for k in fields} for r in recs)
    with (out/'aio_candidate_groups.jsonl').open('w',encoding='utf-8') as f:
        for g in groups+within: f.write(json.dumps(g,ensure_ascii=False)+'\n')
    qfields=['candidate_group','candidate_type','record_ids','record_id','match_reasons','observation_count','distinct_normalized_titles','titles','disposition']
    with (out/'aio_review_queue.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=qfields);w.writeheader()
        for g in groups+within:
            obs_list=g.get('matching_observations',g.get('observations',[]))
            row={k:g.get(k,'') for k in qfields}
            row['titles']=' || '.join(f"[{o['source_row']}] {o['title']}" for o in obs_list)
            for k in ('record_ids','match_reasons'):
                if isinstance(row[k],list): row[k]=json.dumps(row[k],ensure_ascii=False)
            w.writerow(row)
    ctypes=Counter(g['candidate_type'] for g in within)
    summary={'input':str(src),'input_sha256':sha(src),'normalization':'NFKD + explicit transliteration of common Latin special letters; Unicode letters/numbers retained; case/punctuation normalized',
      'observations':len(recs),'unique_catalogue_ids':len(occurrences),
      'cross_catalogue_candidate_pairs':len(groups),
      'catalogue_ids_with_title_variants':ctypes.get('aio_catalogue_title_variants',0),
      'catalogue_ids_with_repeated_same_title':ctypes.get('repeated_listing_same_title',0),
      'status_counts':dict(Counter(r['status'] for r in recs)),'automatic_merges':0,'observation_deduplication':False,'original_observations_retained':True,
      'outputs':['aio_observations_normalized.csv','aio_candidate_groups.jsonl','aio_review_queue.csv']}
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False))

def load_issns(value):
    return sorted({re.sub(r'[^0-9Xx]','',x).upper() for x in re.split(r'[|;, ]+',str(value or '')) if re.sub(r'[^0-9Xx]','',x)})


def authority_candidates(args):
    if args.out.exists(): raise SystemExit(f'Output already exists; choose a new path: {args.out}')
    obs=[]
    for r in aio_records(args.aio):
        r['issns']=[]; r['former_title']=''; obs.append(r)
    with args.anthro.open(newline='',encoding='utf-8-sig') as f:
        for i,row in enumerate(csv.DictReader(f),1):
            ids=sorted(set(load_issns(row.get('route_issn',''))+load_issns(row.get('other_issns',''))))
            title=row.get('title','')
            rid=f"ANTHRO:{row.get('route_issn') or 'row'}:{i}"
            obs.append({'observation_id':rid,'record_id':rid,'source':'CJ6-Anthropology-operational-list','source_row':i,'title':title,'title_norm':norm(title),'abbreviation':'','abbreviation_norm':'','status':'','current_title':'','current_title_norm':'','former_title':'','issn':';'.join(ids),'issns':ids,'url':'','url_native':'','source_page':'','raw_file':str(args.anthro),'raw_sha256':''})
    extra_hashes={}
    if args.extra:
        for x in args.extra:
            file_hash=sha(x); extra_hashes[str(x)]=file_hash
            with x.open(newline='',encoding='utf-8-sig') as f:
                for i,row in enumerate(csv.DictReader(f),1):
                    title=row.get('title',''); source=row.get('source','extra')
                    rid=row.get('record_id') or f'{source}:{i}'
                    obs.append({'observation_id':f'{source}-OBS:{x.name}:{i}','record_id':rid,'source':source,'source_row':i,'title':title,'title_norm':norm(title),'abbreviation':row.get('abbreviation',''),'abbreviation_norm':norm(row.get('abbreviation','')),'status':row.get('status',''),'current_title':row.get('current_title',''),'current_title_norm':norm(row.get('current_title','')),'former_title':row.get('former_title',''),'issn':';'.join(load_issns(row.get('issn',''))),'issns':load_issns(row.get('issn','')),'url':canon_url(row.get('url','')) if row.get('url') else '','url_native':row.get('url',''),'source_page':'','raw_file':str(x),'raw_sha256':file_hash})
    def keys_of(r):
        ks=[('ISSN',i) for i in r.get('issns',[])]
        ks+=[('title',r.get('title_norm')),('current_title',r.get('current_title_norm')),('former_title',norm(r.get('former_title'))),('abbreviation',r.get('abbreviation_norm')),('catalogue_url',r.get('url'))]
        return ks
    pairs=_record_pairs(obs,keys_of,lambda a,b:a['source']!=b['source'])
    candidates=[]
    for (left,right),p in sorted(pairs.items()):
        candidates.append({'candidate_id':f'AUTH-{len(candidates)+1:06}','record_ids':[left,right],
          'match_reasons':[{'basis':b,'normalized_key':k} for b,k in sorted(p['reasons'])],
          'records':[_obs_view(r) for r in sorted(p['observations'].values(),key=lambda r:(r['source'],r['source_row']))],
          'decision':'review','automatic_merge':False})
    root=args.out;root.mkdir(parents=True,exist_ok=False)
    flat_fields=['observation_id','record_id','source','source_row','title','title_norm','abbreviation','status','current_title','former_title','issn','url','url_native','raw_file','raw_sha256']
    with (root/'authority_observations.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=flat_fields);w.writeheader();w.writerows({k:r.get(k,'') for k in flat_fields} for r in obs)
    with (root/'authority_candidates.jsonl').open('w',encoding='utf-8') as f:
        for c in candidates:f.write(json.dumps(c,ensure_ascii=False)+'\n')
    with (root/'authority_review_queue.csv').open('w',newline='',encoding='utf-8-sig') as f:
        cols=['candidate_id','record_ids','match_reasons','titles','records','decision','automatic_merge'];w=csv.DictWriter(f,fieldnames=cols);w.writeheader()
        for c in candidates:w.writerow({**c,'record_ids':json.dumps(c['record_ids']),'match_reasons':json.dumps(c['match_reasons'],ensure_ascii=False),'titles':' || '.join(f"[{r['source']} {r['source_row']}] {r['title']}" for r in c['records']),'records':json.dumps(c['records'],ensure_ascii=False)})
    summary={'observations':len(obs),'sources':sorted({r['source'] for r in obs}),'candidate_pairs':len(candidates),'candidate_pairs_with_multiple_reasons':sum(len(c['match_reasons'])>1 for c in candidates),
      'inputs':{'aio':str(args.aio),'aio_sha256':sha(args.aio),'anthro':str(args.anthro),'anthro_sha256':sha(args.anthro),'extra':extra_hashes},
      'normalization':'NFKD with retained/transliterated Unicode letters; exact normalized comparison','automatic_merges':0,
      'scope':'Cross-source exact candidates; not identity proof. Each candidate lists only the observations that produced the match. Human decisions required; source observations remain separate.'}
    (root/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(summary,ensure_ascii=False))

def history_audit(args):
    import os, time
    run_dir=args.run; report_path=args.report
    db=run_dir/'articles_bibliographies.sqlite'
    if not db.is_file(): raise SystemExit(f'Missing SQLite database: {db}')
    uri=db.resolve().as_uri()+'?mode=ro'
    conn=sqlite3.connect(uri,uri=True,timeout=10)
    conn.row_factory=sqlite3.Row
    parse_notes=[]
    def read_state(path):
        if not path.is_file(): return {}
        try: return json.loads(path.read_text(encoding='utf-8'))
        except (OSError,json.JSONDecodeError) as e:
            parse_notes.append({'file':str(path),'error':f'{type(e).__name__}: {e}'})
            return {}
    try:
        conn.execute('PRAGMA query_only=ON')
        tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        states=[]; counters={}
        if 'route_progress' in tables:
            states=[{'issn':r[0], **json.loads(r[1])} for r in conn.execute('SELECT issn,payload FROM route_progress')]
        if 'harvest_counters' in tables:
            counters=dict(conn.execute('SELECT name,value FROM harvest_counters'))
        pages=conn.execute('SELECT COUNT(*) FROM pages').fetchone()[0] if 'pages' in tables else None
        disk_summary=read_state(run_dir/'summary.json')
        contract=read_state(run_dir/'contract.json')
        planned=disk_summary.get('routes_planned')
        route_plan=Path(contract.get('plan','')) if contract.get('plan') else None
        if planned is None and route_plan and route_plan.is_file():
            with route_plan.open(encoding='utf-8') as f: planned=sum(1 for line in f if line.strip())
        names=[]
        with os.scandir(run_dir) as it:
            for entry in it:
                if entry.is_file(): names.append(entry.name)
        receipts=[n for n in names if n.endswith('.receipt.json') and n.startswith('crossref-')]
        incomplete=[n for n in names if 'incomplete-' in n]
        timing_file=run_dir/'page_timings.jsonl'
        timings=sum(1 for line in timing_file.open(encoding='utf-8') if line.strip()) if timing_file.is_file() else 0
        summary_mtime=(run_dir/'summary.json').stat().st_mtime if (run_dir/'summary.json').is_file() else None
        errors=[]
        for name in ['last_error.json','server_pause.json']:
            path=run_dir/name
            if path.is_file():
                data=read_state(path); mtime=path.stat().st_mtime
                item={'file':name,'data':data,'modified_utc':datetime.fromtimestamp(mtime,timezone.utc).isoformat(),'older_than_latest_summary':bool(summary_mtime and mtime<summary_mtime)}
                if data.get('retry_not_before') is not None:
                    expiry=float(data['retry_not_before'])
                    item['retry_not_before_utc']=datetime.fromtimestamp(expiry,timezone.utc).isoformat()
                    item['retry_window_expired']=expiry<=time.time()
                errors.append(item)
        finished=sum(bool(s.get('finished')) for s in states)
        counts_db={k:int(v) for k,v in counters.items()}
        discrepancies=[]
        for key,dbkey in [('routes_started',None),('routes_finished',None),('work_records','work_records'),('reference_entries','reference_entries'),('works_with_references','works_with_references')]:
            expected=disk_summary.get(key)
            actual=(len(states) if key=='routes_started' else finished if key=='routes_finished' else counts_db.get(dbkey))
            if expected is not None and actual is not None and expected!=actual:
                discrepancies.append({'field':key,'summary':expected,'database':actual})
        lock=args.lock
        owner_file=(lock/'owner.json') if lock.is_dir() else lock
        owner=read_state(owner_file)
        pid=owner.get('pid')
        owner_pid_exists=None
        if isinstance(pid,int):
            try: os.kill(pid,0); owner_pid_exists=True
            except ProcessLookupError: owner_pid_exists=False
            except PermissionError: owner_pid_exists=True
            except OSError: owner_pid_exists=False
        wal=db.with_name(db.name+'-wal'); shm=db.with_name(db.name+'-shm')
        db_stat=db.stat()
        timing_gap=(pages-timings) if pages is not None else None
        report={'observed_at_utc':datetime.now(timezone.utc).isoformat(),'run_directory':str(run_dir),'read_only':True,'lock_path':str(lock),'harvest_lock_present':lock.exists(),'lock_owner_pid':pid,'lock_owner_pid_exists':owner_pid_exists,'process_identity_verified':False,'database':str(db),'database_hash_skipped':'mutable multi-gigabyte SQLite database; do not hash while run may be active','database_bytes':db_stat.st_size,'database_modified_utc':datetime.fromtimestamp(db_stat.st_mtime,timezone.utc).isoformat(),'database_wal_bytes':wal.stat().st_size if wal.exists() else 0,'database_shm_bytes':shm.stat().st_size if shm.exists() else 0,'routes_planned':planned,'routes_started':len(states),'routes_finished':finished,'routes_unstarted':max(0,planned-len(states)) if planned is not None else None,'routes_started_unfinished':sum(not bool(s.get('finished')) for s in states),'unfinished_route_checkpoints':[{'issn':s['issn'],'page':s.get('page'),'attempt':s.get('attempt'),'has_cursor':bool(s.get('cursor'))} for s in states if not s.get('finished')],'pages_in_database':pages,'page_receipts':len(receipts),'page_timings':timings,'pages_minus_timing_rows':timing_gap,'timing_coverage_note':'Page timings were added after earlier pages; retries after cursor resets may also produce multiple timing rows for one unique page.','work_records':counts_db.get('work_records'),'reference_entries':counts_db.get('reference_entries'),'works_with_references':counts_db.get('works_with_references'),'incomplete_responses':len(incomplete),'error_artifacts':errors,'summary_modified_utc':datetime.fromtimestamp(summary_mtime,timezone.utc).isoformat() if summary_mtime else None,'summary_parse_notes':parse_notes,'latest_summary':disk_summary,'discrepancies':discrepancies,'sqlite_reader_note':'Read-only query snapshot. The harvester configures a 60-second busy timeout; this audit can briefly take a shared read lock.','scope':'Counts are an as-of snapshot and can change if the harvester is active. No network, resume, lock, database, or checkpoint writes.'}
    finally: conn.close()
    report_path.parent.mkdir(parents=True,exist_ok=True)
    report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))

def ddh_import(args):
    source=args.authorized_export
    if not source.is_file(): raise SystemExit('Authorized export file does not exist')
    if not args.authorization_note.strip(): raise SystemExit('Authorization note must be non-empty')
    if args.metadata_prefix not in {'oai_jmef','oai_dc'}: raise SystemExit('Unsupported DDH metadata prefix; use oai_jmef or oai_dc')
    input_hash=sha(source)
    tree=ET.parse(source); root=tree.getroot()
    ns={'oai':'http://www.openarchives.org/OAI/2.0/'}
    records=root.findall('.//oai:ListRecords/oai:record',ns)
    if not records: raise SystemExit('No OAI ListRecords records found in XML')
    out=args.out
    def lname(tag): return tag.rsplit('}',1)[-1]
    out.mkdir(parents=True,exist_ok=False); dest=out/'ddh_records.jsonl'; count=0
    with dest.open('w',encoding='utf-8') as f:
        for i,rec in enumerate(records,1):
            header=rec.find('oai:header',ns); md=rec.find('oai:metadata',ns)
            item={'source':'DDH','record_ordinal':i,'identifier':None if header is None else next((x.text for x in list(header) if lname(x.tag)=='identifier'),None),'datestamp':None if header is None else next((x.text for x in list(header) if lname(x.tag)=='datestamp'),None),'deleted':bool(header is not None and header.attrib.get('status')=='deleted'),'metadata_prefix':args.metadata_prefix,'fields':{},'metadata_xml':ET.tostring(md,encoding='unicode') if md is not None else None,'input_file':str(source),'input_sha256':input_hash}
            if md is not None:
                for el in md.iter():
                    if el is md: continue
                    key=lname(el.tag); val=' '.join(''.join(el.itertext()).split())
                    if val: item['fields'].setdefault(key,[]).append(val)
            f.write(json.dumps(item,ensure_ascii=False)+'\n');count+=1
    manifest={'source':'Diamond Discovery Hub','input_export':str(source),'input_sha256':input_hash,'metadata_prefix':args.metadata_prefix,'records_imported':count,'robots_preflight':{'robots_url':'https://ddh.edch.eu/robots.txt','status':'blocked','disallowed_paths':['/search','/api','/oai'],'harvest_performed':False},'authorization_note':args.authorization_note,'network_requests':0,'automatic_merges':0,'scope':'Offline import of an explicitly authorized local export; no requests to DDH.'}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(manifest,ensure_ascii=False))

def reproducible_report(args):
    out=args.out
    aio_summary={}; checks=[]; input_problems=[]
    aio_manifest=DEFAULT_AIO.parent/'manifest.json'; aio_audit=DEFAULT_AIO.parent/'audit.json'; rows=DEFAULT_AIO
    if aio_manifest.is_file() and aio_audit.is_file() and rows.is_file():
        m=json.loads(aio_manifest.read_text(encoding='utf-8')); a=json.loads(aio_audit.read_text(encoding='utf-8'))
        actual=sha(rows); checks.append({'artifact':str(rows),'expected_sha256':m.get('rows_sha256'),'actual_sha256':actual,'passed':m.get('rows_sha256')==actual})
        observations=list(aio_records(rows))
        actual_statuses=dict(Counter(r['status'] for r in observations))
        aio_discrepancies=[]
        expected_rows=m.get('journal_table_observations',a.get('rows'))
        if expected_rows is not None and expected_rows!=len(observations):
            aio_discrepancies.append({'field':'observations','preserved_summary':expected_rows,'reconstructed':len(observations)})
        if a.get('status_counts') is not None and a.get('status_counts')!=actual_statuses:
            aio_discrepancies.append({'field':'status_counts','preserved_audit':a.get('status_counts'),'reconstructed':actual_statuses})
        aio_summary={'observations':len(observations),'unique_catalogue_ids':len({r['record_id'] for r in observations}),'status_counts':actual_statuses,'audit_passed':a.get('passed'),'source_pages_hash_verified':a.get('source_page_hashes_verified'),'discrepancies':aio_discrepancies}
    else:
        input_problems.append('AIO observations, manifest or audit input missing; no AIO counts/hash checks reconstructed.')
    if aio_manifest.is_file():
        m=json.loads(aio_manifest.read_text(encoding='utf-8'))
        rawroot=BASE/'AIO-BROWSE-20261030-002'
        for b in sorted(m.get('input_page_bindings',[]),key=lambda x:(x.get('raw_file',''),x.get('requested_url',''))):
            p=rawroot/b['raw_file']; actual=sha(p) if p.is_file() else None
            checks.append({'artifact':str(p),'expected_sha256':b['raw_sha256'],'actual_sha256':actual,'passed':actual==b['raw_sha256']})
    ledger_info=None
    if args.source_ledger:
        ledger_path=args.source_ledger/'source_evidence_ledger.jsonl' if args.source_ledger.is_dir() else args.source_ledger
        if not ledger_path.is_file(): raise SystemExit(f'Source ledger not found at the explicitly supplied path: {ledger_path}')
        ledger_rows=sum(1 for line in ledger_path.open(encoding='utf-8') if line.strip())
        summary_path=ledger_path.parent/'summary.json'
        ledger_summary=json.loads(summary_path.read_text(encoding='utf-8')) if summary_path.is_file() else {}
        ledger_info={'path':str(ledger_path),'sha256':sha(ledger_path),'rows':ledger_rows,'declared_sources':ledger_summary.get('sources'),'row_count_matches_summary':ledger_rows==ledger_summary.get('sources') if ledger_summary.get('sources') is not None else None,'evidence_levels':ledger_summary.get('evidence_levels')}
    authority_info=None
    if args.authority:
        ap=args.authority/'authority_candidates.jsonl' if args.authority.is_dir() else args.authority
        if not ap.is_file(): raise SystemExit(f'Authority candidate file not found at the explicitly supplied path: {ap}')
        candidate_count=sum(1 for line in ap.open(encoding='utf-8') if line.strip())
        summary_path=ap.parent/'summary.json'; authority_summary=json.loads(summary_path.read_text(encoding='utf-8')) if summary_path.is_file() else {}
        expected_candidates=authority_summary.get('candidate_pairs',authority_summary.get('candidate_sets'))
        declared_aio=(authority_summary.get('inputs') or {}).get('aio_sha256')
        current_aio=sha(DEFAULT_AIO) if DEFAULT_AIO.is_file() else None
        authority_info={'path':str(ap),'sha256':sha(ap),'candidate_sets':candidate_count,'declared_candidate_sets':expected_candidates,'count_matches_summary':candidate_count==expected_candidates if expected_candidates is not None else None,
                        'built_from_aio_sha256':declared_aio,'report_aio_sha256':current_aio,'same_aio_input':(declared_aio==current_aio) if declared_aio else None,'automatic_merges':0}
    history=None
    if args.history_audit:
        if not args.history_audit.is_file(): raise SystemExit(f'History audit JSON not found: {args.history_audit}')
        history=json.loads(args.history_audit.read_text(encoding='utf-8'))
    failures=[c for c in checks if not c['passed']]
    # Consistency problems that should make the command exit non-zero (report is still written).
    blocking=[]
    if failures: blocking.append(f'{len(failures)} hash check(s) failed')
    if aio_summary.get('discrepancies'): blocking.append('AIO reconstructed counts differ from preserved audit')
    if ledger_info and ledger_info.get('row_count_matches_summary') is False: blocking.append('Source ledger row count differs from its summary.json')
    if authority_info and authority_info.get('count_matches_summary') is False: blocking.append('Authority candidate count differs from its summary.json')
    if authority_info and authority_info.get('same_aio_input') is False: blocking.append('Authority candidates were built from a different AIO input than this report checks')
    if authority_info and authority_info.get('same_aio_input') is None: input_problems.append('Authority summary does not declare its AIO input hash (generated by an older script version).')
    if history is not None and not history.get('read_only'): blocking.append('History audit JSON is not marked read_only')
    report={'generated_at_utc':datetime.now(timezone.utc).isoformat(),'aio':aio_summary,'hash_checks':{'total':len(checks),'passed':len(checks)-len(failures),'failed':len(failures),'failures':failures},'history_audit_input':str(args.history_audit) if args.history_audit else None,'history':history,'source_ledger':ledger_info,'authority_candidates':authority_info,'input_problems':input_problems,'blocking_problems':blocking,'passed':not blocking,'original_source_files_modified':False,'automatic_merges':0}
    lines=['# CJ7 reproducible evidence report','',f"Generated UTC: {report['generated_at_utc']}",'',f"- AIO observations: {aio_summary.get('observations','not available')}",f"- AIO hash checks: {report['hash_checks']['passed']}/{report['hash_checks']['total']} passed",f"- History audit: {'included from '+str(args.history_audit) if history is not None else 'not included'}",f"- Source ledger rows: {ledger_info.get('rows') if ledger_info else 'not included'}",f"- Authority candidate pairs: {authority_info.get('candidate_sets') if authority_info else 'not included'}",'- Automatic merges: 0','- Original source files modified: false','']
    lines.insert(3, f"**Result: {'PASSED' if not blocking else 'FAILED'}**")
    lines.insert(4, '')
    if blocking:
        lines += ['## Blocking problems',''] + [f'- {problem}' for problem in blocking] + ['']
    if history is not None:
        lines += ['## History snapshot','',f"- Observed UTC: {history.get('observed_at_utc')}",f"- Routes finished/planned: {history.get('routes_finished')}/{history.get('routes_planned')}",f"- Work records: {history.get('work_records')}; reference entries: {history.get('reference_entries')}",f"- Lock present: {history.get('harvest_lock_present')}; owner PID exists: {history.get('lock_owner_pid_exists')}",'']
    if input_problems:
        lines += ['## Input problems',''] + [f'- {problem}' for problem in input_problems] + ['']
    if failures:
        lines += ['## Hash failures','']+[f"- {x['artifact']}: expected {x['expected_sha256']}, got {x['actual_sha256']}" for x in failures]
    # Create the destination only after all input validation and report assembly succeeded.
    out.mkdir(parents=True,exist_ok=False)
    (out/'reproducible_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'reproducible_report.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))
    if blocking:
        print('REPORT FAILED: ' + '; '.join(blocking), file=sys.stderr)
        raise SystemExit(3)

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('aio-review');a.add_argument('--input',type=Path,default=DEFAULT_AIO);a.add_argument('--out',type=Path,required=True);a.set_defaults(func=aio_review)
    a=sub.add_parser('authority-candidates');a.add_argument('--aio',type=Path,default=DEFAULT_AIO);a.add_argument('--anthro',type=Path,default=DEFAULT_ANTHRO);a.add_argument('--extra',type=Path,action='append');a.add_argument('--out',type=Path,required=True);a.set_defaults(func=authority_candidates)
    a=sub.add_parser('history-audit');a.add_argument('--run',type=Path,default=DEFAULT_HISTORY);a.add_argument('--lock',type=Path,default=BASE.parent/'cj6_work'/'.history_crossref_full.lock');a.add_argument('--report',type=Path,required=True);a.set_defaults(func=history_audit)
    a=sub.add_parser('ddh-import');a.add_argument('--authorized-export',type=Path,required=True);a.add_argument('--authorization-note',required=True);a.add_argument('--metadata-prefix',default='oai_jmef');a.add_argument('--out',type=Path,required=True);a.set_defaults(func=ddh_import)
    a=sub.add_parser('report');a.add_argument('--out',type=Path,required=True);a.add_argument('--source-ledger',type=Path);a.add_argument('--authority',type=Path);a.add_argument('--history-audit',type=Path);a.set_defaults(func=reproducible_report)
    args=p.parse_args();args.func(args)
if __name__=='__main__': main()
