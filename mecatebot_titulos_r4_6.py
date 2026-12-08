#!/usr/bin/env python3
"""MecateBot r4.6 (2026-12-08)

r4.6 = r4.5 (sha256 ef1474b1…) + survives a lost connection (sandbox test, 8 Dec 02:53 UTC: after 79 min waiting for
maxlag, the Mac lost DNS and r4.5 stopped as "uncertain"):
  * when the request could not even reach Wikidata (DNS failure, connection refused, network or host unreachable),
    nothing was sent, so nothing can have been written: the bot waits (same pace as maxlag) and retries, within the
    same --max-lag-wait budget, printing "no connection";
  * errors AFTER the request may have reached Wikidata (timeouts, connection reset while reading the answer) are
    still "uncertain" and stop the run, as before.

MecateBot r4.5 (2026-12-07)

r4.5 = r4.4 (sha256 98a711de…) + maxlag retries at most every 60 s (--lag-poll, default 60) instead of growing to
5 min. Wikidata lag oscillates (WDQS catches up, bots resume, it lags again: phabricator T252091, T421642); short
windows open and a long back-off misses them. A refused request costs Wikidata nothing.

MecateBot r4.4 (2026-12-07)

r4.4 = r4.3 (sha256 6a02e51f…) + two stops learned from the first live run (7 Dec, 7 edits refused, 0 written):
  * a CAPTCHA answer (captcha-edit-fail / "captcha" in the API error) stops the run AT ONCE: it is a permission
    problem that does not fix itself, and the bot never tries to solve or bypass a CAPTCHA;
  * the error limit (--max-errors per block) is checked after every error, not only when the block closes.

MecateBot r4.3 (2026-12-07)

r4.3 = r4.2 (sha256 ffed745d…) + patient maxlag handling for unattended runs (first live run, 7 Dec 04:21 UTC:
the query service was ~670 s behind and r4.2 gave up after ~3 min):
  * when Wikidata answers "maxlag", the bot waits and retries (5 s, 10 s, ... up to 5 min between tries) for up to
    --max-lag-wait hours (default 8), printing the lag reported by Wikidata;
  * a maxlag answer means the edit was REFUSED, nothing was written: if the wait runs out, the plan is logged as
    "not_written_lag" (never "uncertain") and the run stops cleanly; rerunning the same command resumes there.

MecateBot r4.2 (2026-12-07)

r4.2 = r4.1 (sha256 fb1994af…) + unattended runs in revertible blocks (Chi, 7 Dec):
  * --block-size N (default 50): the run is cut into blocks; every edit of a block carries the same EditGroups id
    in its summary ([[:toollabs:editgroups/b/CB/<id>|details]]), so a whole block can be reviewed or undone at
    https://editgroups.toolforge.org/b/CB/<id>/ without touching the other blocks;
  * at the end of each live block the runner checks every revision it logged (action=query&revids): the revision
    must exist and belong to the logged item; any mismatch stops the run;
  * automatic stops (live runs): an uncertain response (as before); more than --max-errors API errors in a block
    (default 2); more than --max-review-share of a block (>= 10 plans) going to review (default 0.30: a sign that
    data or Wikidata changed); dry runs report blocks but never stop for these;
  * blocks.csv + block_NN_summary.json (EditGroups link, counts, first/last plan) for the report;
  * --pause-between-blocks seconds (default 30).

MecateBot r4.1 (2026-12-07)

r4.1 = r4 (sha256 3158c5f5…) + one rule (Chi, 7 Dec): on an existing item that already has a title (P1476), a
different title from the plan is NOT sent; it stays in the log notes ("P1476 held: item already has a title").
The same title with a missing source still gets our reference added. Control battery r4: 15/15 as expected.

MecateBot r4 (2026-12-07) — Wikidata runner for reviewed journal plans (stage 1: create, complete, correct).

r4 = mecatebot_titulos.py r3-revision-titulos-2 (sha256 7da070c7…) + the order of buzón #4/#6 and Chi's decisions of
7 Dec 2026:
  1. BRAKE. A live run in item space needs --approved-scope <file>: a closed list of plan_id + sha256 of each plan
     (canonical JSON). Plans outside the list, or whose content changed, stop the run before login. The scope file's
     own sha256 goes into the log header and run_summary. --write-scope-draft builds the list for Chi to review.
     Every live run (sandbox too) must write under /Volumes/Fagoaga CIP/runs/ (never /tmp, /private/tmp or Black)
     and a run folder cannot be reused with a different scope. Before the first live edit the operator types the
     first 8 characters of the scope sha256.
  2. The run summary and edit_log.csv are written whatever happens (done, STOP file, uncertain response, error,
     Ctrl-C): try/finally.
  3. Fixed: the completion path crashed (KeyError) on plans with P1476, dates or quantities; qualifier items are now
     checked too.
  4. The Wikidata sandbox items never count as an existing journal (ISSN, ISSN-H, Crossref ID or title hits).
  5. Every ISSN of the plan (match_issns + search_issns, i.e. issns_enrichment too) is searched in P236, P7363 and
     P14237 with full pagination, and ALL QIDs found are recorded per ISSN and property (issn_hits), not only the
     first one.
  6. Language checks also on the completion path: P7363 needs a sourced P407 (in the plan or already on the item);
     a P407 in a plan must carry a reference; an added P856 needs its own P407 qualifier. Journal language and
     website language are checked separately.
  7. Titles: bilingual titles ("English - ไทย", "A / B", "A = B", two scripts) are split and every part is searched
     among journal items; a secondary search outside the journal types only reports (title_secondary). A search
     that fails, does not advance or exceeds the page cap is "search incomplete" -> review (error != absence).
  8. Network or API errors anywhere before an edit (target, linked items, searches) send the plan to review and the
     run goes on; nothing crashes silently.
  9. P8375 (Crossref journal ID) is used ONLY to discover candidates: plan field search_crossref_ids is looked up
     with haswbstatement:P8375 and every hit is recorded; a hit on another item sends the plan to review. A plan
     that tries to ADD P8375 is refused (CrossrefIDsBot of WebRunner95 adds it).
 10. Corrections go through this same runner (action "correct"): each correction names a statement GUID, the exact
     current value it expects and the replacement; if the live statement differs, the plan goes to review.
     Nothing is ever removed.
Other guards: P356 is never added at stage 1; P7363 is sent only with --allow-p7363 (trial batches; bulk only with
the ISSN International Centre's permission). Policy: https://www.wikidata.org/wiki/Wikidata:Bots
Operator: Romano1920. Python 3 standard library only.

Usage (Chi runs these in Terminal)
  python3 mecatebot_titulos_r4.py --plans P.jsonl --out /Volumes/Fagoaga\\ CIP/runs/X                 # dry run
  python3 mecatebot_titulos_r4.py --plans P.jsonl --out RUN --write-scope-draft RUN/scope_draft.csv  # list for Chi
  python3 mecatebot_titulos_r4.py --plans P.jsonl --out RUN --approved-scope scope.csv --live --allow-p7363
The bot password (Special:BotPasswords of MecateBot) is asked interactively and never stored.
"""
from __future__ import annotations
import argparse, csv, datetime, errno, getpass, hashlib, http.cookiejar, json, os, re, secrets, socket, time, unicodedata
import urllib.error, urllib.parse, urllib.request
from pathlib import Path

API = 'https://www.wikidata.org/w/api.php'
CHAT = 'MecateBot'
SCRIPT, VERSION = 'mecatebot_titulos_r4_6.py', 'r4.6'
SHA256 = hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()
UA = 'MecateBot/0.4 (https://www.wikidata.org/wiki/User:MecateBot; operator User:Romano1920) Python-urllib'
RUNS_ROOT = '/Volumes/Fagoaga CIP/runs'
FORBIDDEN_OUT = ('/tmp', '/private/tmp', '/var/folders', '/Volumes/Fagoaga Black')
JOURNAL_TYPES = {'Q5633421', 'Q737498', 'Q1002697', 'Q41298', 'Q2217301', 'Q1700470'}
SANDBOX_ITEMS = ['Q4115189', 'Q13406268', 'Q15397819']
SANDBOX = set(SANDBOX_ITEMS)
ISSN_PROPS = ('P236', 'P7363', 'P14237')
NEVER_ADD = {'P8375': 'P8375 is discovery only (CrossrefIDsBot adds it)', 'P356': 'P356 is not added at stage 1'}
SEARCH_PAGE, SEARCH_MAX_PAGES = 500, 10
JOURNAL_OR = '|'.join(f'P31={q}' for q in sorted(JOURNAL_TYPES | {'Q773668', 'Q73364223'}))


class SearchIncomplete(Exception):
    """A query that failed, did not advance or hit the page cap: the answer is unknown, never 'absent'."""


class LagStop(Exception):
    pass


def not_sent(err):
    """True when the request could not reach Wikidata at all (so nothing can have been written)."""
    reason = getattr(err, 'reason', err)
    if isinstance(reason, (socket.gaierror, ConnectionRefusedError)):
        return True
    return isinstance(reason, OSError) and getattr(reason, 'errno', None) in (
        errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN, errno.EHOSTDOWN)


class Api:
    def __init__(self, maxlag='5', assert_='user', bot_flag=False):
        self.cj = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cj))
        self.maxlag, self.assert_, self.bot_flag, self.token = maxlag, assert_, bot_flag, None
        self.max_lag_wait = 8 * 3600
        self.lag_poll = 60

    def call(self, params, post=False, timeout=60):
        params = {**params, 'format': 'json', 'formatversion': '2'}
        t_start, attempt = time.time(), 0
        while True:
            data = urllib.parse.urlencode(params).encode() if post else None
            url = API if post else API + '?' + urllib.parse.urlencode(params)
            req = urllib.request.Request(url, data=data, headers={'User-Agent': UA})
            try:
                with self.op.open(req, timeout=timeout) as r:
                    d = json.loads(r.read()); ra = r.headers.get('Retry-After')
            except urllib.error.URLError as e:
                if not not_sent(e):
                    raise
                attempt += 1
                waited = time.time() - t_start
                if waited > self.max_lag_wait:
                    raise LagStop(f'no connection to Wikidata for {waited / 3600:.1f} h ({e.reason}); '
                                  f'nothing sent for this request')
                wait = min(self.lag_poll, 5 * attempt)
                print(f'  no connection ({e.reason}) · nothing sent · waiting {wait}s (total {waited / 60:.0f} min)', flush=True)
                time.sleep(wait)
                continue
            if d.get('error', {}).get('code') != 'maxlag':
                return d
            attempt += 1
            waited = time.time() - t_start
            if waited > self.max_lag_wait:
                raise LagStop(f'Wikidata stayed lagged for {waited / 3600:.1f} h ({d["error"].get("info", "")}); '
                              f'nothing written for this request')
            wait = min(self.lag_poll, max(int(ra or 5), 5 * attempt))
            print(f'  lag: {d["error"].get("info", "")[:70]} · waiting {wait}s (total {waited / 60:.0f} min)', flush=True)
            time.sleep(wait)

    def login(self, user, password):
        t = self.call({'action': 'query', 'meta': 'tokens', 'type': 'login'})['query']['tokens']['logintoken']
        r = self.call({'action': 'login', 'lgname': user, 'lgpassword': password, 'lgtoken': t}, post=True)
        if r.get('login', {}).get('result') != 'Success': raise SystemExit(f'Login failed: {r.get("login")}')
        self.token = self.call({'action': 'query', 'meta': 'tokens'})['query']['tokens']['csrftoken']
        info = self.call({'action': 'query', 'meta': 'userinfo', 'uiprop': 'rights|groups'})['query']['userinfo']
        self.bot_flag = 'bot' in info.get('groups', [])
        return info

    def entities(self, ids):
        out = {}
        ids = list(dict.fromkeys(ids))
        for i in range(0, len(ids), 50):
            d = self.call({'action': 'wbgetentities', 'ids': '|'.join(ids[i:i + 50]),
                           'props': 'info|claims|labels|aliases', 'redirects': 'no'})
            if 'entities' not in d:
                raise SearchIncomplete(f'wbgetentities failed: {d.get("error")}')
            out.update(d['entities'])
        return out

    def search(self, query, limit=SEARCH_PAGE, max_pages=SEARCH_MAX_PAGES):
        """All hits of a CirrusSearch query, every page; raises SearchIncomplete instead of returning a partial list."""
        params = {'action': 'query', 'list': 'search', 'srsearch': query, 'srlimit': str(limit),
                  'srnamespace': '0', 'srinfo': '', 'srprop': ''}
        hits, cont = [], {}
        for _ in range(max_pages):
            try:
                data = self.call({**params, **cont})
            except (OSError, ValueError) as e:
                raise SearchIncomplete(f'{query}: {type(e).__name__}: {e}')
            res = data.get('query', {}).get('search')
            if data.get('error') or not isinstance(res, list):
                raise SearchIncomplete(f'{query}: {data.get("error", "missing results")}')
            hits.extend(row['title'] for row in res)
            nxt = data.get('continue')
            if not nxt:
                return list(dict.fromkeys(hits))
            if nxt == cont:
                raise SearchIncomplete(f'{query}: pagination did not advance')
            cont = nxt
        raise SearchIncomplete(f'{query}: more than {limit * max_pages} hits (page cap)')

    def revisions(self, revids):
        """revid -> item title, for revisions that exist."""
        out = {}
        revids = [str(r) for r in revids if r]
        for i in range(0, len(revids), 50):
            d = self.call({'action': 'query', 'revids': '|'.join(revids[i:i + 50]), 'prop': 'revisions', 'rvprop': 'ids'})
            for pg in d.get('query', {}).get('pages', []):
                for rv in pg.get('revisions', []):
                    out[str(rv['revid'])] = pg.get('title')
        return out

    def _write(self, p):
        p.update(token=self.token, maxlag=self.maxlag)
        p['assert'] = self.assert_
        if self.bot_flag: p['bot'] = '1'
        return self.call(p, post=True, timeout=120)

    def create(self, data, summary):
        return self._write({'action': 'wbeditentity', 'new': 'item', 'data': json.dumps(data, ensure_ascii=False),
                            'summary': summary})

    def edit(self, qid, data, baserevid, summary):
        return self._write({'action': 'wbeditentity', 'id': qid, 'data': json.dumps(data, ensure_ascii=False),
                            'baserevid': str(baserevid), 'summary': summary})


# ---------------------------------------------------------------- helpers on entities and claims
def dv_of(snak):
    v = (snak or {}).get('datavalue', {}).get('value')
    return v['id'] if isinstance(v, dict) and 'id' in v else v


def values(ent, prop):
    return [(c, dv_of(c.get('mainsnak'))) for c in ent.get('claims', {}).get(prop, [])]


def item_ids_in(claims):
    """Every item used as a value or as a qualifier value (bug 3: monolingual, time, quantity values have no id)."""
    out = set()
    for c in claims:
        snaks = [c.get('mainsnak', {})] + [q for qs in c.get('qualifiers', {}).values() for q in qs]
        for s in snaks:
            v = s.get('datavalue', {}).get('value')
            if isinstance(v, dict) and v.get('id'): out.add(v['id'])
    return sorted(out)


def same_ref(r1, r2):
    g = lambda r: {k: json.dumps([s.get('datavalue', {}).get('value') for s in v], sort_keys=True)
                   for k, v in r.get('snaks', {}).items() if k != 'P813'}
    return g(r1) == g(r2)


def recompute(ent, claims):
    """(claims to send, notes). Skips duplicates, adds missing references, never touches conflicts."""
    send, notes = [], []
    for c in claims:
        prop = c['mainsnak']['property']; val = dv_of(c['mainsnak'])
        existing = [x for x, v in values(ent, prop) if v == val]
        if not existing:
            if prop == 'P495' and values(ent, 'P495'):
                notes.append(f'{prop} conflict: item has another country, held'); continue
            if prop == 'P1476' and values(ent, 'P1476'):
                notes.append(f'P1476 held: item already has a title ({val})'); continue
            send.append(c); notes.append(f'add {prop}={val}'); continue
        ex = existing[0]
        if any(same_ref(r, c['references'][0]) for r in ex.get('references', [])):
            notes.append(f'{prop}={val} already present with our source'); continue
        upd = {'id': ex['id'], 'mainsnak': ex['mainsnak'], 'type': 'statement', 'rank': ex.get('rank', 'normal'),
               'references': ex.get('references', []) + c['references']}
        if ex.get('qualifiers'): upd['qualifiers'] = ex['qualifiers']; upd['qualifiers-order'] = ex.get('qualifiers-order', [])
        send.append(upd); notes.append(f'{prop}={val} exists: add our reference')
    return send, notes


def is_lang_snak(s):
    v = s.get('datavalue', {}).get('value')
    return s.get('property') == 'P407' and isinstance(v, dict) and v.get('entity-type') == 'item' and bool(v.get('id'))


def language_issue(new_claims, live_claims=()):
    """Journal language and website language, checked separately (create and complete)."""
    for c in new_claims:
        if c['mainsnak']['property'] == 'P407' and not c.get('id') and not c.get('references'):
            return 'journal language (P407) without a reference'
    sourced = [c for c in list(new_claims) + list(live_claims) if c.get('rank') != 'deprecated'
               and is_lang_snak(c['mainsnak']) and c.get('references')]
    if any(c['mainsnak']['property'] == 'P7363' and not c.get('id') for c in new_claims) and not sourced:
        return 'ISSN-L requires a sourced journal language (P407)'
    for c in new_claims:
        if c['mainsnak']['property'] == 'P856' and not c.get('id') and not any(
                is_lang_snak(s) for s in c.get('qualifiers', {}).get('P407', [])):
            return 'official website requires its own language qualifier (P407)'
    return None


def guard_props(claims, allow_p7363):
    for c in claims:
        prop = c['mainsnak']['property']
        if prop in NEVER_ADD and not c.get('id'):
            return NEVER_ADD[prop]
        if prop == 'P7363' and not c.get('id') and not allow_p7363:
            return 'P7363 not allowed in this run (use --allow-p7363 only for approved trial batches)'
    return None


# ---------------------------------------------------------------- searches
def issn_hits(api, issns, rec):
    """Every QID for every ISSN in P236/P7363/P14237 (sandbox kept apart). Returns {issn: {prop: [qids]}}."""
    found, sandbox = {}, {}
    for x in sorted(set(issns)):
        for prop in ISSN_PROPS:
            hits = api.search(f'haswbstatement:{prop}={x}')
            real = [q for q in hits if q not in SANDBOX]
            if real: found.setdefault(x, {})[prop] = real
            if len(real) != len(hits): sandbox.setdefault(x, {})[prop] = [q for q in hits if q in SANDBOX]
    rec['issn_hits'] = found
    if sandbox: rec['issn_hits_sandbox_ignored'] = sandbox
    return found


def crossref_hits(api, ids, rec):
    found = {}
    for cid in sorted({str(i) for i in ids if str(i).strip()}):
        real = [q for q in api.search(f'haswbstatement:P8375={cid}') if q not in SANDBOX]
        if real: found[cid] = real
    if ids: rec['crossref_id_hits'] = found
    return found


SPLIT_RE = re.compile(r'\s+[-–—/=|]\s+|\s*[=|]\s*')


def script_of(ch):
    if not ch.isalpha(): return None
    name = unicodedata.name(ch, '')
    for s in ('LATIN', 'CYRILLIC', 'GREEK', 'ARABIC', 'HEBREW', 'THAI', 'DEVANAGARI', 'BENGALI', 'TAMIL', 'HANGUL',
              'CJK', 'HIRAGANA', 'KATAKANA', 'GEORGIAN', 'ARMENIAN', 'ETHIOPIC', 'SINHALA', 'KHMER', 'LAO', 'MYANMAR'):
        if name.startswith(s) or f' {s} ' in name:
            return 'CJK' if s in ('CJK', 'HIRAGANA', 'KATAKANA') else s
    return 'OTHER'


def split_by_script(t):
    parts, cur, cur_s = [], '', None
    for ch in t:
        s = script_of(ch)
        if s and cur_s and s != cur_s and cur.strip():
            parts.append(cur); cur = ''
        if s: cur_s = s
        cur += ch
    parts.append(cur)
    return [p.strip(' -–—/=|:.,;') for p in parts if p.strip(' -–—/=|:.,;')]


def title_variants(titles):
    """Full titles plus the parts of bilingual titles (separators and script changes)."""
    out = []
    for t in titles:
        t = (t or '').replace('"', ' ').strip()
        if not t: continue
        out.append(t)
        for part in SPLIT_RE.split(t):
            out.append(part.strip())
            out.extend(split_by_script(part))
    return [t for t in dict.fromkeys(out) if len(t) >= 4]


def title_key(text):
    return re.sub(r'[\W_]+', ' ', unicodedata.normalize('NFKC', text).casefold()).strip()


def title_review(api, titles, known_qids=()):
    """Journal items found by title (each part of bilingual titles), with labels/aliases/P1476 and ISSN evidence."""
    variants = title_variants(titles)
    evidence = {q: [] for q in known_qids if q not in SANDBOX}
    for t in variants:
        for q in api.search(f'"{t}" haswbstatement:{JOURNAL_OR}'):
            if q not in SANDBOX: evidence.setdefault(q, []).append(t)
    keys = {title_key(t) for t in variants}
    reports = []
    if evidence:
        ents = api.entities(sorted(evidence))
        for q in sorted(evidence, key=lambda x: int(x[1:])):
            e = ents.get(q)
            if not e or 'missing' in e or e.get('id') != q:
                raise SearchIncomplete(f'cannot verify title candidate {q}')
            names = [('label', l, r['value']) for l, r in e.get('labels', {}).items()]
            names += [('alias', l, r['value']) for l, g in e.get('aliases', {}).items() for r in g]
            names += [('P1476', v.get('language'), v['text']) for _, v in values(e, 'P1476')
                      if isinstance(v, dict) and isinstance(v.get('text'), str)]
            reports.append({'qid': q, 'queries': evidence[q], 'prior_candidate': q in known_qids,
                            'exact_matches': [{'field': f, 'language': l, 'text': t} for f, l, t in names
                                              if title_key(t) in keys],
                            'identifiers': {p: sorted({v for _, v in values(e, p) if isinstance(v, str)})
                                            for p in ISSN_PROPS}})
    return variants, reports


def title_secondary(api, variants, already, rec):
    """Report only: items with the title outside the journal types (a mistyped journal item would hide here)."""
    out, problems = {}, []
    for t in variants:
        try:
            hits = api.search(f'"{t}"', limit=50, max_pages=1)
        except SearchIncomplete as e:
            problems.append(str(e)); continue
        for q in hits:
            if q not in SANDBOX and q not in already: out.setdefault(q, []).append(t)
    rec['title_secondary'] = out
    if problems: rec['title_secondary_incomplete'] = problems


def candidate_review(api, p, rec, own_qid=None):
    """Shared duplicate/candidate review for create and complete. Returns a problem string or None."""
    issns = set(p.get('search_issns') or []) | set(p.get('match_issns') or [])
    hits = issn_hits(api, issns, rec)
    others = sorted({q for per in hits.values() for qs in per.values() for q in qs if q != own_qid})
    problem = None
    if others:
        problem = f'ISSN on {",".join(others)} (P236/P7363/P14237)'
    hh = {}
    for h in p.get('search_issnh') or []:
        real = [q for q in api.search(f'haswbstatement:P14237={h}') if q not in SANDBOX and q != own_qid]
        if real: hh[h] = real
    if hh:
        rec['issnh_hits'] = hh
        problem = problem or f'ISSN-H on {",".join(sorted({q for v in hh.values() for q in v}))} (P14237)'
    cr = crossref_hits(api, p.get('search_crossref_ids') or [], rec)
    cr_other = sorted({q for qs in cr.values() for q in qs if q != own_qid})
    if cr_other:
        problem = problem or f'Crossref journal ID (P8375) on {",".join(cr_other)} (discovery)'
    return problem


def precreate_check(api, p, rec, allow_p7363):
    claims = p['data']['claims']
    issue = guard_props(claims, allow_p7363) or language_issue(claims)
    if issue: return issue
    problem = candidate_review(api, p, rec)
    variants, cands = title_review(api, p.get('search_titles') or [p.get('title') or ''], p.get('review_qids', []))
    rec['title_variants'] = variants
    if cands:
        planned = set(p.get('search_issns') or []) | set(p.get('match_issns') or [])
        for c in cands:
            found = set(c['identifiers']['P236']) | set(c['identifiers']['P7363'])
            c['matching_issns'] = sorted(planned & found); c['different_issns'] = sorted(found - planned)
        cands.sort(key=lambda r: (not r['matching_issns'], not r['exact_matches'], int(r['qid'][1:])))
        rec['title_review'] = cands
        problem = problem or f'title review: {len(cands)} candidate(s)'
    title_secondary(api, variants, {c['qid'] for c in cands}, rec)
    if problem: return problem
    linked = item_ids_in(claims)
    if linked:
        ve = api.entities(linked)
        bad = [v for v in linked if 'missing' in ve.get(v, {'missing': 1}) or ve[v].get('id') != v]
        if bad: return f'linked item missing/redirect: {bad}'
    return None


def reverse_issn_review(api, target, send):
    """Before adding an ISSN to an existing item: every QID that already carries it (sandbox excluded)."""
    ev = []
    for c in send:
        prop = c['mainsnak']['property']
        if prop not in ISSN_PROPS or c.get('id'): continue
        v = c['mainsnak']['datavalue']['value']
        for look in ISSN_PROPS:
            ev.append({'proposed_property': prop, 'value': v, 'lookup_property': look, 'target': target,
                       'hits': sorted(q for q in api.search(f'haswbstatement:{look}={v}') if q not in SANDBOX)})
    return ev


def norm_snak(s):
    return json.dumps({'p': s.get('property'), 't': s.get('snaktype', 'value'), 'v': s.get('datavalue', {}).get('value')},
                      sort_keys=True, ensure_ascii=False)


def norm_quals(q):
    return sorted(norm_snak(s) for ss in (q or {}).values() for s in ss)


# ---------------------------------------------------------------- scope (brake)
def plan_sha(p):
    return hashlib.sha256(json.dumps(p, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def read_scope(path):
    raw = path.read_bytes(); sha = hashlib.sha256(raw).hexdigest()
    text = raw.decode('utf-8')
    if path.suffix.lower() == '.json':
        rows = json.loads(text); rows = rows.get('plans', rows) if isinstance(rows, dict) else rows
    else:
        rows = list(csv.DictReader(text.splitlines()))
    scope = {}
    for r in rows:
        pid, s = (r.get('plan_id') or '').strip(), (r.get('sha256') or '').strip().lower()
        if not pid or not re.fullmatch(r'[0-9a-f]{64}', s):
            raise SystemExit(f'approved scope: bad row {r}')
        if pid in scope: raise SystemExit(f'approved scope: plan_id {pid} listed twice')
        scope[pid] = s
    if not scope: raise SystemExit('approved scope is empty')
    return scope, sha


def check_out(out, live):
    real = os.path.realpath(str(out))
    if any(real == f or real.startswith(f + '/') for f in FORBIDDEN_OUT):
        raise SystemExit(f'--out {real}: not allowed (no /tmp, /private/tmp or Black). Use {RUNS_ROOT}/<run>.')
    if live and not real.startswith(RUNS_ROOT + '/'):
        raise SystemExit(f'--out {real}: a live run must write under {RUNS_ROOT}/')
    return real


def write_scope_draft(path, plans):
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh); w.writerow(['plan_id', 'sha256', 'action', 'qid', 'journal_id', 'title', 'properties'])
        for p in plans:
            props = ' '.join(sorted({c['mainsnak']['property'] for c in p.get('data', {}).get('claims', [])}))
            w.writerow([p['plan_id'], plan_sha(p), p.get('action', 'complete'), p.get('qid') or '', p.get('journal_id') or '',
                        p.get('title') or '', props])


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--plans', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True, help=f'run folder under {RUNS_ROOT}/ (a file named STOP halts)')
    ap.add_argument('--live', action='store_true', help='actually edit (default: dry run)')
    ap.add_argument('--sandbox', action='store_true', help='send the edits to the Wikidata sandbox items instead')
    ap.add_argument('--approved-scope', type=Path, help='CSV/JSON plan_id,sha256 approved by Chi (required for --live)')
    ap.add_argument('--write-scope-draft', type=Path, help='write plan_id,sha256 list for review and exit')
    ap.add_argument('--allow-p7363', action='store_true', help='send P7363 (approved trial batches only)')
    ap.add_argument('--limit', type=int, default=25)
    ap.add_argument('--block-size', type=int, default=50)
    ap.add_argument('--max-errors', type=int, default=2, help='API errors per block before stopping')
    ap.add_argument('--max-review-share', type=float, default=0.30, help='share of a block going to review before stopping')
    ap.add_argument('--pause-between-blocks', type=float, default=30)
    ap.add_argument('--max-lag-wait', type=float, default=8, help='hours to wait while Wikidata reports maxlag')
    ap.add_argument('--lag-poll', type=int, default=60, help='maximum seconds between retries while Wikidata reports maxlag')
    ap.add_argument('--per-minute', type=float, default=10)
    ap.add_argument('--assert', dest='assert_', choices=['user', 'bot'], default='user')
    ap.add_argument('--user', default='MecateBot@mecate')
    a = ap.parse_args()

    out = Path(check_out(a.out, a.live))
    plans = [json.loads(l) for l in a.plans.open(encoding='utf-8') if l.strip()]
    for p in plans: p.setdefault('plan_id', p.get('qid'))
    ids = [p['plan_id'] for p in plans]
    if len(ids) != len(set(ids)): raise SystemExit('plans file has repeated plan_id')
    plans_sha = hashlib.sha256(a.plans.read_bytes()).hexdigest()
    if a.write_scope_draft:
        write_scope_draft(a.write_scope_draft, plans[:a.limit])
        print(f'scope draft: {a.write_scope_draft} ({min(len(plans), a.limit)} plans; plans file sha256 {plans_sha[:12]})')
        return

    scope, scope_sha = None, None
    if a.approved_scope:
        scope, scope_sha = read_scope(a.approved_scope)
    if a.live and not a.sandbox and scope is None:
        raise SystemExit('--live in item space needs --approved-scope (the list Chi approved).')
    if scope is not None:
        by_id = {p['plan_id']: p for p in plans}
        missing = [pid for pid in scope if pid not in by_id]
        changed = [pid for pid, s in scope.items() if pid in by_id and plan_sha(by_id[pid]) != s]
        if missing or changed:
            raise SystemExit(f'approved scope does not match the plans: missing {missing[:5]} changed {changed[:5]}')
        plans = [p for p in plans if p['plan_id'] in scope]

    out.mkdir(parents=True, exist_ok=True)
    logf = out / 'edit_log.jsonl'
    done = set()
    if logf.exists():
        for line in logf.open(encoding='utf-8'):
            x = json.loads(line)
            if x.get('type') == 'header' and a.live and x.get('live') and x.get('scope_sha256') != scope_sha:
                raise SystemExit('this run folder already holds a live run with another scope: use a new folder')
            if x.get('result') in ('edited', 'created', 'corrected'): done.add(x['plan_qid'])
    todo = [p for p in plans if p['plan_id'] not in done]
    if scope is None: todo = todo[:a.limit]

    start_utc = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()); t0 = time.time()
    header = f'CIP/CJ7 · chat: {CHAT} · {SCRIPT} {VERSION} (sha256 {SHA256[:12]}) · salida: {out} · inicio {start_utc}'
    print(header, flush=True)
    n_prev = len(done & {p['plan_id'] for p in plans}); total = n_prev + len(todo)
    st = {'k': 0, 'n_edit': 0, 'status': 'started', 'counts': {}}

    def progress(k):
        el = time.time() - t0; eta = el / k * (len(todo) - k) if k else 0
        end_local = datetime.datetime.now() + datetime.timedelta(seconds=eta)
        print(f'[{100 * (n_prev + k) / max(total, 1):5.1f} %] {n_prev + k}/{total} plans · {el / 60:.1f} min · '
              f'ETA {eta / 60:.1f} min (≈ {end_local:%Y-%m-%d %H:%M} local)', flush=True)

    api = Api(assert_=a.assert_)
    api.max_lag_wait = a.max_lag_wait * 3600
    api.lag_poll = max(10, a.lag_poll)
    if a.live:
        print(f'LIVE{" (sandbox)" if a.sandbox else ""}: {len(todo)} plans' +
              (f' · approved scope {a.approved_scope} sha256 {scope_sha}' if scope else ''))
        if scope:
            typed = input('Type the first 8 characters of the scope sha256 to continue: ').strip().lower()
            if typed != scope_sha[:8]: raise SystemExit('scope not confirmed; nothing done')
        pw = getpass.getpass(f'Bot password for {a.user}: ')
        info = api.login(a.user, pw)
        print(f"Logged in as {info.get('name')} (groups: {', '.join(info.get('groups', []))}; bot flag: {api.bot_flag})")
        if a.assert_ == 'bot' and not api.bot_flag: raise SystemExit('--assert bot but the account has no bot flag yet')
    gap = 60.0 / a.per_minute; last = [0.0]
    print(f"{'LIVE' if a.live else 'DRY RUN'}{' (sandbox)' if a.sandbox else ''}: {len(todo)} plans, <= {a.per_minute}/min")

    blk = {'n': 0}

    def log(rec):
        st['counts'][rec['result']] = st['counts'].get(rec['result'], 0) + 1
        if blk.get('id'):
            rec['block'] = blk['n']; rec['editgroup_id'] = blk['id']
            blk['counts'][rec['result']] = blk['counts'].get(rec['result'], 0) + 1
            blk['recs'].append(rec)
        logh.write(json.dumps(rec, ensure_ascii=False) + '\n'); logh.flush(); os.fsync(logh.fileno())

    def pace():
        w = gap - (time.time() - last[0])
        if w > 0: time.sleep(w)

    def write_edit(rec, fn, label):
        """One write call; uncertain response stops the run (never repeated blindly)."""
        pace()
        try:
            r = fn()
        except LagStop as e:
            rec.update(result='not_written_lag', reason=str(e)); log(rec)
            raise SystemExit(f'Wikidata lag too long; {label} was NOT written (maxlag refusal). Rerun the same command later.')
        except Exception as e:
            rec.update(result='uncertain', reason=f'{type(e).__name__}: {e}'); log(rec)
            raise SystemExit(f'Uncertain response for {label}; stopped. Check Wikidata before rerunning.')
        last[0] = time.time()
        if 'error' in r:
            rec.update(result='error', reason=r['error']); log(rec)
            print(f'{st["k"]:>4} {label} ERROR {r["error"].get("code")}: {r["error"].get("info", "")[:100]}')
            if r['error'].get('code') in ('editconflict', 'assertuserfailed', 'assertbotfailed', 'badtoken'):
                raise SystemExit('stopped')
            names = {m_.get('name', '') for m_ in r['error'].get('messages', []) if isinstance(m_, dict)}
            if 'captcha' in r['error'] or any('captcha' in n_ for n_ in names):
                raise SystemExit(f'CAPTCHA required for {label}: nothing written; stopped (the bot never solves '
                                 f'or bypasses a CAPTCHA). Check the edit content or the account rights.')
            if blk.get('counts', {}).get('error', 0) > a.max_errors:
                raise SystemExit(f'block {blk["n"]}: more than {a.max_errors} API errors; stopped')
            return None
        return r

    logh = logf.open('a', encoding='utf-8')
    try:
        log_header = {'type': 'header', 'chat': CHAT, 'script': SCRIPT, 'version': VERSION, 'sha256': SHA256,
                      'utc': start_utc, 'live': a.live, 'sandbox': a.sandbox, 'plans_file': str(a.plans),
                      'plans_sha256': plans_sha, 'approved_scope': str(a.approved_scope or ''), 'scope_sha256': scope_sha,
                      'allow_p7363': a.allow_p7363, 'n_plans': len(todo), 'header': header}
        logh.write(json.dumps(log_header, ensure_ascii=False) + '\n'); logh.flush()
        def open_block(first_k):
            blk.update(n=blk['n'] + 1, id=secrets.token_hex(5), first=todo[first_k - 1]['plan_id'], recs=[],
                       counts={}, start=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
            print(f'--- block {blk["n"]} · EditGroups https://editgroups.toolforge.org/b/CB/{blk["id"]}/', flush=True)

        def close_block(last_k):
            done_recs = [r for r in blk['recs'] if r.get('revid')]
            bad = []
            if a.live and done_recs:
                try:
                    seen = api.revisions([r['revid'] for r in done_recs])
                except (OSError, ValueError, LagStop) as e:
                    seen = None; bad.append(f'revision check failed: {e}')
                if seen is not None:
                    for r in done_recs:
                        if seen.get(str(r['revid'])) != r.get('target'):
                            bad.append(f'{r["plan_qid"]}: revision {r["revid"]} not found on {r.get("target")}')
            info = {'block': blk['n'], 'editgroup_id': blk['id'],
                    'editgroup_url': f'https://editgroups.toolforge.org/b/CB/{blk["id"]}/',
                    'first_plan': blk['first'], 'last_plan': todo[last_k - 1]['plan_id'], 'plans': len(blk['recs']),
                    'results': blk['counts'], 'start_utc': blk['start'],
                    'end_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'revision_check_problems': bad,
                    'live': a.live}
            json.dump(info, (out / f'block_{blk["n"]:03d}_summary.json').open('w', encoding='utf-8'), indent=1, ensure_ascii=False)
            new = not (out / 'blocks.csv').exists()
            with (out / 'blocks.csv').open('a', newline='', encoding='utf-8') as fh:
                w = csv.writer(fh)
                if new: w.writerow(['block', 'editgroup_url', 'first_plan', 'last_plan', 'plans', 'edits', 'review', 'errors', 'revision_check'])
                w.writerow([blk['n'], info['editgroup_url'], info['first_plan'], info['last_plan'], info['plans'],
                            sum(v for k_, v in blk['counts'].items() if k_ in ('created', 'edited', 'corrected')),
                            blk['counts'].get('review', 0), blk['counts'].get('error', 0), 'OK' if not bad else 'PROBLEM'])
            print(f'--- block {blk["n"]} closed: {blk["counts"]} · revision check {"OK" if not bad else "PROBLEM"}', flush=True)
            if bad:
                raise SystemExit(f'block {blk["n"]}: revision check failed ({bad[:3]}); stopped')
            n = max(len(blk['recs']), 1)
            if blk['counts'].get('error', 0) > a.max_errors:
                raise SystemExit(f'block {blk["n"]}: {blk["counts"]["error"]} API errors; stopped')
            if a.live and len(blk['recs']) >= 10 and blk['counts'].get('review', 0) / n > a.max_review_share:
                raise SystemExit(f'block {blk["n"]}: {blk["counts"]["review"]}/{n} plans to review (> {a.max_review_share:.0%}); stopped to check')

        for k, p in enumerate(todo, 1):
            if (k - 1) % a.block_size == 0:
                if k > 1:
                    close_block(k - 1)
                    if a.live and a.pause_between_blocks: time.sleep(a.pause_between_blocks)
                open_block(k)
            st['k'] = k - 1
            if k > 1: progress(k - 1)
            if (out / 'STOP').exists():
                print('STOP file found: halting.'); st['status'] = 'stopped (STOP file)'; break
            act = p.get('action', 'complete')
            rec = {'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'plan_qid': p['plan_id'],
                   'plan_sha256': plan_sha(p), 'journal_id': p.get('journal_id'), 'title': p.get('title'),
                   'live': a.live, 'sandbox': a.sandbox, 'action': act,
                   'percent': round(100 * (n_prev + k) / max(total, 1), 1)}

            def review(reason):
                rec.update(result='review', reason=reason); log(rec)
                print(f'{k:>4} {p["plan_id"]} REVIEW: {reason}')

            if act == 'create':
                try:
                    problem = precreate_check(api, p, rec, a.allow_p7363)
                except (SearchIncomplete, OSError, ValueError, KeyError, LagStop) as e:
                    review(f'search incomplete: {type(e).__name__}: {e}'); continue
                if problem: review(problem); continue
                props = sorted({c['mainsnak']['property'] for c in p['data']['claims']})
                note = p.get('summary_note') or 'source: CIP Journal Register v1.0 doi:10.7910/DVN/ZMUEQL'
                summary = (f'MecateBot stage 1 (journals): new journal item; {", ".join(props)} with source references; '
                           f'{note}' + (f' [sandbox test for {p["plan_id"]}]' if a.sandbox else '')
                           + f' ([[:toollabs:editgroups/b/CB/{blk["id"]}|details]])')
                rec.update(payload=p['data'], summary=summary)
                if not a.live:
                    rec['result'] = 'dry_run'; log(rec)
                    print(f'{k:>4} {p["plan_id"]} would create "{(p.get("title") or "")[:60]}" ({", ".join(props)})'); continue
                if a.sandbox:
                    target = SANDBOX_ITEMS[(k - 1) % len(SANDBOX_ITEMS)]
                    try:
                        base = api.entities([target]).get(target, {}).get('lastrevid')
                    except (SearchIncomplete, OSError, ValueError) as e:
                        review(f'sandbox read failed: {e}'); continue
                    r = write_edit(rec, lambda: api.edit(target, p['data'], base, summary), p['plan_id'])
                else:
                    r = write_edit(rec, lambda: api.create(p['data'], summary), p['plan_id'])
                if r is None: continue
                new = r.get('entity', {}).get('id'); rev = r.get('entity', {}).get('lastrevid')
                rec.update(result='edited' if a.sandbox else 'created', target=new, revid=rev); log(rec)
                st['n_edit'] += 1
                print(f'{k:>4} {p["plan_id"]} {"sandbox edited" if a.sandbox else "created"} {new} rev {rev}')
                continue

            # complete / correct: an existing item
            target = SANDBOX_ITEMS[(k - 1) % len(SANDBOX_ITEMS)] if a.sandbox else p.get('qid')
            if not target or not re.fullmatch(r'Q\d+', str(target)):
                review('plan has no target QID'); continue
            if not a.sandbox and target in SANDBOX:
                review('target is a sandbox item'); continue
            claims = p.get('data', {}).get('claims', [])
            issue = guard_props(claims, a.allow_p7363)
            if issue: review(issue); continue
            try:
                ent = api.entities([target]).get(target, {})
                problem = None
                if not ent or 'missing' in ent: problem = 'target missing/deleted'
                elif ent.get('id') != target: problem = f'target redirects to {ent.get("id")}'
                elif not a.sandbox:
                    if not ({v for _, v in values(ent, 'P31')} & JOURNAL_TYPES): problem = 'target is not a journal (P31)'
                    elif p.get('match_issns') and not (set(p['match_issns']) & {v for pr in ('P236', 'P7363')
                                                                                 for _, v in values(ent, pr)}):
                        problem = 'target no longer carries the matched ISSN (P236/P7363)'
                linked = item_ids_in(claims + [r_ for c in p.get('corrections', []) for r_ in [c.get('replace', {})] if r_.get('mainsnak')])
                if not problem and linked:
                    ve = api.entities(linked)
                    bad = [v for v in linked if 'missing' in ve.get(v, {'missing': 1}) or ve[v].get('id') != v]
                    if bad: problem = f'linked item missing/redirect: {bad}'
                if not problem and not a.sandbox:
                    problem = candidate_review(api, p, rec, own_qid=target)
            except (SearchIncomplete, OSError, ValueError, KeyError, LagStop) as e:
                review(f'search incomplete: {type(e).__name__}: {e}'); continue
            if problem: review(problem); continue
            live_claims = [c for cs in ent.get('claims', {}).values() for c in cs] if not a.sandbox else []
            send, notes = recompute(ent if not a.sandbox else {'claims': {}}, claims)

            if act == 'correct':
                by_id = {c.get('id'): c for c in live_claims}
                fixes, bad = [], None
                for cor in p.get('corrections', []):
                    cur = by_id.get(cor.get('statement_id'))
                    exp = cor.get('expect', {})
                    if cur is None: bad = f'statement {cor.get("statement_id")} not on the item'; break
                    if norm_snak(cur['mainsnak']) != norm_snak(exp.get('mainsnak', {})) or \
                            norm_quals(cur.get('qualifiers')) != norm_quals(exp.get('qualifiers')):
                        bad = f'statement {cor["statement_id"]} changed since the plan was made'; break
                    rep = cor.get('replace', {})
                    if rep.get('mainsnak', cur['mainsnak'])['property'] != cur['mainsnak']['property']:
                        bad = 'a correction cannot change the property'; break
                    new_st = {**cur, **{k_: v_ for k_, v_ in rep.items() if k_ in ('mainsnak', 'qualifiers', 'qualifiers-order',
                                                                                    'references', 'rank')}}
                    new_st['id'] = cur['id']
                    fixes.append(new_st); notes.append(f'correct {cur["mainsnak"]["property"]} {cur["id"]}')
                if bad: review(bad); continue
                if not fixes: review('correction plan without corrections'); continue
                send = fixes + send
            issue = language_issue(send, live_claims)
            if issue: review(issue); continue
            rec['notes'] = notes
            if not send:
                rec.update(result='nothing_to_do'); log(rec)
                print(f'{k:>4} {target} nothing to do ({"; ".join(notes)})'); continue
            if not a.sandbox:
                try:
                    ev = reverse_issn_review(api, target, send)
                except (SearchIncomplete, OSError, ValueError, LagStop) as e:
                    review(f'ISSN reverse lookup incomplete: {e}'); continue
                if ev: rec['issn_reverse_lookup'] = ev
                conflicts = sorted({q for row in ev for q in row['hits'] if q != target})
                if conflicts: review(f'ISSN also recorded on {", ".join(conflicts)}'); continue
            props = sorted({c['mainsnak']['property'] for c in send})
            note = p.get('summary_note') or (f'source: CIP Journal Register v1.0 doi:10.7910/DVN/ZMUEQL, journal_id {p.get("journal_id")}'
                                             if p.get('journal_id') else 'source: CIP Journal Register v1.0 doi:10.7910/DVN/ZMUEQL')
            what = (f'correction of an earlier MecateBot edit ({p.get("reason", "see log")}); ' if act == 'correct' else '')
            summary = (f'MecateBot stage 1 (journals): {what}{", ".join(props)} with source references; {note}'
                       f'{" [sandbox test for " + str(p.get("qid") or p["plan_id"]) + "]" if a.sandbox else ""}'
                       f' ([[:toollabs:editgroups/b/CB/{blk["id"]}|details]])')
            rec.update(target=target, payload={'claims': send}, summary=summary, baserevid=ent.get('lastrevid'))
            if not a.live:
                rec['result'] = 'dry_run'; log(rec)
                print(f'{k:>4} {p["plan_id"]} would {"correct" if act == "correct" else "edit"} {target}: {"; ".join(notes)}'); continue
            r = write_edit(rec, lambda: api.edit(target, {'claims': send}, ent.get('lastrevid'), summary), target)
            if r is None: continue
            rec.update(result='corrected' if act == 'correct' else 'edited', revid=r.get('entity', {}).get('lastrevid')); log(rec)
            st['n_edit'] += 1; print(f'{k:>4} {target} {rec["result"]} rev {rec["revid"]}: {"; ".join(notes)}')
        else:
            st['k'] = len(todo)
            if todo: close_block(len(todo))
            st['status'] = 'done'
        if todo: progress(st['k'])
    except KeyboardInterrupt:
        st['status'] = 'stopped (Ctrl-C)'; print('\nstopped by the operator')
    except SystemExit as e:
        st['status'] = f'halted: {e}'; print(e); raise
    except Exception as e:
        st['status'] = f'crashed: {type(e).__name__}: {e}'; raise
    finally:
        logh.close()
        json.dump({'chat': CHAT, 'script': SCRIPT, 'version': VERSION, 'sha256': SHA256, 'start_utc': start_utc,
                   'end_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                   'percent_done': round(100 * (n_prev + st['k']) / max(total, 1), 1), 'status': st['status'],
                   'plans_file': str(a.plans), 'plans_sha256': plans_sha, 'approved_scope': str(a.approved_scope or ''),
                   'scope_sha256': scope_sha, 'live': a.live, 'sandbox': a.sandbox, 'allow_p7363': a.allow_p7363,
                   'plans_done_before': n_prev, 'plans_this_run': st['k'], 'edits_this_run': st['n_edit'],
                   'results_this_run': st['counts']},
                  (out / 'run_summary.json').open('w', encoding='utf-8'), indent=1, ensure_ascii=False)
        rows = [x for x in (json.loads(l) for l in logf.open(encoding='utf-8')) if x.get('type') != 'header']
        with (out / 'edit_log.csv').open('w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh)
            w.writerow(['utc', 'plan_qid', 'plan_sha256', 'action', 'target', 'journal_id', 'title', 'result', 'revid', 'reason', 'notes'])
            for x in rows:
                w.writerow([x.get('utc'), x.get('plan_qid'), x.get('plan_sha256', ''), x.get('action', ''), x.get('target', ''),
                            x.get('journal_id'), x.get('title'), x.get('result'), x.get('revid', ''),
                            x.get('reason', '') if isinstance(x.get('reason', ''), str) else json.dumps(x['reason']),
                            '; '.join(x.get('notes', []))])
        print(f'{st["status"]}: {st["n_edit"]} edits this run; log: {logf}')


if __name__ == '__main__':
    main()
