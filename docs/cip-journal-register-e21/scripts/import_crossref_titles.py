#!/usr/bin/env python3
"""CJ7: journals from the Crossref Public Data File (March 2026) scan -> scope-review rows. No network.

Input: issn_stats.csv.gz written by scan_crossref_public_file.py (one row per ISSN seen in the 179.5 M records:
issn, works, journal_articles, works_with_references, reference_entries, first_year, last_year, container_title,
publisher, member). Crossref gives no country and no start year of the journal (first_year is the first dated DOI),
so country and start_year stay empty; the counts go to status.

Records: ISSNs with the same container title (folded) and the same Crossref member are one record when the group has
at most 2 ISSNs (print + online); larger groups (generic titles, series) stay one record per ISSN. Provenance in status.

Output (never admits a journal; same design as the other list importers):
  <out>/<disc>/extra_crossref_review.csv  scope_basis crossref_title_scope_review: records with no ISSN among the
  discipline's in_universe_candidate clusters whose title matches the discipline profile keywords and not its exclude.
  --stem-exclude (default on) also drops titles with clear STM terms (medicine, chemistry, engineering...), because
  Crossref is mostly STM; the term list is written to summary.json.
  <out>/<disc>/extra_crossref.csv is written empty (coverage already comes from crossref_coverage_map.py).
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, html, json, re, sys, time, unicodedata
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
FIELDS = ['source', 'record_id', 'title', 'issn', 'country', 'country_basis', 'publisher', 'start_year', 'end_year',
          'status', 'scope_basis']
RXH = re.compile(r'\d{4}-\d{3}[\dX]')
STEM = (r'medic|clinic|surg|patholog|radiolog|cardio|oncolog|cancer|nurs|pharma|dent|veterin|physiolog|anatom|histolog|'
        r'endocrin|immun|bacteri|microbio|virolog|parasit|toxic|biochem|bioph|biolog|genet|neuro(?!.*(?:philos|ethic))|'
        r'psychiatr|chemi|physic(?!al education)|mathemat|astro|geolog|mineral|petrol|engineer|mechan|electr|magnet|'
        r'nuclear|comput|software|telecom|materials|polymer|plastics|metall|weld|aero|textile|agricult|agronom|horticult|'
        r'botan|zoolog|entomolog|forest|fisher|aquacult|soil|crop|food sci|nutrition|ecolog(?!y and society)|atmospher|'
        r'ocean|hydrolog|climat|energy|fuel|robot|optic|laser|acoustic|thermo|fluid|catalys|spectro|crystal|cell |plant|'
        r'animal|dairy|poultry|cosmetic|ieee|\bacm\b|sensor|nanotech|biotech|health(?! (?:policy|humanities|communication))')
csv.field_size_limit(sys.maxsize)


def fold(s):
    s = unicodedata.normalize('NFKD', html.unescape(s or ''))
    return ' '.join(''.join(c for c in s if not unicodedata.combining(c)).casefold().split())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--issn-stats', type=Path, required=True)
    ap.add_argument('--prefix', required=True)
    ap.add_argument('--profiles', type=Path, default=BASE / 'discipline_profiles.json')
    ap.add_argument('--out', type=Path, required=True, help='new dir, e.g. $X/kbart/crossref')
    ap.add_argument('--no-stem-exclude', action='store_true')
    a = ap.parse_args()
    if a.out.exists(): sys.exit(f'Output exists; choose a new path: {a.out}')
    groups = defaultdict(list)
    n_rows = 0
    with gzip.open(a.issn_stats, 'rt', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh):
            n_rows += 1
            t = (r.get('container_title') or '').strip()
            if not t or int(r.get('journal_articles') or 0) == 0: continue
            groups[(fold(t), r.get('member') or '')].append(r)
    recs = []
    for (ft, mem), rs in groups.items():
        parts = [rs] if len(rs) <= 2 else [[r] for r in rs]
        for p in parts:
            iss = sorted(r['issn'] for r in p)
            S = lambda k: sum(int(r.get(k) or 0) for r in p)
            ys = [int(r[k]) for r in p for k in ('first_year', 'last_year') if (r.get(k) or '').isdigit()]
            st = (f'crossref_pdf_2026_03; member={mem}; works={S("works")}; journal_articles={S("journal_articles")}; '
                  f'works_with_references={S("works_with_references")}; reference_entries={S("reference_entries")}; '
                  f'doi_years={min(ys) if ys else ""}-{max(ys) if ys else ""}; '
                  f'grouping={"title+member pair" if len(p) == 2 else "single issn"}')
            recs.append({'title': p[0]['container_title'].strip()[:300], 'ft': ft, 'j': iss,
                         'pub': (p[0].get('publisher') or '')[:200], 'rid': ';'.join(iss), 'status': st})
    stem = None if a.no_stem_exclude else re.compile(STEM, re.I)
    prof = json.loads(a.profiles.read_text(encoding='utf-8'))['disciplines']
    a.out.mkdir(parents=True)
    summary_disc, missing, any_rev = {}, [], set()
    for disc, v in prof.items():
        f = Path(f'{a.prefix}-{disc}') / 'universe_clusters.csv'
        if not f.is_file(): missing.append(disc); continue
        have = set()
        with f.open(encoding='utf-8-sig', newline='') as fh:
            for r in csv.DictReader(fh):
                if r.get('universe_status') == 'in_universe_candidate': have.update(RXH.findall((r.get('issns') or '').upper()))
        kw = re.compile(v['keywords'], re.I) if v.get('keywords') else None
        ex = re.compile(v['exclude'], re.I) if v.get('exclude') else None
        rev = []
        if kw:
            for x in recs:
                if set(x['j']) & have: continue
                hit = kw.search(x['ft'])
                if not hit or (ex and ex.search(x['ft'])) or (stem and stem.search(x['ft'])): continue
                rev.append({'source': 'crossref', 'record_id': x['rid'], 'title': x['title'], 'issn': ';'.join(x['j']),
                            'country': '', 'country_basis': '', 'publisher': x['pub'], 'start_year': '', 'end_year': '',
                            'status': x['status'] + f'; title_match={hit.group(0)}',
                            'scope_basis': 'crossref_title_scope_review'})
                any_rev.add(x['rid'])
        o = a.out / disc; o.mkdir()
        for name, rs in (('extra_crossref.csv', []), ('extra_crossref_review.csv', rev)):
            with (o / name).open('w', newline='', encoding='utf-8') as fh:
                w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(rs)
        summary_disc[disc] = {'review': len(rev)}
    summary = {'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'source': 'crossref',
               'issn_stats': str(a.issn_stats), 'issn_stats_sha256': hashlib.sha256(a.issn_stats.read_bytes()).hexdigest(),
               'issn_rows': n_rows, 'records': len(recs), 'records_paired': sum(len(x['j']) == 2 for x in recs),
               'records_in_review_somewhere': len(any_rev), 'stem_exclude': None if a.no_stem_exclude else STEM,
               'review_rows_total': sum(v['review'] for v in summary_disc.values()), 'by_discipline': summary_disc,
               'disciplines_missing_universe': missing, 'network_requests': 0, 'automatic_merges': 0}
    (a.out / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k not in ('by_discipline', 'stem_exclude')}, indent=1, ensure_ascii=False))


if __name__ == '__main__':
    main()
