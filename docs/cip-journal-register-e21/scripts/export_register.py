#!/usr/bin/env python3
"""CJ7: export the consolidated journal register (lists by discipline and by country). No network, no decisions.

Inputs: <prefix>-<discipline>/universe_clusters.csv for every discipline in the profiles file (only
universe_status = in_universe_candidate) and the journals.csv.gz of crossref_coverage_map.py for the same prefix.

One journal = clusters of any discipline connected by a shared ISSN (union-find, same rule as the coverage map);
journals without ISSN stay per discipline. A journal belongs to every discipline whose universe holds it (multi-
membership is kept, never resolved). Country: when the disciplines' builds agree, that country and status; when they
disagree (different source sets per discipline), country_status = differs_between_disciplines and all codes listed.

Outputs (--out, new directory):
  register.csv                   one row per journal (de-duplicated), sorted by region, country, title
  by_discipline/<discipline>.csv the journals of each discipline (same columns; a journal can be in several files)
  discipline_country.csv         discipline x country counts with Crossref shares
  country.csv                    country totals (de-duplicated)
  summary.json, README.md
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, json, re, sys, time
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
RX = re.compile(r'\d{4}-\d{3}[\dX]')
csv.field_size_limit(sys.maxsize)
FORM = [('proceedings', r'proceedings|actas|anais|atti del|comptes rendus|tagungsband|prosiding|seminar nasional|semnas'),
        ('conference', r'conference|congress|congreso|congres|colloque|coloquio|kongress|tagung|symposium|simposio|jornadas?|encuentro'),
        ('book_or_reference', r'encyclopedia|enciclopedia|encyclopedie|handbook|handbuch|dictionary|diccionario|a-to-z|guide to|manual de'),
        ('book_series', r'book series|monograph series|schriftenreihe|coleccion|collection'),
        ('working_paper', r'working papers?|discussion papers?|documentos? de trabajo|cahiers? de recherche'),
        ('newsletter', r'newsletter|bulletin board|boletin informativo|nouvelles'),
        ('magazine_or_press', r'magazine|newspaper|diario|periodico|gazette|gaceta|zeitung|semanario'),
        ('report', r'annual report|informe anual|rapport annuel|jahresbericht'),
        ('abstracts', r'abstracts|resumenes|resumos|gaiyoshu|梗概')]
FORM_RX = [(k, re.compile(r'(?<![a-z])(?:' + v + r')(?![a-z])', re.I)) for k, v in FORM]
COLS = ['journal_id', 'title', 'quality_tier', 'form_flag', 'date_flag', 'issns', 'issns_enrichment', 'disciplines', 'n_disciplines', 'country_code', 'country_label', 'country_status',
        'region', 'start_year', 'end_year', 'publishers', 'n_sources', 'sources', 'in_crossref', 'deposits_references',
        'crossref_works', 'crossref_works_with_refs', 'crossref_references', 'pct_works_with_refs', 'crossref_first_year',
        'crossref_last_year', 'other_titles', 'clusters']


def fold(t):
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFKD', t or '') if not unicodedata.combining(c))


def split(v):
    return [x.strip() for x in (v or '').split('|') if x.strip()]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--prefix', required=True)
    ap.add_argument('--coverage', type=Path, required=True, help='crossref_coverage_map output dir for the same prefix')
    ap.add_argument('--profiles', type=Path, default=BASE / 'discipline_profiles.json')
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    if a.out.exists(): sys.exit(f'Output exists; choose a new path: {a.out}')
    prof = json.loads(a.profiles.read_text(encoding='utf-8'))['disciplines']
    cov = {}
    jf = a.coverage / 'journals.csv.gz'
    with gzip.open(jf, 'rt', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh): cov[(r['discipline'], r['cluster_id'])] = r
    rows, missing = [], []
    for disc in prof:
        f = Path(f'{a.prefix}-{disc}') / 'universe_clusters.csv'
        if not f.is_file(): missing.append(disc); continue
        with f.open(encoding='utf-8-sig', newline='') as fh:
            for r in csv.DictReader(fh):
                if r['universe_status'] != 'in_universe_candidate': continue
                r['_disc'] = disc; r['_issns'] = sorted(set(RX.findall((r['issns'] or '').upper())))
                r['_cov'] = cov.get((disc, r['cluster_id']), {})
                rows.append(r)
    par = {}
    def find(x):
        par.setdefault(x, x)
        while par[x] != x: par[x] = par[par[x]]; x = par[x]
        return x
    for r in rows:
        keys = r['_issns'] or [f'{r["_disc"]}:{r["cluster_id"]}']
        r['_k'] = keys[0]
        for k in keys[1:]: par[find(k)] = find(keys[0])
    groups = defaultdict(list)
    for r in rows: groups[find(r['_k'])].append(r)

    out = []; per_disc = defaultdict(list)
    for g in groups.values():
        g.sort(key=lambda r: (-int(r['n_sources'] or 0), r['_disc']))
        rep = g[0]
        issns = sorted({s for r in g for s in r['_issns']})
        issns_enr = sorted({s for r in g for s in RX.findall((r.get('issns_enrichment') or '').upper())} - set(issns))
        codes = sorted({r['country_code'] for r in g if r['country_code']})
        stats = sorted({r['country_status'] for r in g})
        if len(codes) > 1:
            cc, cl, cs, reg = ' | '.join(codes), '', 'differs_between_disciplines', ''
        else:
            best = next((r for r in g if r['country_code'] and r['country_status'] == 'anchored'), None) or \
                   next((r for r in g if r['country_code']), rep)
            cc, cl, reg = best['country_code'], best['country_label'], best['region']
            cs = best['country_status'] if cc else (stats[0] if len(stats) == 1 else 'no_country_evidence')
        starts = [int(r['start_year']) for r in g if (r['start_year'] or '').isdigit()]
        ends = [int(r['end_year']) for r in g if (r['end_year'] or '').isdigit()]
        dflag = []
        if any(y < 1500 for y in starts + ends):
            dflag.append('implausible_year_dropped'); starts = [y for y in starts if y >= 1500]; ends = [y for y in ends if y >= 1500]
        if starts and ends and max(ends) < min(starts): dflag.append('end_before_start')
        cv = [r['_cov'] for r in g if r['_cov']]
        mx = lambda k: max((int(c.get(k) or 0) for c in cv), default=0)
        works, wref, refs = mx('works'), mx('works_with_refs'), mx('refs')
        titles = []
        for r in g:
            for t in [r['preferred_title']] + split(r['all_titles']):
                if t and t not in titles: titles.append(t)
        pubs = []
        for r in g:
            for p in split(r['publishers']):
                if p not in pubs and not re.fullmatch(r'Q\d+', p): pubs.append(p)
        srcs = sorted({s.replace('extra:', '') for r in g for s in split(r['sources'])})
        discs = sorted({r['_disc'] for r in g})
        tier = ('core' if issns else 'no_issn_openalex_only' if srcs == ['openalex'] else
                'no_issn_wikidata_only' if srcs == ['wikidata'] else 'no_issn_other_sources')
        ft = fold(titles[0] if titles else '')
        form = ';'.join(k for k, rx in FORM_RX if rx.search(ft))
        j = {'journal_id': issns[0] if issns else f'{rep["_disc"]}:{rep["cluster_id"]}',
             'title': titles[0] if titles else '', 'quality_tier': tier, 'form_flag': form, 'date_flag': ';'.join(dflag),
             'issns': ' | '.join(issns), 'issns_enrichment': ' | '.join(issns_enr), 'disciplines': ' | '.join(discs),
             'n_disciplines': len(discs), 'country_code': cc, 'country_label': cl, 'country_status': cs, 'region': reg,
             'start_year': min(starts) if starts else '', 'end_year': max(ends) if ends else '',
             'publishers': ' | '.join(pubs[:5]), 'n_sources': len(srcs), 'sources': ' | '.join(srcs),
             'in_crossref': int(works > 0) if issns else '', 'deposits_references': int(wref > 0) if issns else '',
             'crossref_works': works, 'crossref_works_with_refs': wref, 'crossref_references': refs,
             'pct_works_with_refs': round(100 * wref / works, 1) if works else '',
             'crossref_first_year': min((c.get('crossref_first_year') for c in cv if c.get('crossref_first_year')), default=''),
             'crossref_last_year': max((c.get('crossref_last_year') for c in cv if c.get('crossref_last_year')), default=''),
             'other_titles': ' | '.join(titles[1:6]), 'clusters': ' | '.join(sorted(f'{r["_disc"]}:{r["cluster_id"]}' for r in g))}
        out.append(j)
        for d in discs: per_disc[d].append(j)
    key = lambda j: (j['region'] or '~', j['country_label'] or j['country_code'] or '~', j['title'].casefold())
    out.sort(key=key)
    a.out.mkdir(parents=True); (a.out / 'by_discipline').mkdir()
    def wcsv(p, rs, cols):
        with p.open('w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rs)
    wcsv(a.out / 'register.csv', out, COLS)
    for d, js in per_disc.items(): wcsv(a.out / 'by_discipline' / f'{d}.csv', sorted(js, key=key), COLS)

    def agg(js):
        n = len(js); wi = [j for j in js if j['issns']]
        inc = sum(1 for j in wi if j['in_crossref'] == 1); dep = sum(1 for j in wi if j['deposits_references'] == 1)
        pct = lambda x, y: round(100 * x / y, 1) if y else ''
        return {'journals': n, 'with_issn': len(wi), 'in_crossref': inc, 'deposits_references': dep,
                'pct_in_crossref': pct(inc, n), 'pct_deposits_references': pct(dep, n),
                'pct_deposits_of_in_crossref': pct(dep, inc), 'anchored': sum(j['country_status'] == 'anchored' for j in js),
                **{t: sum(j['quality_tier'] == t for j in js) for t in ('core', 'no_issn_other_sources', 'no_issn_wikidata_only', 'no_issn_openalex_only')},
                'form_flagged': sum(bool(j['form_flag']) for j in js)}
    dc = []
    for d, js in sorted(per_disc.items()):
        byc = defaultdict(list)
        for j in js: byc[(j['country_code'], j['country_label'], j['region'])].append(j)
        for (c, l, r), x in sorted(byc.items(), key=lambda kv: -len(kv[1])):
            dc.append({'discipline': d, 'label_es': prof[d].get('label_es', ''), 'country_code': c or '(sin país)',
                       'country_label': l, 'region': r, **agg(x)})
    wcsv(a.out / 'discipline_country.csv', dc, list(dc[0].keys()))
    byc = defaultdict(list)
    for j in out: byc[(j['country_code'], j['country_label'], j['region'])].append(j)
    cr = [{'country_code': c or '(sin país)', 'country_label': l, 'region': r, **agg(x)}
          for (c, l, r), x in sorted(byc.items(), key=lambda kv: -len(kv[1]))]
    wcsv(a.out / 'country.csv', cr, list(cr[0].keys()))

    summary = {'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'prefix': a.prefix,
               'coverage': str(a.coverage), 'coverage_journals_sha256': hashlib.sha256(jf.read_bytes()).hexdigest(),
               'disciplines': len(per_disc), 'disciplines_missing': missing, 'cluster_rows': len(rows),
               'journals': len(out), 'totals': agg(out),
               'journals_in_several_disciplines': sum(j['n_disciplines'] > 1 for j in out),
               'country_status': dict(Counter(j['country_status'] for j in out)),
               'without_issn': sum(not j['issns'] for j in out),
               'without_title_and_issn': sum(not j['issns'] and not j['title'] for j in out),
               'with_start_year': sum(bool(j['start_year']) for j in out),
               'quality_tier': dict(Counter(j['quality_tier'] for j in out)),
               'form_flag': dict(Counter(f for j in out for f in j['form_flag'].split(';') if f).most_common()),
               'form_flagged_journals': sum(bool(j['form_flag']) for j in out),
               'form_flagged_by_tier': dict(Counter(j['quality_tier'] for j in out if j['form_flag'])),
               'date_flag': dict(Counter(f for j in out for f in j['date_flag'].split(';') if f)),
               'network_requests': 0, 'automatic_merges': 0}
    (a.out / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    (a.out / 'README.md').write_text(README.format(**{k: summary[k] for k in ('prefix', 'generated_utc', 'journals', 'disciplines')}), encoding='utf-8')
    print(json.dumps(summary, indent=1, ensure_ascii=False))


README = """# CJ7 journal register — {prefix}

Generated {generated_utc} by `export_register.py`. {journals} journals, {disciplines} disciplines (Digital Commons taxonomy).

## Files
- `register.csv` — one row per journal, de-duplicated across disciplines (journals connected by a shared ISSN).
- `by_discipline/<discipline>.csv` — the journals of each discipline. A journal in several disciplines appears in each file.
- `discipline_country.csv` — counts per discipline and country, with Crossref shares.
- `country.csv` — counts per country (de-duplicated).

## Rules
- Only `in_universe_candidate` clusters. Scope-review candidates (e.g. CCPP / BNE title matches) are NOT included.
- `issns` = ISSNs from linking sources (journal identity); `issns_enrichment` = ISSNs only asserted by attached lists (DOAJ, Mir@bel, KBART platforms...), used for Crossref lookup but never to join journals.
- Clusters are joined only by source assertions (checksum-valid ISSN, ISSN-L from the ISSN International Centre, source record ids). No title merges.
- `country_status`: `anchored` (accepted bases agree), `conflict_review` (accepted bases disagree; `country_code` is the builder's provisional majority), `hint_only` (only non-accepted hints such as OpenAlex), `no_country_evidence`, `differs_between_disciplines` (the discipline builds disagree; all codes listed).
- Crossref (Public Data File, March 2026): `in_crossref` = any ISSN with >= 1 work; `deposits_references` = any ISSN with >= 1 work with deposited references; counts = max over the journal's ISSNs and clusters. Blank for journals without ISSN (cannot be matched by ISSN; not the same as absent).
- `start_year` / `end_year`: earliest / latest asserted by the sources; years before 1500 are dropped as implausible (`date_flag`).
- `quality_tier`: `core` = has a checksum-valid ISSN; `no_issn_other_sources` = no ISSN, attested by curated lists or catalogues (AIO, Dialnet, CLASE, SUDOC, ZDB, ...); `no_issn_wikidata_only`; `no_issn_openalex_only` = OpenAlex sources without ISSN (mixes real journals with books, encyclopedias and conference abstracts — least reliable). Nothing is removed; filter by tier.
- `form_flag`: title keywords suggesting a non-journal or borderline form (proceedings, conference, book_or_reference, book_series, working_paper, newsletter, magazine_or_press, report, abstracts). A flag is a prompt for review, not an exclusion; yearbooks/annuals are not flagged.
"""

if __name__ == '__main__':
    main()
