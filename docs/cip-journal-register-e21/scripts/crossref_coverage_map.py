#!/usr/bin/env python3
"""CJ7: cross every discipline universe with the per-ISSN statistics of the Crossref Public Data File scan.
No network. Reads <prefix>-<discipline>/universe_clusters.csv (in_universe_candidate rows only) and
issn_stats.csv.gz from scan_crossref_public_file.py.

A journal (cluster) counts as "in Crossref" when any of its ISSNs has >=1 deposited work, and as "deposits
references" when any of its ISSNs has >=1 work with deposited references. Work counts per journal take the MAX
over its ISSNs (print and electronic ISSNs usually carry the same works; summing would double count; journals
whose ISSNs belong to different title periods are therefore undercounted - a conservative lower bound).
Journals without ISSN cannot be matched to Crossref by ISSN and are reported separately (not as absent).

Outputs (--out, new directory):
  coverage_by_discipline.csv          one row per discipline
  coverage_by_discipline_region.csv   discipline x UN region (blank region = "(sin país)")
  coverage_by_country.csv             country x all disciplines, journals de-duplicated across disciplines by ISSN
  journals.csv.gz                     journal-level rows (discipline, cluster, title, country, ISSNs, Crossref counts)
  summary.json
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, json, re, sys, time
from collections import defaultdict
from pathlib import Path

RX = re.compile(r'\d{4}-\d{3}[\dX]')
csv.field_size_limit(sys.maxsize)


def load_stats(p: Path):
    st = {}
    with gzip.open(p, 'rt', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh):
            st[r['issn']] = (int(r['works']), int(r['works_with_references']), int(r['reference_entries']),
                             r['first_year'], r['last_year'])
    return st


def agg_new():
    return {'journals': 0, 'with_issn': 0, 'in_crossref': 0, 'deposits_refs': 0, 'works': 0, 'works_with_refs': 0, 'refs': 0}


def agg_add(a, j):
    a['journals'] += 1
    if j['issns']: a['with_issn'] += 1
    if j['works'] > 0: a['in_crossref'] += 1
    if j['works_with_refs'] > 0: a['deposits_refs'] += 1
    a['works'] += j['works']; a['works_with_refs'] += j['works_with_refs']; a['refs'] += j['refs']


def agg_row(a):
    pct = lambda n, d: round(100 * n / d, 1) if d else ''
    return {**a,
            'pct_in_crossref_of_journals': pct(a['in_crossref'], a['journals']),
            'pct_in_crossref_of_with_issn': pct(a['in_crossref'], a['with_issn']),
            'pct_deposit_refs_of_journals': pct(a['deposits_refs'], a['journals']),
            'pct_deposit_refs_of_in_crossref': pct(a['deposits_refs'], a['in_crossref']),
            'pct_works_with_refs': pct(a['works_with_refs'], a['works'])}


def write_csv(path, rows, first):
    rows = list(rows)
    if not rows: return
    cols = first + [k for k in rows[0] if k not in first]
    with path.open('w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--issn-stats', type=Path, required=True)
    p.add_argument('--prefix', required=True, help='universe prefix, e.g. .../universe-20261101-e2')
    p.add_argument('--profiles', type=Path, default=Path(__file__).resolve().parent / 'discipline_profiles.json')
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists(): sys.exit(f'Output exists; choose a new path: {a.out}')
    prof = json.loads(a.profiles.read_text(encoding='utf-8'))['disciplines']
    st = load_stats(a.issn_stats)
    a.out.mkdir(parents=True)

    by_disc, by_dr, journals = {}, defaultdict(agg_new), []
    country_seen = defaultdict(dict)   # country -> dedupe key -> journal
    missing = []
    for name, v in prof.items():
        f = Path(f'{a.prefix}-{name}') / 'universe_clusters.csv'
        if not f.is_file(): missing.append(name); continue
        d = agg_new()
        with f.open(encoding='utf-8-sig', newline='') as fh:
            for r in csv.DictReader(fh):
                if r['universe_status'] != 'in_universe_candidate': continue
                issns = sorted(set(RX.findall(r['issns'] or '')))
                # Crossref lookup also uses ISSNs known only from enrichment; journal identity (dedupe) does not. r3
                look = sorted(set(issns) | set(RX.findall(r.get('issns_enrichment') or '')))
                hits = [st[i] for i in look if i in st]
                j = {'discipline': name, 'cluster_id': r['cluster_id'], 'title': r['preferred_title'],
                     'country_code': r['country_code'], 'country_label': r['country_label'],
                     'country_status': r['country_status'], 'region': r['region'] or '(sin país)',
                     'start_year': r['start_year'], 'end_year': r['end_year'], 'issns': ';'.join(issns),
                     'issns_enrichment': ';'.join(sorted(set(look) - set(issns))),
                     'issns_in_crossref': sum(1 for h in hits if h[0] > 0),
                     'works': max((h[0] for h in hits), default=0),
                     'works_with_refs': max((h[1] for h in hits), default=0),
                     'refs': max((h[2] for h in hits), default=0),
                     'crossref_first_year': min((h[3] for h in hits if h[3]), default=''),
                     'crossref_last_year': max((h[4] for h in hits if h[4]), default='')}
                journals.append(j); agg_add(d, j); agg_add(by_dr[(name, j['region'])], j)
                j['_key'] = issns or [f'{name}:{r["cluster_id"]}']
        by_disc[name] = d
    # one journal across disciplines = connected by shared ISSNs (same rule as the universes)
    par = {}
    def find(x):
        par.setdefault(x, x)
        while par[x] != x: par[x] = par[par[x]]; x = par[x]
        return x
    for j in journals:
        for k in j['_key'][1:]: par[find(k)] = find(j['_key'][0])
    # r4: the deduplicated journal takes the MAX Crossref counts over all its clusters (as export_register.py does);
    # r3 kept whichever cluster came first, so a journal whose ISSN hit is known in only one discipline (e.g. through
    # an enrichment ISSN) could be counted as absent (e16: 37 journals in Crossref, 39 depositing refs).
    best = {}
    for j in journals:
        k = find(j['_key'][0]); b = best.setdefault(k, {'works': 0, 'works_with_refs': 0, 'refs': 0})
        for f in b: b[f] = max(b[f], int(j[f] or 0))
    for j in journals:
        k = find(j['_key'][0])
        country_seen[j['country_code'] or '(sin país)'].setdefault(k, {**j, **best[k]})

    write_csv(a.out / 'coverage_by_discipline.csv',
              ({'discipline': n, 'label_es': prof[n].get('label_es', ''), 'dc_branch': prof[n].get('dc_branch', ''),
                **agg_row(d)} for n, d in sorted(by_disc.items(), key=lambda x: -x[1]['journals'])),
              ['discipline', 'label_es', 'dc_branch'])
    write_csv(a.out / 'coverage_by_discipline_region.csv',
              ({'discipline': n, 'region': r, **agg_row(d)} for (n, r), d in sorted(by_dr.items())),
              ['discipline', 'region'])
    crow = []
    for cc, js in country_seen.items():
        d = agg_new()
        for j in js.values(): agg_add(d, j)
        any_j = next(iter(js.values()))
        crow.append({'country_code': cc, 'country_label': any_j['country_label'] if cc != '(sin país)' else '',
                     'region': any_j['region'], **agg_row(d)})
    write_csv(a.out / 'coverage_by_country.csv', sorted(crow, key=lambda r: -r['journals']), ['country_code', 'country_label', 'region'])
    with gzip.open(a.out / 'journals.csv.gz', 'wt', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=[k for k in journals[0] if k != '_key'], extrasaction='ignore')
        w.writeheader(); w.writerows(journals)

    tot = agg_new()
    seen = {}
    for js in country_seen.values(): seen.update(js)
    for j in seen.values(): agg_add(tot, j)
    summary = {'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
               'issn_stats': str(a.issn_stats), 'issn_stats_sha256': hashlib.sha256(a.issn_stats.read_bytes()).hexdigest(),
               'universe_prefix': a.prefix, 'disciplines': len(by_disc), 'disciplines_missing': missing,
               'journal_rows_all_disciplines': len(journals),
               'all_disciplines_deduplicated': agg_row(tot),
               'rule': 'in Crossref = any ISSN with >=1 work in the March 2026 public data file; deposits references = any ISSN with >=1 work with deposited references; work counts = max over ISSNs. No-ISSN journals cannot be matched by ISSN.',
               'network_requests': 0, 'automatic_merges': 0}
    (a.out / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(summary, indent=1, ensure_ascii=False))


if __name__ == '__main__':
    main()
