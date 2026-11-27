#!/usr/bin/env python3
"""CJ7: a platform's KBART title list (OpenEdition Journals, Érudit, ...) -> --extra CSVs. No network.

KBART (NISO RP-9) columns used: publication_title, print_identifier, online_identifier, date_first_issue_online,
date_last_issue_online, title_url, publisher_name, publication_type (only 'serial' rows are kept), access_type,
coverage_depth, title_id. KBART gives no country; online coverage dates are what the platform hosts, not the
journal's first issue, so they go to status only (never start_year).

Outputs, never admitting a journal by themselves (same design as the other list importers):
1. <enrich-out>/extra_<source>.csv  scope_basis enrichment_only, rows with >= 1 checksum-valid ISSN
   (attach platform presence to journals already in a universe). Split with split_enrichment.py --routes kbart-<source>
   is not needed: build_all_disciplines.sh reads <discovery>/kbart/<source>/<disc>/ (written here directly).
2. <review-out>/<discipline>/extra_<source>_review.csv  scope_basis <source>_title_scope_review: titles not in that
   discipline's universe whose title matches the discipline's profile keywords.
Use --source as a short slug (openedition, erudit).
"""
from __future__ import annotations
import argparse, csv, hashlib, json, re, sys, time, unicodedata
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from build_anthropology_universe import clean_issns  # noqa: E402

FIELDS = ['source', 'record_id', 'title', 'issn', 'country', 'country_basis', 'publisher', 'start_year', 'end_year',
          'status', 'scope_basis']
RXH = re.compile(r'\d{4}-\d{3}[\dX]')
csv.field_size_limit(sys.maxsize)


def fold(s):
    s = unicodedata.normalize('NFKD', s or '')
    return ''.join(c for c in s if not unicodedata.combining(c)).casefold().strip()


def read_kbart(p: Path):
    raw = p.read_bytes().decode('utf-8-sig', 'replace')
    rd = csv.DictReader(raw.splitlines(), delimiter='\t')
    return [{(k or '').strip().lower(): (v or '').strip() for k, v in r.items()} for r in rd]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--kbart', type=Path, required=True)
    ap.add_argument('--source', required=True, help='slug, e.g. openedition or erudit')
    ap.add_argument('--prefix', required=True)
    ap.add_argument('--profiles', type=Path, default=BASE / 'discipline_profiles.json')
    ap.add_argument('--out', type=Path, required=True, help='new dir; writes <out>/<disc>/extra_<source>.csv and _review.csv')
    a = ap.parse_args()
    if a.out.exists(): sys.exit(f'Output exists; choose a new path: {a.out}')
    if not re.fullmatch(r'[a-z][a-z0-9_]{1,30}', a.source): sys.exit('--source must be a short lowercase slug')
    rows_in = read_kbart(a.kbart)
    if rows_in and 'publication_title' not in rows_in[0]: sys.exit(f'Not a KBART file (columns: {list(rows_in[0])[:8]})')
    recs, skipped = [], Counter()
    for r in rows_in:
        if r.get('publication_type') and r['publication_type'].lower() != 'serial': skipped[r['publication_type']] += 1; continue
        j, p, _ = clean_issns([r.get('print_identifier', ''), r.get('online_identifier', '')])
        st = '; '.join(f'{k}={r.get(k)}' for k in ('title_url', 'date_first_issue_online', 'date_last_issue_online',
                                                    'access_type', 'coverage_depth', 'title_id') if r.get(k))
        recs.append({'title': r.get('publication_title', ''), 'j': j, 'p': p, 'pub': r.get('publisher_name', ''),
                     'rid': r.get('title_id') or r.get('title_url') or r.get('publication_title', ''), 'status': st})
    prof = json.loads(a.profiles.read_text(encoding='utf-8'))['disciplines']
    a.out.mkdir(parents=True)
    summary_disc, missing = {}, []
    for disc, v in prof.items():
        f = Path(f'{a.prefix}-{disc}') / 'universe_clusters.csv'
        if not f.is_file(): missing.append(disc); continue
        have = set()
        with f.open(encoding='utf-8-sig', newline='') as fh:
            for r in csv.DictReader(fh):   # only journals IN the universe; review clusters stay candidates (2026-11-08)
                if r.get('universe_status') == 'in_universe_candidate': have.update(RXH.findall((r.get('issns') or '').upper()))
        kw = re.compile(v['keywords'], re.I) if v.get('keywords') else None
        ex = re.compile(v['exclude'], re.I) if v.get('exclude') else None
        enr, rev = [], []
        for x in recs:
            row = {'source': a.source, 'record_id': x['rid'], 'title': x['title'], 'issn': ';'.join(x['j']),
                   'country': '', 'country_basis': '', 'publisher': x['pub'], 'start_year': '', 'end_year': '',
                   'status': x['status'], 'scope_basis': 'enrichment_only'}
            if set(x['j']) & have: enr.append(row); continue
            t = fold(x['title'])
            hit = kw.search(t) if kw else None
            if hit and not (ex and ex.search(t)):
                rev.append({**row, 'issn': ';'.join(x['j'] + x['p']), 'status': x['status'] + f'; title_match={hit.group(0)}',
                            'scope_basis': f'{a.source}_title_scope_review'})
        o = a.out / disc; o.mkdir()
        for name, rs in ((f'extra_{a.source}.csv', enr), (f'extra_{a.source}_review.csv', rev)):
            with (o / name).open('w', newline='', encoding='utf-8') as fh:
                w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(rs)
        summary_disc[disc] = {'attach': len(enr), 'review': len(rev)}
    in_any = set()
    for disc in prof:
        f = Path(f'{a.prefix}-{disc}') / 'universe_clusters.csv'
        if f.is_file():
            with f.open(encoding='utf-8-sig', newline='') as fh:
                for r in csv.DictReader(fh):
                    if r.get('universe_status') == 'in_universe_candidate': in_any.update(RXH.findall((r.get('issns') or '').upper()))
    summary = {'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'source': a.source,
               'kbart': str(a.kbart), 'kbart_sha256': hashlib.sha256(a.kbart.read_bytes()).hexdigest(),
               'rows': len(rows_in), 'serials': len(recs), 'skipped_non_serial': dict(skipped),
               'serials_with_issn': sum(bool(x['j']) for x in recs),
               'serials_in_some_universe': sum(1 for x in recs if set(x['j']) & in_any),
               'serials_not_in_any_universe': [x['title'] for x in recs if not (set(x['j']) & in_any)][:5000],
               'attach_rows_total': sum(v['attach'] for v in summary_disc.values()),
               'review_rows_total': sum(v['review'] for v in summary_disc.values()), 'by_discipline': summary_disc,
               'disciplines_missing_universe': missing, 'network_requests': 0, 'automatic_merges': 0}
    (a.out / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: (len(v) if k == 'serials_not_in_any_universe' else v) for k, v in summary.items()
                      if k not in ('by_discipline', 'disciplines_missing_universe')}, indent=1, ensure_ascii=False))


if __name__ == '__main__':
    main()
