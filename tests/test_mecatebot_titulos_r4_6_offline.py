import importlib.util, json, sys, os, shutil, subprocess, copy, builtins, getpass
from pathlib import Path
import tempfile

SRC = str(Path(__file__).resolve().parents[1] / 'mecatebot_titulos_r4_6.py')
spec = importlib.util.spec_from_file_location('m', SRC); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
ROOT = Path(tempfile.mkdtemp(prefix='mecatebot_test_', dir=Path(__file__).resolve().parent)); shutil.rmtree(ROOT, ignore_errors=True); ROOT.mkdir()
m.RUNS_ROOT = str(ROOT)

def ref(): return [{'snaks': {'P248': [{'snaktype': 'value', 'property': 'P248', 'datavalue': {'value': {'entity-type': 'item', 'id': 'Q1227538'}, 'type': 'wikibase-entityid'}}]}}]
def st(prop, v, quals=None, refs=True, sid=None):
    if isinstance(v, str) and v.startswith('Q'): dv = {'entity-type': 'item', 'numeric-id': int(v[1:]), 'id': v}
    else: dv = v
    c = {'mainsnak': {'snaktype': 'value', 'property': prop, 'datavalue': {'value': dv}}, 'type': 'statement', 'rank': 'normal'}
    if refs: c['references'] = ref()
    if quals: c['qualifiers'] = quals
    if sid: c['id'] = sid
    return c

ITEMS = {'Q737498': {}, 'Q1860': {}, 'Q5146': {}, 'Q155': {}, 'Q500': {}, 'Q1321': {}}
SEARCH = {}           # query -> hits ; '!error' -> raise
def ent(qid, claims, labels=None):
    e = {'id': qid, 'lastrevid': 10, 'claims': {}, 'labels': labels or {}, 'aliases': {}}
    for c in claims: e['claims'].setdefault(c['mainsnak']['property'], []).append(c)
    return e
ENT = {q: {'id': q, 'claims': {}, 'labels': {}, 'aliases': {}, 'lastrevid': 1} for q in ITEMS}
for q in m.SANDBOX_ITEMS: ENT[q] = {'id': q, 'claims': {}, 'labels': {}, 'aliases': {}, 'lastrevid': 5}

class FakeApi:
    def __init__(self, **kw): self.bot_flag = False; self.edits = []; self.fail_edit = False
    def login(self, u, p): return {'name': 'MecateBot', 'groups': ['user']}
    def entities(self, ids): return {i: ENT.get(i, {'missing': ''}) for i in ids}
    def search(self, q, limit=500, max_pages=10):
        for key, v in SEARCH.items():
            if key in q:
                if v == '!error': raise m.SearchIncomplete(q + ': simulated error')
                return v
        return []
    REV = {}
    SUMMARIES = []
    def create(self, data, summary):
        if FakeApi.fail: raise TimeoutError('simulated timeout')
        n = 1000 + len(FakeApi.REV); q = f'Q{n}'; FakeApi.REV[str(n)] = q; FakeApi.SUMMARIES.append(summary)
        return {'entity': {'id': q, 'lastrevid': n}}
    def edit(self, qid, data, base, summary):
        if FakeApi.fail: raise TimeoutError('simulated timeout')
        n = 1000 + len(FakeApi.REV); FakeApi.REV[str(n)] = qid; FakeApi.SUMMARIES.append(summary)
        return {'entity': {'id': qid, 'lastrevid': n}}
    def revisions(self, revids):
        return {str(r): FakeApi.REV.get(str(r)) for r in revids if str(r) in FakeApi.REV and not FakeApi.lose}
FakeApi.fail = False
FakeApi.lose = False
m.Api = FakeApi

def create_plan(pid, issns, title, extra=None, labels='mul'):
    claims = [st('P31', 'Q737498')] + [st('P236', x) for x in issns] + (extra or [])
    return {'action': 'create', 'plan_id': pid, 'journal_id': issns[0], 'title': title, 'match_issns': issns,
            'search_issns': issns, 'search_titles': [title], 'data': {'labels': {'mul': {'language': 'mul', 'value': title}}, 'claims': claims}}

def run(plans, args, name):
    out = ROOT / name; pf = ROOT / f'{name}.jsonl'
    pf.write_text(''.join(json.dumps(p, ensure_ascii=False) + '\n' for p in plans))
    sys.argv = ['x', '--plans', str(pf), '--out', str(out)] + args
    code = 0
    try: m.main()
    except SystemExit as e: code = str(e)
    rows = [json.loads(l) for l in (out / 'edit_log.jsonl').open()] if (out / 'edit_log.jsonl').exists() else []
    return code, {r['plan_qid']: r for r in rows if r.get('type') != 'header'}, out

res = []
def check(name, cond):
    res.append((name, bool(cond))); print(('OK  ' if cond else 'FAIL'), name)

# --- create cases (dry run)
SEARCH.update({'P236=1111-1111': ['Q4115189'], 'P236=2222-2222': ['Q100', 'Q101'], 'P7363=2222-2222': ['Q102'],
               'P8375=555': ['Q300'], '"วารสารทดสอบ"': ['Q400'], 'P236=3333-3333': '!error'})
ENT['Q400'] = ent('Q400', [st('P31', 'Q737498'), st('P236', '9999-9999')], {'th': {'value': 'วารสารทดสอบ'}})
plans = [
    create_plan('new:clean', ['1234-5678'], 'Revista Limpia', [st('P407', 'Q5146')]),
    create_plan('new:sandboxonly', ['1111-1111'], 'Revista Sandbox'),
    create_plan('new:dup', ['2222-2222'], 'Revista Duplicada'),
    create_plan('new:p7363nolang', ['4444-4444'], 'Revista Sin Idioma', [st('P7363', '4444-4444')]),
    create_plan('new:p8375', ['5555-5555'], 'Revista Crossref', [st('P8375', '555')]),
    dict(create_plan('new:crdisc', ['6666-6666'], 'Revista Descubierta'), search_crossref_ids=['555']),
    create_plan('new:bilingual', ['7777-7777'], 'Journal of Testing - วารสารทดสอบ'),
    create_plan('new:searcherr', ['3333-3333'], 'Revista Error'),
    create_plan('new:p407noref', ['8888-8888'], 'Revista Ref', [st('P407', 'Q1860', refs=False)]),
    create_plan('new:p856noq', ['8889-8889'], 'Revista Web', [st('P856', 'https://x.org')]),
    create_plan('new:p7363ok', ['8890-8890'], 'Revista Con ISSNL', [st('P7363', '8890-8890'), st('P407', 'Q5146')]),
]
code, r, out = run(plans, [], 'create_dry')
check('clean create -> dry_run', r['new:clean']['result'] == 'dry_run')
check('sandbox-only ISSN does not block', r['new:sandboxonly']['result'] == 'dry_run' and 'issn_hits_sandbox_ignored' in r['new:sandboxonly'])
check('dup ISSN -> review with ALL qids', r['new:dup']['result'] == 'review' and r['new:dup']['issn_hits']['2222-2222'] == {'P236': ['Q100', 'Q101'], 'P7363': ['Q102']})
check('adding P8375 refused', r['new:p8375']['result'] == 'review' and 'P8375' in r['new:p8375']['reason'])
check('P8375 discovery hit -> review', r['new:crdisc']['result'] == 'review' and r['new:crdisc']['crossref_id_hits'] == {'555': ['Q300']})
check('bilingual title part found -> review', r['new:bilingual']['result'] == 'review' and 'วารสารทดสอบ' in r['new:bilingual']['title_variants'])
check('search error -> review (incomplete)', r['new:searcherr']['result'] == 'review' and 'incomplete' in r['new:searcherr']['reason'])
check('P407 without reference -> review', r['new:p407noref']['result'] == 'review')
check('P856 without P407 qualifier -> review', r['new:p856noq']['result'] == 'review')
check('P7363 without --allow-p7363 -> review', r['new:p7363ok']['result'] == 'review' and 'allow-p7363' in r['new:p7363ok']['reason'])
s = json.load(open(out / 'run_summary.json')); check('summary done with counts', s['status'] == 'done' and s['results_this_run'])
code, r, out = run([plans[-1], plans[3]], ['--allow-p7363'], 'create_dry_allow')
check('P7363 without sourced P407 -> review', r['new:p7363nolang']['result'] == 'review' and 'ISSN-L' in r['new:p7363nolang']['reason'])
check('P7363 with sourced P407 + allow -> dry_run', r['new:p7363ok']['result'] == 'dry_run')

# --- complete / correct
ENT['Q200'] = ent('Q200', [st('P31', 'Q737498'), st('P236', '1212-1212'), st('P407', 'Q1860')])
ENT['Q201'] = ent('Q201', [st('P31', 'Q737498'), st('P236', '1313-1313'),
                          st('P856', 'https://y.org', sid='Q201$abc', refs=False)])
ENT['Q202'] = ent('Q202', [st('P31', 'Q5'), st('P236', '1414-1414')])
comp = [
    {'action': 'complete', 'plan_id': 'c:p1476', 'qid': 'Q200', 'match_issns': ['1212-1212'], 'search_issns': ['1212-1212'],
     'data': {'claims': [st('P1476', {'text': 'Revista', 'language': 'es'}), st('P571', {'time': '+1990-00-00T00:00:00Z', 'precision': 9})]}},
    {'action': 'complete', 'plan_id': 'c:p7363', 'qid': 'Q200', 'match_issns': ['1212-1212'], 'data': {'claims': [st('P7363', '1212-1212')]}},
    {'action': 'complete', 'plan_id': 'c:p856', 'qid': 'Q200', 'match_issns': ['1212-1212'], 'data': {'claims': [st('P856', 'https://z.org')]}},
    {'action': 'complete', 'plan_id': 'c:notjournal', 'qid': 'Q202', 'match_issns': ['1414-1414'], 'data': {'claims': [st('P407', 'Q1860')]}},
    {'action': 'correct', 'plan_id': 'x:ok', 'qid': 'Q201', 'match_issns': ['1313-1313'], 'reason': 'website language',
     'corrections': [{'statement_id': 'Q201$abc', 'expect': {'mainsnak': st('P856', 'https://y.org')['mainsnak']},
                      'replace': {'qualifiers': {'P407': [st('P407', 'Q1860')['mainsnak']]}, 'qualifiers-order': ['P407']}}],
     'data': {'claims': []}},
    {'action': 'correct', 'plan_id': 'x:stale', 'qid': 'Q201', 'match_issns': ['1313-1313'], 'reason': 'x',
     'corrections': [{'statement_id': 'Q201$abc', 'expect': {'mainsnak': st('P856', 'https://OLD.org')['mainsnak']}, 'replace': {}}],
     'data': {'claims': []}},
]
code, r, out = run(comp, ['--allow-p7363'], 'complete_dry')
check('complete with P1476/time no KeyError -> dry_run', r['c:p1476']['result'] == 'dry_run')
check('complete P7363: item P407 has ref -> ok', r['c:p7363']['result'] == 'dry_run')
check('complete P856 without qualifier -> review', r['c:p856']['result'] == 'review')
check('complete target not journal -> review', r['c:notjournal']['result'] == 'review')
check('correct matching statement -> dry_run', r['x:ok']['result'] == 'dry_run' and r['x:ok']['payload']['claims'][0]['id'] == 'Q201$abc')
check('correct stale statement -> review', r['x:stale']['result'] == 'review')

# --- brake
code, r, out = run(plans[:1], ['--live'], 'live_noscope'); check('live without scope refused', 'approved-scope' in str(code))
pf = ROOT / 'tmpout.jsonl'; pf.write_text(json.dumps(plans[0]) + '\n')
sys.argv = ['x', '--plans', str(pf), '--out', '/tmp/x', '--live', '--sandbox']
try: m.main(); c = ''
except SystemExit as e: c = str(e)
check('live out in /tmp refused', 'not allowed' in c)
code, r, out = run(plans[:2], ['--write-scope-draft', str(ROOT / 'scope.csv')], 'draft')
import csv
rows = list(csv.DictReader(open(ROOT / 'scope.csv'))); check('scope draft written', len(rows) == 2)
p_changed = copy.deepcopy(plans[:1]); p_changed[0]['title'] = 'changed'
code, r, out = run(p_changed, ['--live', '--approved-scope', str(ROOT / 'scope.csv')], 'live_changed')
check('changed plan vs scope refused', 'does not match' in str(code))
# live with scope, wrong confirmation
builtins.input = lambda *_: 'nope'; getpass.getpass = lambda *_: 'x'
code, r, out = run(plans[:2], ['--live', '--approved-scope', str(ROOT / 'scope.csv')], 'live_badconfirm')
check('wrong scope confirmation refused', 'not confirmed' in str(code))
# live with scope OK and uncertain response -> summary written
sha8 = __import__('hashlib').sha256((ROOT / 'scope.csv').read_bytes()).hexdigest()[:8]
builtins.input = lambda *_: sha8; FakeApi.fail = True; m.SEARCH = None
code, r, out = run(plans[:2], ['--live', '--approved-scope', str(ROOT / 'scope.csv'), '--per-minute', '1000'], 'live_uncertain')
s = json.load(open(out / 'run_summary.json'))
check('uncertain -> stopped, summary + csv written', 'Uncertain' in str(code) and s['status'].startswith('halted') and (out / 'edit_log.csv').exists() and r['new:clean']['result'] == 'uncertain')
FakeApi.fail = False
# reuse folder with another scope
(ROOT / 'scope2.csv').write_text('plan_id,sha256\n' + f"new:clean,{m.plan_sha(plans[0])}\n")
code, r, out2 = run(plans[:1], ['--live', '--approved-scope', str(ROOT / 'scope2.csv')], 'live_uncertain')
check('reused live folder with other scope refused', 'another scope' in str(code))
# live ok
code, r, out = run(plans[:2], ['--live', '--approved-scope', str(ROOT / 'scope.csv'), '--per-minute', '1000'], 'live_ok')
check('live ok creates both', r['new:clean']['result'] == 'created' and r['new:sandboxonly']['result'] == 'created')
h = json.loads(open(out / 'edit_log.jsonl').readline()); check('header has scope sha', h['scope_sha256'] and h['plans_sha256'])

# --- r4.1: P1476 held when the item already has a title
ENT['Q210'] = ent('Q210', [st('P31', 'Q737498'), st('P236', '1515-1515'), st('P1476', {'text': 'Revista Vieja', 'language': 'es'})])
pl = [{'action': 'complete', 'plan_id': 'c:title2', 'qid': 'Q210', 'match_issns': ['1515-1515'],
       'data': {'claims': [st('P1476', {'text': 'Revista Nueva', 'language': 'es'})]}},
      {'action': 'complete', 'plan_id': 'c:title2b', 'qid': 'Q210', 'match_issns': ['1515-1515'],
       'data': {'claims': [st('P1476', {'text': 'Revista Nueva', 'language': 'es'}), st('P407', 'Q1321')]}}]
code, r, out = run(pl, [], 'title_held')
check('r4.1: second title not sent, noted', r['c:title2']['result'] == 'nothing_to_do' and any('P1476 held' in n for n in r['c:title2']['notes']))
check('r4.1: rest of the plan still goes, title held', r['c:title2b']['result'] == 'dry_run' and [c['mainsnak']['property'] for c in r['c:title2b']['payload']['claims']] == ['P407'])

# --- r4.2: blocks, EditGroups, revision check, auto stops
clean3 = [create_plan(f'new:b{i}', [f'4{i}00-000{i}'], f'Revista Bloque {i}') for i in range(1, 6)]
for p in clean3: p['data']['claims'] = [c for c in p['data']['claims']]
import csv as _csv, hashlib as _h
sc = ROOT / 'scope_blocks.csv'
with open(sc, 'w', newline='') as f:
    w = _csv.writer(f); w.writerow(['plan_id', 'sha256'])
    for p in clean3: w.writerow([p['plan_id'], m.plan_sha(p)])
builtins.input = lambda *_: _h.sha256(sc.read_bytes()).hexdigest()[:8]
FakeApi.SUMMARIES.clear()
code, r, out = run(clean3, ['--live', '--approved-scope', str(sc), '--per-minute', '100000', '--block-size', '2', '--pause-between-blocks', '0'], 'blocks_ok')
blocks = list(_csv.DictReader(open(out / 'blocks.csv')))
check('r4.2: 5 plans in blocks of 2 -> 3 blocks, all revision checks OK', len(blocks) == 3 and all(b['revision_check'] == 'OK' for b in blocks) and code == 0)
check('r4.2: every summary carries its EditGroups link', all('toollabs:editgroups/b/CB/' in s_ for s_ in FakeApi.SUMMARIES) and len({s_[-30:] for s_ in FakeApi.SUMMARIES}) == 3)
check('r4.2: block summary files written', len(list(out.glob('block_*_summary.json'))) == 3)
FakeApi.lose = True
code, r, out = run(clean3, ['--live', '--approved-scope', str(sc), '--per-minute', '100000', '--block-size', '2', '--pause-between-blocks', '0'], 'blocks_lost')
check('r4.2: revision not found -> stop after first block', 'revision check failed' in str(code) and len(list(_csv.DictReader(open(out / 'blocks.csv')))) == 1)
FakeApi.lose = False
SEARCH['P236=4100-0001'] = ['Q77']; SEARCH['P236=4200-0002'] = ['Q78']
code, r, out = run(clean3, ['--live', '--approved-scope', str(sc), '--per-minute', '100000', '--block-size', '2', '--pause-between-blocks', '0'], 'blocks_review')
check('r4.2: review share check only from 10 plans (small block passes)', code == 0)
code, r, out = run(clean3, ['--block-size', '5', '--max-review-share', '0.1'], 'dry_review_small')
check('r4.2: dry run with blocks works', code == 0 and (out / 'blocks.csv').exists())
many = [create_plan(f'new:r{i}', [f'5{i:02d}0-0001'], f'Revista Rev {i}') for i in range(12)]
for i in range(12): SEARCH[f'P236=5{i:02d}0-0001'] = [f'Q9{i:02d}']
scm = ROOT / 'scope_many.csv'
with open(scm, 'w', newline='') as f:
    w = _csv.writer(f); w.writerow(['plan_id', 'sha256'])
    for p in many: w.writerow([p['plan_id'], m.plan_sha(p)])
builtins.input = lambda *_: _h.sha256(scm.read_bytes()).hexdigest()[:8]
code, r, out = run(many, ['--live', '--approved-scope', str(scm), '--per-minute', '100000', '--block-size', '12', '--pause-between-blocks', '0'], 'live_review_stop')
check('r4.2: live block with >30% reviews (>=10 plans) stops', 'to review' in str(code))

# --- r4.3: patient maxlag; refusal = not written
RealApi = spec.loader  # placeholder
import types, io
real = importlib.util.module_from_spec(importlib.util.spec_from_file_location('m2', SRC)); importlib.util.spec_from_file_location('m2', SRC).loader.exec_module(real)
class Resp:
    def __init__(self, d, ra=None): self.d = d; self.headers = {'Retry-After': ra} if ra else {}
    def read(self): return json.dumps(self.d).encode()
    def __enter__(self): return self
    def __exit__(self, *a): return False
seq = [{'error': {'code': 'maxlag', 'info': 'Waiting for wdqs: 600 s lagged'}}] * 3 + [{'ok': 1}]
api = real.Api(); api.op = types.SimpleNamespace(open=lambda req, timeout=60: Resp(seq.pop(0), '0'))
real.time.sleep = lambda s_: None
check('r4.3: waits through maxlag and returns the answer', api.call({'action': 'x'}) == {'ok': 1})
api2 = real.Api(); api2.max_lag_wait = -1
api2.op = types.SimpleNamespace(open=lambda req, timeout=60: Resp({'error': {'code': 'maxlag', 'info': 'lag'}}))
try:
    api2.call({'action': 'x'}); ok = False
except real.LagStop: ok = True
check('r4.3: gives up after max-lag-wait with LagStop', ok)
orig_create = FakeApi.create
def lag_create(self, data, summary): raise m.LagStop('simulated long lag')
FakeApi.create = lag_create
lp = [create_plan('new:lag1', ['6100-0001'], 'Revista Lag')]
scl = ROOT / 'scope_lag.csv'
with open(scl, 'w', newline='') as f:
    w = _csv.writer(f); w.writerow(['plan_id', 'sha256']); w.writerow([lp[0]['plan_id'], m.plan_sha(lp[0])])
builtins.input = lambda *_: _h.sha256(scl.read_bytes()).hexdigest()[:8]
code, r, out = run(lp, ['--live', '--approved-scope', str(scl), '--per-minute', '100000'], 'lag_stop')
s_ = json.load(open(out / 'run_summary.json'))
check('r4.3: lag refusal -> not_written_lag, clean halt, summary', r['new:lag1']['result'] == 'not_written_lag' and 'NOT written' in str(code) and s_['status'].startswith('halted'))
FakeApi.create = orig_create
code, r, out = run(lp, ['--live', '--approved-scope', str(scl), '--per-minute', '100000'], 'lag_stop')
check('r4.3: rerun resumes and writes the plan', r['new:lag1']['result'] == 'created')

# --- r4.4: CAPTCHA stops at once; error limit mid-block
def cap_create(self, data, summary):
    return {'error': {'code': 'failed-save', 'info': 'The save has failed.', 'messages': [{'name': 'wikibase-api-failed-save'}, {'name': 'captcha-edit-fail'}], 'captcha': {'type': 'hcaptcha'}}}
FakeApi.create = cap_create
cp = [create_plan(f'new:cap{i}', [f'62{i}0-0001'], f'Revista Cap {i}') for i in range(3)]
scc = ROOT / 'scope_cap.csv'
with open(scc, 'w', newline='') as f:
    w = _csv.writer(f); w.writerow(['plan_id', 'sha256'])
    for p in cp: w.writerow([p['plan_id'], m.plan_sha(p)])
builtins.input = lambda *_: _h.sha256(scc.read_bytes()).hexdigest()[:8]
code, r, out = run(cp, ['--live', '--approved-scope', str(scc), '--per-minute', '100000'], 'captcha_stop')
check('r4.4: CAPTCHA stops at the first plan', 'CAPTCHA' in str(code) and len(r) == 1 and r['new:cap0']['result'] == 'error')
def err_create(self, data, summary): return {'error': {'code': 'modification-failed', 'info': 'x'}}
FakeApi.create = err_create
ep = [create_plan(f'new:err{i}', [f'63{i}0-0001'], f'Revista Err {i}') for i in range(6)]
sce = ROOT / 'scope_err.csv'
with open(sce, 'w', newline='') as f:
    w = _csv.writer(f); w.writerow(['plan_id', 'sha256'])
    for p in ep: w.writerow([p['plan_id'], m.plan_sha(p)])
builtins.input = lambda *_: _h.sha256(sce.read_bytes()).hexdigest()[:8]
code, r, out = run(ep, ['--live', '--approved-scope', str(sce), '--per-minute', '100000', '--block-size', '50'], 'err_stop')
check('r4.4: 3rd error in a block stops at once (not at block end)', 'API errors' in str(code) and len(r) == 3)
FakeApi.create = orig_create

# --- r4.6: no connection = not sent -> wait and retry; timeout after send -> still raises
import socket as _sock, urllib.error as _ue
calls = {'n': 0}
def flaky(req, timeout=60):
    calls['n'] += 1
    if calls['n'] <= 2: raise _ue.URLError(_sock.gaierror(8, 'nodename nor servname provided'))
    return Resp({'ok': 2})
api3 = real.Api(); api3.op = types.SimpleNamespace(open=flaky)
check('r4.6: DNS failure -> waits and retries, then answers', api3.call({'action': 'x'}, post=True) == {'ok': 2} and calls['n'] == 3)
def to(req, timeout=60): raise _ue.URLError(_sock.timeout('timed out'))
api4 = real.Api(); api4.op = types.SimpleNamespace(open=to)
try:
    api4.call({'action': 'x'}, post=True); ok = False
except _ue.URLError: ok = True
check('r4.6: timeout (may have been sent) is NOT retried', ok)

print(f'\n{sum(ok for _, ok in res)}/{len(res)} passed')
