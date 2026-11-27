#!/usr/bin/env python3
"""CJ7: Mir@bel API pages (harvest_mirabel.py raw/) -> --extra CSVs. No network.

Each Mir@bel *titre* (one title of a *revue*; a revue groups the successive titles of one journal): id, revueid,
obsoletepar, titre, datedebut, datefin, editeurs, langues, liens (OpenAlex, Wikidata, Latindex, DDH... URLs) and
issns[] {issn, issnl, paysalpha2issn, statut, support}. Theme membership comes from theme-<id>-NNNN.json pages.

Country: paysalpha2issn (country recorded on the ISSN record; most frequent across the title's ISSNs). Checked against
journals already ANCHORED in the current map (--journals); labels with >= --min-votes votes and < --min-agree agreement
are demoted to hint (mirabel_issn_country_low_agreement); the rest get basis mirabel_issn_country.
Dates: datedebut / datefin when they are 4-digit years (Mir@bel's curated dates for that title).

Outputs, never admitting a journal by themselves:
1. <enrich-out>/extra_mirabel.csv  scope_basis enrichment_only, titles with >= 1 checksum-valid ISSN
   (record_id titre<id>). Split per discipline with split_enrichment.py --routes mirabel.
2. <review-out>/<discipline>/extra_mirabel_review.csv  scope_basis mirabel_scope_review: titles not in that
   discipline's universe whose title OR Mir@bel theme names (leaf themes, not their parents) match the discipline's profile keywords. record_id is
   revue<revueid>, so the successive titles of one Mir@bel revue form one cluster (Mir@bel's own assertion).
3. <enrich-out>/mirabel_themes.csv  theme id, path, number of titles (for a future, human-approved crosswalk).
status keeps: Mir@bel revue/titre ids, themes, languages, periodicity, Wikidata QID, OpenAlex id, Latindex id, labels.
"""
from __future__ import annotations
import argparse, csv, glob, gzip, hashlib, json, re, sys, time, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from build_anthropology_universe import Countries, clean_issns  # noqa: E402

FIELDS = ['source', 'record_id', 'title', 'issn', 'country', 'country_basis', 'publisher', 'start_year', 'end_year',
          'status', 'scope_basis']
RXH = re.compile(r'\d{4}-\d{3}[\dX]')
YEAR = re.compile(r'^(1[5-9]\d\d|20[0-2]\d)')
csv.field_size_limit(sys.maxsize)


def fold(s):
    s = unicodedata.normalize('NFKD', s or '')
    return ''.join(c for c in s if not unicodedata.combining(c)).casefold().strip()


def ext_id(links, rx):
    for u in links or []:
        m = re.search(rx, u or '')
        if m: return m.group(1)
    return ''


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--raw', type=Path, required=True, help='harvest_mirabel.py output dir (contains raw/)')
    ap.add_argument('--journals', type=Path, required=True)
    ap.add_argument('--prefix', required=True)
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
    raw = a.raw / 'raw'
    titles = {}
    for f in sorted(glob.glob(str(raw / 'titres-[0-9][0-9][0-9][0-9].json'))):
        for t in json.loads(Path(f).read_text(encoding='utf-8')): titles[t['id']] = t
    themes = {t['id']: t for t in json.loads((raw / 'themes.json').read_text(encoding='utf-8'))}
    def path(tid):
        out, seen = [], set()
        while tid in themes and tid not in seen and themes[tid].get('parentid'):
            seen.add(tid); out.append(themes[tid]['nom']); tid = themes[tid]['parentid']
        return ' > '.join(reversed(out[:-1] if out and out[-1] == 'racine' else out))
    member = defaultdict(set); tcount = Counter()
    for f in sorted(glob.glob(str(raw / 'theme-*-[0-9][0-9][0-9][0-9].json'))):
        tid = int(Path(f).name.split('-')[1])
        for t in json.loads(Path(f).read_text(encoding='utf-8')):
            member[t['id']].add(tid); tcount[tid] += 1
    print(f'{len(titles)} titles, {len(themes)} themes, {len(member)} titles with themes', file=sys.stderr)

    anch = {}
    with gzip.open(a.journals, 'rt', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh):
            if r['country_status'] == 'anchored' and r['country_code']:
                for s in r['issns'].split(';'):
                    if s: anch[s] = r['country_code']
    recs = []
    for t in titles.values():
        issn_objs = t.get('issns') or []
        j, p, _ = clean_issns([' '.join(filter(None, [o.get('issn'), o.get('issnl')])) for o in issn_objs])
        cc = Counter(o.get('paysalpha2issn') for o in issn_objs if o.get('paysalpha2issn'))
        lab = cc.most_common(1)[0][0] if cc else ''
        code = C.code(lab) if lab else None
        th = sorted(member.get(t['id'], set()))
        links = t.get('liens') or []
        recs.append({'t': t, 'j': j, 'p': p, 'label': lab, 'code': code or '', 'themes': th,
                     'theme_names': ' | '.join(path(x) for x in th),
                     'theme_leaves': ' | '.join(themes[x]['nom'] for x in th if x in themes),
                     'qid': ext_id(links, r'wikidata\.org/wiki/(Q\d+)'), 'oa': ext_id(links, r'openalex\.org/sources/(S\d+)'),
                     'latindex': ext_id(links, r'latindex\.org/latindex/ficha/(\d+)')})
    votes = defaultdict(Counter)
    for x in recs:
        cs = {anch[s] for s in x['j'] if s in anch}
        if x['code'] and len(cs) == 1:
            c = next(iter(cs)); votes[x['label']]['agree' if C.compatible(x['code'], c) else 'dis:' + c] += 1
    low = {l for l, v in votes.items() if sum(v.values()) >= a.min_votes and v['agree'] / sum(v.values()) < a.min_agree}
    a.enrich_out.mkdir(parents=True)
    with (a.enrich_out / 'mirabel_country_labels.csv').open('w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh); w.writerow(['label', 'votes', 'agree', 'agreement', 'demoted_to_hint', 'disagreements'])
        for l, v in sorted(votes.items(), key=lambda kv: -sum(kv[1].values())):
            tot = sum(v.values())
            w.writerow([l, tot, v['agree'], round(v['agree'] / tot, 3), int(l in low),
                        ' '.join(f'{k[4:]}:{n}' for k, n in v.most_common() if k != 'agree')[:200]])
    with (a.enrich_out / 'mirabel_themes.csv').open('w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh); w.writerow(['theme_id', 'parent_id', 'name', 'path', 'titles'])
        for tid, t in sorted(themes.items()): w.writerow([tid, t.get('parentid'), t.get('nom'), path(tid), tcount[tid]])

    def row(x, scope, rid, extra=''):
        t = x['t']
        basis = ('mirabel_issn_country_low_agreement' if x['label'] in low else 'mirabel_issn_country') if x['code'] else ''
        ds, df = str(t.get('datedebut') or ''), str(t.get('datefin') or '')
        st = '; '.join(f'{k}={v}' for k, v in [('mirabel_revue', t.get('revueid')), ('mirabel_titre', t.get('id')),
                                                ('obsolete_by', t.get('obsoletepar')), ('themes', x['theme_names']),
                                                ('langues', ','.join(t.get('langues') or [])), ('periodicite', t.get('periodicite')),
                                                ('wikidata', x['qid']), ('openalex', x['oa']), ('latindex', x['latindex']),
                                                ('labels', ','.join(t.get('labellisation') or []))] if v)
        title = ' '.join(filter(None, [t.get('prefixe'), t.get('titre')])).strip()
        return {'source': 'mirabel', 'record_id': rid, 'title': title,
                'issn': ';'.join(x['j'] + (x['p'] if scope != 'enrichment_only' else [])),
                'country': x['code'].replace('HIST:', ''), 'country_basis': basis,
                'publisher': ' | '.join(t.get('editeurs') or []),
                'start_year': (YEAR.match(ds).group(1) if YEAR.match(ds) else ''),
                'end_year': (YEAR.match(df).group(1) if YEAR.match(df) else ''),
                'status': st + extra, 'scope_basis': scope}

    rows = [row(x, 'enrichment_only', f'titre{x["t"]["id"]}') for x in recs if x['j']]
    with (a.enrich_out / 'extra_mirabel.csv').open('w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)

    prof = json.loads(a.profiles.read_text(encoding='utf-8'))['disciplines']
    folded = [(fold(x['t'].get('titre')), fold(x['theme_leaves'])) for x in recs]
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
        out = []; c = Counter()
        for x, (tt, th) in zip(recs, folded):
            ht = kw.search(tt) if kw else None
            hh = kw.search(th) if kw else None
            if not (ht or hh) or (ex and ex.search(tt)): continue
            if set(x['j']) & have: c['already_in_universe'] += 1; continue
            via = 'title+theme' if ht and hh else 'title' if ht else 'theme'
            c[via] += 1; c['real_issn' if x['j'] else 'no_issn'] += 1
            out.append(row(x, 'mirabel_scope_review', f'revue{x["t"]["revueid"]}', f'; match={via}:{(ht or hh).group(0)}'))
        o = a.review_out / disc; o.mkdir(parents=True)
        with (o / 'extra_mirabel_review.csv').open('w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(out)
        rev[disc] = {'review_rows': len(out), **c}

    inmap = set()
    with gzip.open(a.journals, 'rt', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh): inmap.update(s for s in r['issns'].split(';') if s)
    ag = sum(v['agree'] for v in votes.values()); al = sum(sum(v.values()) for v in votes.values())
    summary = {'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'raw': str(a.raw),
               'titles': len(titles), 'revues': len({x['t']['revueid'] for x in recs}), 'themes': len(themes),
               'titles_with_themes': len(member), 'titles_with_real_issn': sum(bool(x['j']) for x in recs),
               'titles_matching_map_issn': sum(1 for x in recs if set(x['j']) & inmap),
               'titles_with_country': sum(bool(x['code']) for x in recs),
               'titles_with_start_year': sum(bool(YEAR.match(str(x['t'].get('datedebut') or ''))) for x in recs),
               'titles_with_wikidata': sum(bool(x['qid']) for x in recs), 'titles_with_openalex': sum(bool(x['oa']) for x in recs),
               'titles_with_latindex': sum(bool(x['latindex']) for x in recs),
               'country_agreement_with_anchored': {'agree': ag, 'votes': al, 'share': round(ag / al, 4) if al else None},
               'labels_demoted_to_hint': sorted(low), 'enrichment_rows': len(rows), 'review_by_discipline': rev,
               'disciplines_missing_universe': missing, 'licence': 'Licence Ouverte (Etalab) — source: Mir@bel',
               'network_requests': 0, 'automatic_merges': 0}
    for o in (a.enrich_out, a.review_out):
        (o / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k not in ('review_by_discipline', 'disciplines_missing_universe')}, indent=1, ensure_ascii=False))
    print(json.dumps({'review_rows_total': sum(v['review_rows'] for v in rev.values()),
                      'top': sorted(((v['review_rows'], d) for d, v in rev.items()), reverse=True)[:12]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
