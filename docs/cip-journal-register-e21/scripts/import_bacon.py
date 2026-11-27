#!/usr/bin/env python3
"""CJ7: BACON KBART packages (harvest_bacon.py output) -> --extra CSVs, one source per BACON provider. No network.

For every provider (CAIRN, PERSEE, ERUDIT, OPENEDITION, BNF, JSTOR, CLASSIQUESGARNIER, ...) the serial rows of all its
downloaded packages are merged and de-duplicated (same title_id, or same ISSN set). KBART gives no country; online
coverage dates are what the platform hosts (status only, never start_year).

Per provider and discipline, written to <out>/bacon_<provider>/<discipline>/ (read by build_all_disciplines.sh):
  extra_bacon_<provider>.csv         scope_basis enrichment_only — titles whose ISSN is already in that universe
  extra_bacon_<provider>_review.csv  scope_basis bacon_<provider>_title_scope_review — titles not in that universe whose
                                     title matches the discipline's profile keywords (review only)
Plus <out>/bacon_summary.json with per-provider counts (titles, with ISSN, in some universe, in none).
"""
from __future__ import annotations
import argparse, csv, glob, hashlib, json, re, sys, time, unicodedata
from collections import Counter, defaultdict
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
    return [{(k or '').strip().lower(): (v or '').strip() for k, v in r.items()} for r in csv.DictReader(raw.splitlines(), delimiter='\t')]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--bacon', type=Path, required=True, help='harvest_bacon.py output dir (packages.csv + kbart/)')
    ap.add_argument('--prefix', required=True)
    ap.add_argument('--profiles', type=Path, default=BASE / 'discipline_profiles.json')
    ap.add_argument('--out', type=Path, required=True, help='e.g. $X/kbart (per-provider subdirs must not exist yet)')
    ap.add_argument('--skip', default='cieps', help='providers left out entirely (cieps = ROAD, already imported from ROAD.xml.gz)')
    ap.add_argument('--review-providers', default='cairn,persee,erudit,openedition,classiquesgarnier,jstor,projectmuse,bnf,proquest,'
                    'brepols,brill,dalloz,lexbase,stradalex,degruyter,cup,oup,duke,mirabel,reperes,episciences,sage,taylorandfrancis',
                    help='providers whose non-matching titles become review candidates; all others only attach (aggregators '
                         'such as EBSCO, IEEE, JoVE, Europresse, Gale flood the review lists with non-journal or STM titles)')
    a = ap.parse_args()
    pk = {}
    with (a.bacon / 'packages.csv').open(encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh): pk[r.get('element.package_id', '')] = r
    by_prov = defaultdict(dict); pkg_count = Counter(); skipped = Counter()
    skip = {x.strip() for x in a.skip.split(',') if x.strip()}
    review_ok = {x.strip() for x in a.review_providers.split(',') if x.strip()}
    for f in sorted(glob.glob(str(a.bacon / 'kbart' / '*.tsv'))):
        pid = Path(f).stem; meta = pk.get(pid, {})
        prov = re.sub(r'[^a-z0-9]+', '', (meta.get('element.provider') or pid.split('_')[0]).lower())
        if prov in skip: continue
        pkg_count[prov] += 1
        for r in read_kbart(Path(f)):
            if 'publication_title' not in r: break
            if r.get('publication_type') and r['publication_type'].lower() != 'serial': skipped[prov] += 1; continue
            j, p, _ = clean_issns([r.get('print_identifier', ''), r.get('online_identifier', '')])
            key = r.get('title_id') or ('|'.join(j) if j else fold(r.get('publication_title', '')))
            if not key: continue
            x = by_prov[prov].setdefault(key, {'title': r.get('publication_title', ''), 'j': set(), 'p': set(),
                                               'pub': r.get('publisher_name', ''), 'urls': set(), 'pkgs': set(),
                                               'first': r.get('date_first_issue_online', ''), 'last': r.get('date_last_issue_online', ''),
                                               'access': r.get('access_type', '')})
            x['j'] |= set(j); x['p'] |= set(p); x['pkgs'].add(meta.get('element.package', pid))
            if r.get('title_url'): x['urls'].add(r['title_url'])
    for prov in by_prov:
        o = a.out / f'bacon_{prov}'
        if o.exists(): sys.exit(f'Output exists; choose a new --out: {o}')
    prof = json.loads(a.profiles.read_text(encoding='utf-8'))['disciplines']
    have = {}; in_any = set(); missing = []
    for disc in prof:
        f = Path(f'{a.prefix}-{disc}') / 'universe_clusters.csv'
        if not f.is_file(): missing.append(disc); continue
        s = set()
        with f.open(encoding='utf-8-sig', newline='') as fh:
            for r in csv.DictReader(fh):
                iss = set(RXH.findall((r.get('issns') or '').upper()))
                if r.get('universe_status') == 'in_universe_candidate': in_any |= iss; s |= iss   # review clusters stay candidates (2026-11-08)
        have[disc] = s
    kws = {d: (re.compile(v['keywords'], re.I) if v.get('keywords') else None, re.compile(v['exclude'], re.I) if v.get('exclude') else None)
           for d, v in prof.items()}
    summ = {}
    for prov, recs in sorted(by_prov.items()):
        src = f'bacon_{prov}'; att = rev = 0
        for disc, iss in have.items():
            kw, ex = kws[disc]; enr, rv = [], []
            for rid, x in recs.items():
                j = sorted(x['j'])
                st = '; '.join(f'{k}={v}' for k, v in [('bacon_packages', ','.join(sorted(x['pkgs']))[:300]),
                                                        ('url', sorted(x['urls'])[0] if x['urls'] else ''),
                                                        ('online_first', x['first']), ('online_last', x['last']),
                                                        ('access', x['access'])] if v)
                row = {'source': src, 'record_id': rid[:200], 'title': x['title'], 'issn': ';'.join(j), 'country': '',
                       'country_basis': '', 'publisher': x['pub'], 'start_year': '', 'end_year': '', 'status': st,
                       'scope_basis': 'enrichment_only'}
                if x['j'] & iss: enr.append(row); continue
                if prov not in review_ok: continue
                t = fold(x['title']); hit = kw.search(t) if kw else None
                if hit and not (ex and ex.search(t)):
                    rv.append({**row, 'issn': ';'.join(j + sorted(x['p'])), 'status': st + f'; title_match={hit.group(0)}',
                               'scope_basis': f'{src}_title_scope_review'})
            if not enr and not rv: continue
            o = a.out / src / disc; o.mkdir(parents=True, exist_ok=True)
            for name, rs in ((f'extra_{src}.csv', enr), (f'extra_{src}_review.csv', rv)):
                with (o / name).open('w', newline='', encoding='utf-8') as fh:
                    w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(rs)
            att += len(enr); rev += len(rv)
        summ[prov] = {'packages': pkg_count[prov], 'titles': len(recs), 'with_issn': sum(bool(x['j']) for x in recs.values()),
                      'in_some_universe': sum(1 for x in recs.values() if x['j'] & in_any),
                      'with_issn_in_no_universe': sum(1 for x in recs.values() if x['j'] and not (x['j'] & in_any)),
                      'attach_rows': att, 'review_rows': rev, 'non_serial_rows_skipped': skipped[prov]}
    a.out.mkdir(parents=True, exist_ok=True)
    summary = {'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'bacon': str(a.bacon), 'prefix': a.prefix,
               'providers': len(summ), 'skipped_providers': sorted(skip), 'review_providers': sorted(review_ok), 'by_provider': summ, 'disciplines_missing_universe': missing,
               'network_requests': 0, 'automatic_merges': 0}
    (a.out / f'bacon_summary_{time.strftime("%Y%m%dT%H%M%S")}.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    tot = lambda k: sum(v[k] for v in summ.values())
    print(json.dumps({'providers': len(summ), 'titles': tot('titles'), 'in_some_universe': tot('in_some_universe'),
                      'with_issn_in_no_universe': tot('with_issn_in_no_universe'), 'attach_rows': tot('attach_rows'),
                      'review_rows': tot('review_rows')}, indent=1))
    for prov, v in sorted(summ.items(), key=lambda kv: -kv[1]['titles'])[:40]:
        print(f"{prov:20} titles={v['titles']:6} in_map={v['in_some_universe']:6} issn_not_in_map={v['with_issn_in_no_universe']:6} review={v['review_rows']}")


if __name__ == '__main__':
    main()
