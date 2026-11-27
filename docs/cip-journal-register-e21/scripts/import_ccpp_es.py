#!/usr/bin/env python3
"""CJ7: Spanish union catalogue of serials (CCPP, ccpp.xlsx, sheet fondos_ccpp) -> --extra CSVs. No network.

ccpp.xlsx has one row per (bibliographic record x holding library): IDBIB004, BIBISSN022, BIBTIT245, BIBPUB260,
LOCID852, LOCBIB852, FONDOS866. Rows are grouped by IDBIB004 (one CCPP record = one journal record).

Two outputs, never admitting a journal by themselves:

1. <enrich-out>/extra_ccpp_es.csv  (scope_basis enrichment_only; split per discipline with split_enrichment.py
   --routes ccpp-es). One row per record with >= 1 checksum-valid, non-99xx ISSN. Attaches to the journal that already
   holds that ISSN. status = "ccpp_es libraries=N; place=...; holdings=YYYY-YYYY; idbib=...".
   Country: CCPP gives the place of publication only as free text (260$a, e.g. "Granada", "Helsinki"). A place is
   decoded to a country by votes, like ERIH PLUS land_id: records whose ISSN belongs to a journal already ANCHORED
   in the current map (--journals = crossref_coverage_map journals.csv.gz) vote place -> country. A place is
   "confirmed" with >= --min-votes records and >= --min-agree sharing one country; its rows get basis
   ccpp_place_of_publication. Unconfirmed places get no country (raw place kept in status). Decoding table written
   for audit (ccpp_place_votes.csv).

2. <review-out>/<discipline>/extra_ccpp_es_review.csv  (scope_basis ccpp_es_title_scope_review -> the builder makes
   them scope_review_candidate, never in_universe). Records that are NOT already in that discipline's universe
   (no ISSN of the record occurs in <prefix>-<disc>/universe_clusters.csv) and whose title matches the discipline's
   profile keywords (accent-insensitive; profile 'exclude' respected). Includes records with only a 99xx placeholder
   ISSN or no ISSN: these are the Spanish-held serials invisible to ISSN joins. 99xx placeholders are written in the
   issn column, where the builder keeps them as placeholder_issns (never a join key). record_id = IDBIB004 gives each
   record its own cluster.

Holdings years (866) are what libraries hold, not publication dates: they are kept in status, never as start/end year.
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, json, re, sys, time, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from harvest_group1_routes import read_table  # noqa: E402

FIELDS = ['source', 'record_id', 'title', 'issn', 'country', 'country_basis', 'publisher', 'start_year', 'end_year',
          'status', 'scope_basis']
RXH = re.compile(r'\d{4}-\d{3}[\dX]')
YEAR = re.compile(r'(?<!\d)(1[5-9]\d\d|20[0-2]\d)(?!\d)')
csv.field_size_limit(sys.maxsize)


def issn_class(s):
    d = re.sub(r'[^0-9Xx]', '', s or '').upper()
    if not d: return 'blank', ''
    if len(d) != 8: return 'invalid', s
    f = d[:4] + '-' + d[4:]
    tot = sum((8 - i) * (10 if c == 'X' else int(c)) for i, c in enumerate(d))
    if tot % 11: return 'invalid', f
    return ('placeholder' if d.startswith('99') else 'real'), f


def fold(s):
    s = unicodedata.normalize('NFKD', s or '')
    return ''.join(c for c in s if not unicodedata.combining(c)).casefold()


def sub(raw, code):
    m = re.search(r'\|' + code + r'([^|]*)', raw or '')
    return m.group(1).strip() if m else ''


def norm_place(p):
    p = re.sub(r'\[(etc\.?|et al\.?)\]|\betc\.?', ' ', p or '', flags=re.I)
    p = re.sub(r'[\[\]?]', ' ', p)
    p = re.sub(r'\s+', ' ', p).strip(' .,:;/')
    k = fold(p)
    if not k or re.fullmatch(r's\.?\s*l\.?|sin lugar|lugar de publicacion no identificado|n\.?\s*p\.?', k): return '', ''
    return p, k


def clean_title(t):
    t = (t or '').split(' /')[0]
    return re.sub(r'\s*:\s*', ': ', t).strip(' .:/;')


def load_records(xlsx: Path):
    recs = {}
    n_rows = 0
    cls = Counter()
    for r in read_table(xlsx, 1):
        n_rows += 1
        rid = (r.get('IDBIB004') or '').strip()
        if not rid: continue
        c, f = issn_class(r.get('BIBISSN022', ''))
        cls[c] += 1
        x = recs.get(rid)
        if x is None:
            pub = r.get('BIBPUB260', '')
            x = recs[rid] = {'id': rid, 'title': clean_title(r.get('BIBTIT245', '')), 'title_full': r.get('BIBTIT245', ''),
                             'place': sub(pub, 'a'), 'publisher': sub(pub, 'b'), 'real': set(), 'placeholder': set(),
                             'libs': set(), 'years': []}
        if c == 'real': x['real'].add(f)
        elif c == 'placeholder': x['placeholder'].add(f)
        if r.get('LOCID852'): x['libs'].add(r['LOCID852'].strip())
        x['years'] += [int(y) for y in YEAR.findall(r.get('FONDOS866', '') or '')]
    return recs, n_rows, cls


def status(x, place):
    ys = x['years']
    h = f'{min(ys)}-{max(ys)}' if ys else ''
    s = f'ccpp_es libraries={len(x["libs"])}; place={place}; holdings={h}; idbib={x["id"]}'
    if x['placeholder']: s += '; ccpp_placeholder_issn=' + ','.join(sorted(x['placeholder']))
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--xlsx', type=Path, required=True)
    ap.add_argument('--journals', type=Path, required=True, help='crossref_coverage_map journals.csv.gz of the current map')
    ap.add_argument('--prefix', required=True, help='universe prefix, e.g. $D/universe-20261101-e5')
    ap.add_argument('--profiles', type=Path, default=BASE / 'discipline_profiles.json')
    ap.add_argument('--enrich-out', type=Path, required=True)
    ap.add_argument('--review-out', type=Path, required=True)
    ap.add_argument('--min-votes', type=int, default=5)
    ap.add_argument('--min-agree', type=float, default=0.9)
    a = ap.parse_args()
    for o in (a.enrich_out, a.review_out):
        if o.exists(): sys.exit(f'Output exists; choose a new path: {o}')
    t0 = time.time()
    recs, n_rows, cls = load_records(a.xlsx)
    print(f'{n_rows} holding rows -> {len(recs)} records ({time.time() - t0:.0f}s)', file=sys.stderr)

    # anchored ISSN -> country code from the current map
    anch = {}
    with gzip.open(a.journals, 'rt', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh):
            if r['country_status'] == 'anchored' and r['country_code']:
                for s in r['issns'].split(';'):
                    if s: anch[s] = r['country_code']
    votes = defaultdict(Counter); label = {}
    for x in recs.values():
        p, k = norm_place(x['place'])
        if not k: continue
        label.setdefault(k, Counter())[p] += 1
        cs = {anch[s] for s in x['real'] if s in anch}
        if len(cs) == 1: votes[k][cs.pop()] += 1
    decoded = {}
    a.enrich_out.mkdir(parents=True)
    with (a.enrich_out / 'ccpp_place_votes.csv').open('w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh); w.writerow(['place_key', 'place_label', 'records', 'votes', 'top_country', 'top_votes', 'agreement', 'confirmed', 'all_votes'])
        n_rec = Counter(k for x in recs.values() for k in [norm_place(x['place'])[1]] if k)
        for k in sorted(n_rec, key=lambda k: -n_rec[k]):
            v = votes.get(k, Counter()); tot = sum(v.values())
            top, tv = (v.most_common(1)[0] if v else ('', 0))
            ok = tot >= a.min_votes and tv / tot >= a.min_agree if tot else False
            if ok: decoded[k] = top
            w.writerow([k, label[k].most_common(1)[0][0], n_rec[k], tot, top, tv, round(tv / tot, 3) if tot else '', int(ok),
                        ' '.join(f'{c}:{n}' for c, n in v.most_common(6))])

    # 1. enrichment rows
    rows = []; agree = Counter()
    for x in recs.values():
        if not x['real']: continue
        p, k = norm_place(x['place'])
        cc = decoded.get(k, '')
        cs = {anch[s] for s in x['real'] if s in anch}
        if cc and cs: agree['agree' if cc in cs else 'disagree'] += 1
        rows.append({'source': 'ccpp_es', 'record_id': x['id'], 'title': x['title'], 'issn': ';'.join(sorted(x['real'])),
                     'country': cc.replace('HIST:', ''), 'country_basis': 'ccpp_place_of_publication' if cc else '',
                     'publisher': x['publisher'], 'start_year': '', 'end_year': '', 'status': status(x, p),
                     'scope_basis': 'enrichment_only'})
    with (a.enrich_out / 'extra_ccpp_es.csv').open('w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)

    # 2. per-discipline title review rows
    prof = json.loads(a.profiles.read_text(encoding='utf-8'))['disciplines']
    folded = {rid: fold(x['title_full']) for rid, x in recs.items()}
    rev_summary = {}; missing = []
    for disc, v in prof.items():
        f = Path(f'{a.prefix}-{disc}') / 'universe_clusters.csv'
        if not f.is_file(): missing.append(disc); continue
        have = set()
        with f.open(encoding='utf-8-sig', newline='') as fh:
            for r in csv.DictReader(fh):
                if r.get('universe_status') == 'in_universe_candidate':   # only journals already IN the universe; scope_review clusters (incl. this source's own earlier review rows) stay candidates
                    have.update(RXH.findall((r.get('issns') or '').upper()))
        kw = re.compile(v['keywords'], re.I) if v.get('keywords') else None
        ex = re.compile(v['exclude'], re.I) if v.get('exclude') else None
        rk = re.compile(v['review_keywords'], re.I) if v.get('review_keywords') else None
        out = []; c = Counter()
        for rid, x in recs.items():
            t = folded[rid]
            hit = (kw and kw.search(t)) or (rk and rk.search(t))
            if not hit or (ex and ex.search(t)): continue
            if x['real'] & have: c['already_in_universe'] += 1; continue
            p, k = norm_place(x['place']); cc = decoded.get(k, '')
            c['real_issn' if x['real'] else 'placeholder_only' if x['placeholder'] else 'no_issn'] += 1
            out.append({'source': 'ccpp_es', 'record_id': rid, 'title': x['title'],
                        'issn': ';'.join(sorted(x['real'] | x['placeholder'])),
                        'country': cc.replace('HIST:', ''), 'country_basis': 'ccpp_place_of_publication' if cc else '',
                        'publisher': x['publisher'], 'start_year': '', 'end_year': '',
                        'status': status(x, p) + f'; title_match={hit.group(0)}', 'scope_basis': 'ccpp_es_title_scope_review'})
        o = a.review_out / disc; o.mkdir(parents=True)
        with (o / 'extra_ccpp_es_review.csv').open('w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(out)
        rev_summary[disc] = {'review_rows': len(out), **c}

    conf = [k for k in decoded]
    summary = {'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
               'xlsx': str(a.xlsx), 'xlsx_sha256': hashlib.sha256(a.xlsx.read_bytes()).hexdigest(),
               'journals': str(a.journals), 'universe_prefix': a.prefix,
               'holding_rows': n_rows, 'records': len(recs), 'issn_class_holding_rows': dict(cls),
               'records_with_real_issn': sum(bool(x['real']) for x in recs.values()),
               'records_placeholder_only': sum(bool(x['placeholder']) and not x['real'] for x in recs.values()),
               'records_no_issn': sum(not x['real'] and not x['placeholder'] for x in recs.values()),
               'places_distinct': len(label), 'places_confirmed': len(conf),
               'records_in_confirmed_places': sum(1 for x in recs.values() if norm_place(x['place'])[1] in decoded),
               'place_rule': f'>= {a.min_votes} anchored records and >= {a.min_agree:.0%} agreement',
               'decoded_vs_anchored_records': dict(agree),
               'enrichment_rows': len(rows), 'enrichment_rows_with_country': sum(bool(r['country']) for r in rows),
               'review_by_discipline': rev_summary, 'disciplines_missing_universe': missing,
               'network_requests': 0, 'automatic_merges': 0}
    for o in (a.enrich_out, a.review_out):
        (o / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'review_by_discipline'}, indent=1, ensure_ascii=False))
    print(json.dumps({'review_rows_total': sum(v['review_rows'] for v in rev_summary.values()),
                      'top': sorted(((v['review_rows'], d) for d, v in rev_summary.items()), reverse=True)[:12]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
