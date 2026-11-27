#!/usr/bin/env python3
"""CJ7: PKP OJS Beacon (Harvard Dataverse doi:10.7910/DVN/OCZNVY, file beacon.tab) -> --extra CSVs. No network.

beacon.tab: one row per OJS journal context (context_name, issn [several separated by a literal "\\n"], oai_url,
country, region, total_record_count, record_count_2025, earliest_datestamp, set_spec, first_beacon, last_beacon...).
Rows whose columns are shifted (application != "ojs", broken quoting upstream) are skipped and counted.

Country: PKP's country for the installation. It is checked against journals already ANCHORED in the current map
(--journals): overall and per country label. Labels with >= --min-votes votes and < --min-agree agreement are demoted
to hint (basis pkp_beacon_country_low_agreement); the rest get basis pkp_beacon_country (add it to ACCEPT in
build_all_disciplines.sh only after reading the agreement table). Region labels ("East Asia & Pacific") and NA give
no country.

Outputs, never admitting a journal by themselves (same design as import_ccpp_es.py / import_bne_seriadas.py):
1. <enrich-out>/extra_pkp_beacon.csv  scope_basis enrichment_only, rows with >= 1 checksum-valid ISSN. Split per
   discipline with split_enrichment.py --routes pkp-beacon.
2. <review-out>/<discipline>/extra_pkp_beacon_review.csv  scope_basis pkp_beacon_title_scope_review: OJS journals not
   in that discipline's universe whose title matches the discipline's profile keywords. Includes rows without ISSN.
status keeps: OAI base + setSpec, records total / 2025 (activity), earliest OAI datestamp, first/last beacon.
earliest_datestamp is when records entered OJS, not the journal's first issue: never used as start_year.
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, json, re, sys, time, unicodedata, urllib.parse
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from build_anthropology_universe import Countries, clean_issns  # noqa: E402

FIELDS = ['source', 'record_id', 'title', 'issn', 'country', 'country_basis', 'publisher', 'start_year', 'end_year',
          'status', 'scope_basis']
RXH = re.compile(r'\d{4}-\d{3}[\dX]')
ALIASES = {'ivory coast': 'CI', 'the gambia': 'GM', 'anguilla (united kingdom)': 'AI', 'isle of man (united kingdom)': 'IM',
           'reunion (france)': 'RE'}
csv.field_size_limit(sys.maxsize)


def fold(s):
    s = unicodedata.normalize('NFKD', s or '')
    return ''.join(c for c in s if not unicodedata.combining(c)).casefold().strip()


def nz(v):
    v = (v or '').strip()
    return '' if v == 'NA' else v


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--beacon', type=Path, required=True)
    ap.add_argument('--journals', type=Path, required=True, help='crossref_coverage_map journals.csv.gz of the current map')
    ap.add_argument('--prefix', required=True, help='universe prefix, e.g. $D/universe-20261101-e8')
    ap.add_argument('--profiles', type=Path, default=BASE / 'discipline_profiles.json')
    ap.add_argument('--country-ref', type=Path, default=BASE / 'country_reference.json')
    ap.add_argument('--enrich-out', type=Path, required=True)
    ap.add_argument('--review-out', type=Path, required=True)
    ap.add_argument('--min-votes', type=int, default=10)
    ap.add_argument('--min-agree', type=float, default=0.85)
    a = ap.parse_args()
    for o in (a.enrich_out, a.review_out):
        if o.exists(): sys.exit(f'Output exists; choose a new path: {o}')
    C = Countries(a.country_ref)
    recs, skipped = [], 0
    with a.beacon.open(encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh, delimiter='\t'):
            if (r.get('application') or '').strip() != 'ojs': skipped += 1; continue
            j, p, _ = clean_issns([(r.get('issn') or '').replace('\\n', ' ')])
            lab = nz(r.get('country'))
            code = C.code(lab) if lab else None
            if lab and not code and fold(lab) in ALIASES: code = ALIASES[fold(lab)]
            host = urllib.parse.urlsplit(nz(r.get('oai_url'))).netloc
            recs.append({'title': nz(r.get('context_name')), 'j': j, 'p': p, 'label': lab, 'code': code or '',
                         'rid': f'{host}:{nz(r.get("set_spec"))}', 'oai': nz(r.get('oai_url')), 'set': nz(r.get('set_spec')),
                         'total': nz(r.get('total_record_count')), 'y2025': nz(r.get('record_count_2025')),
                         'earliest': nz(r.get('earliest_datestamp'))[:10], 'first': nz(r.get('first_beacon'))[:10],
                         'last': nz(r.get('last_beacon'))[:10], 'repo': nz(r.get('repository_name'))})
    anch = {}
    with gzip.open(a.journals, 'rt', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh):
            if r['country_status'] == 'anchored' and r['country_code']:
                for s in r['issns'].split(';'):
                    if s: anch[s] = r['country_code']
    votes = defaultdict(Counter)
    for x in recs:
        cs = {anch[s] for s in x['j'] if s in anch}
        if x['code'] and len(cs) == 1:
            c = next(iter(cs)); votes[x['label']]['agree' if C.compatible(x['code'], c) else 'dis:' + c] += 1
    low = set(); n_lab = Counter(x['label'] for x in recs)
    a.enrich_out.mkdir(parents=True)
    with (a.enrich_out / 'pkp_beacon_country_labels.csv').open('w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh); w.writerow(['label', 'records', 'code', 'votes', 'agree', 'agreement', 'demoted_to_hint', 'disagreements'])
        for lab, n in n_lab.most_common():
            v = votes.get(lab, Counter()); tot = sum(v.values()); ag = v['agree']
            code = next((x['code'] for x in recs if x['label'] == lab and x['code']), '')
            dem = bool(code) and tot >= a.min_votes and ag / tot < a.min_agree
            if dem: low.add(lab)
            w.writerow([lab, n, code, tot, ag, round(ag / tot, 3) if tot else '', int(dem),
                        ' '.join(f'{k[4:]}:{c}' for k, c in v.most_common() if k != 'agree')[:200]])

    def row(x, scope, extra=''):
        basis = ('pkp_beacon_country_low_agreement' if x['label'] in low else 'pkp_beacon_country') if x['code'] else ''
        st = '; '.join(f'{k}={v}' for k, v in [('oai', x['oai']), ('set', x['set']), ('records', x['total']),
                                                ('records_2025', x['y2025']), ('earliest_oai', x['earliest']),
                                                ('first_beacon', x['first']), ('last_beacon', x['last']),
                                                ('pkp_country', x['label'])] if v)
        if x['p']: st += '; placeholder_issn=' + ','.join(x['p'])
        return {'source': 'pkp_beacon', 'record_id': x['rid'], 'title': x['title'],
                'issn': ';'.join(x['j'] + (x['p'] if scope != 'enrichment_only' else [])),
                'country': x['code'].replace('HIST:', ''), 'country_basis': basis,
                'publisher': x['repo'], 'start_year': '', 'end_year': '', 'status': st + extra, 'scope_basis': scope}

    rows = [row(x, 'enrichment_only') for x in recs if x['j']]
    with (a.enrich_out / 'extra_pkp_beacon.csv').open('w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)

    prof = json.loads(a.profiles.read_text(encoding='utf-8'))['disciplines']
    folded = [fold(x['title']) for x in recs]
    rev, missing = {}, []
    for disc, v in prof.items():
        f = Path(f'{a.prefix}-{disc}') / 'universe_clusters.csv'
        if not f.is_file(): missing.append(disc); continue
        have = set()
        with f.open(encoding='utf-8-sig', newline='') as fh:
            for r in csv.DictReader(fh):   # only journals IN the universe; review clusters stay candidates (2026-11-08)
                if r.get('universe_status') == 'in_universe_candidate': have.update(RXH.findall((r.get('issns') or '').upper()))
        kw = re.compile(v['keywords'], re.I) if v.get('keywords') else None
        ex = re.compile(v['exclude'], re.I) if v.get('exclude') else None
        rk = re.compile(v['review_keywords'], re.I) if v.get('review_keywords') else None
        out = []; c = Counter()
        for x, t in zip(recs, folded):
            hit = (kw and kw.search(t)) or (rk and rk.search(t))
            if not hit or (ex and ex.search(t)): continue
            if set(x['j']) & have: c['already_in_universe'] += 1; continue
            c['real_issn' if x['j'] else 'no_issn'] += 1
            out.append(row(x, 'pkp_beacon_title_scope_review', f'; title_match={hit.group(0)}'))
        o = a.review_out / disc; o.mkdir(parents=True)
        with (o / 'extra_pkp_beacon_review.csv').open('w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(out)
        rev[disc] = {'review_rows': len(out), **c}

    inmap = set()
    with gzip.open(a.journals, 'rt', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh): inmap.update(s for s in r['issns'].split(';') if s)
    ag = sum(v['agree'] for v in votes.values()); al = sum(sum(v.values()) for v in votes.values())
    summary = {'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'beacon': str(a.beacon),
               'beacon_sha256': hashlib.sha256(a.beacon.read_bytes()).hexdigest(), 'universe_prefix': a.prefix,
               'rows_ojs': len(recs), 'rows_skipped_misaligned': skipped,
               'rows_with_real_issn': sum(bool(x['j']) for x in recs),
               'rows_matching_map_issn': sum(1 for x in recs if set(x['j']) & inmap),
               'rows_with_country': sum(bool(x['code']) for x in recs),
               'rows_active_2025': sum(1 for x in recs if x['y2025'].isdigit() and int(x['y2025']) > 0),
               'country_agreement_with_anchored': {'agree': ag, 'votes': al, 'share': round(ag / al, 4) if al else None},
               'labels_demoted_to_hint': sorted(low), 'labels_unmapped': sorted(l for l in n_lab if l and not any(x['code'] for x in recs if x['label'] == l)),
               'low_agreement_rule': f'>= {a.min_votes} votes and < {a.min_agree:.0%} agreement',
               'enrichment_rows': len(rows), 'review_by_discipline': rev, 'disciplines_missing_universe': missing,
               'network_requests': 0, 'automatic_merges': 0}
    for o in (a.enrich_out, a.review_out):
        (o / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k not in ('review_by_discipline', 'disciplines_missing_universe')}, indent=1, ensure_ascii=False))
    print(json.dumps({'review_rows_total': sum(v['review_rows'] for v in rev.values()),
                      'top': sorted(((v['review_rows'], d) for d, v in rev.items()), reverse=True)[:12]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
