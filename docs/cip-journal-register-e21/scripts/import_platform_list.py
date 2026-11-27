#!/usr/bin/env python3
"""CJ7 (r5): a platform journal list normalized by harvest_south.py (AJOL, DergiPark, J-STAGE) -> --extra CSVs. No network.

Input: journals.csv (record_id, title, title_alt, issns, country_label, publisher, start_year, end_year, subjects, url,
status). Output layout is the KBART one, so build_all_disciplines.sh picks it up with its existing glob
"$X"/kbart/*/$disc/extra_*.csv:
  <out>/<disc>/extra_<source>.csv         scope_basis enrichment_only: rows whose checksum-valid ISSNs occur in that
                                          discipline's universe (identity ISSNs, column issns).
  <out>/<disc>/extra_<source>_review.csv  scope_basis <source>_title_scope_review: journals not in that universe whose
                                          title (or alternative title) matches the discipline's profile keywords;
                                          with --subject-review also the platform's own subject labels (status says
                                          title_match= or subject_match=). Includes rows without ISSN.

Country: the list's country label (AJOL country page, J-STAGE Japanese contact address) or, with --platform-country,
the platform's country for every journal (DergiPark). Checked against journals already ANCHORED in the current map
(--journals): labels with >= --min-votes votes and < --min-agree agreement are demoted (basis <...>_low_agreement).
Bases: <source>_country, or <source>_platform_country with --platform-country. Add a basis to ACCEPT in
build_all_disciplines.sh only after reading <out>/country_labels.csv. start_year only when the platform states the
founding year (DergiPark "Founded"); platform coverage dates stay in status.
r5 (2026-11-06): SciELO thematic areas (v441: Applied Social Sciences, Human Sciences, Linguistics Letters and Arts...)
treated like CNPq top areas (563 sociology candidates came from "Applied Social Sciences"); SciELO country typos aliased.
r4 (2026-11-04): bare CNPq top-level area names also skipped (620 sociology candidates came from "Ciencias sociais
aplicadas" written without the CNPQ:: path). harvest_south r4 no longer puts Qualis areas in subjects ("... Ciencias
Contabeis e Turismo" made 341 business journals tourism candidates).
r3 (2026-11-04): --subject-review matches only the leaf of hierarchical subjects (Miguilim CNPq paths gave 1,025
sociology and ~1,400 arts candidates from the top-level areas alone).
r2 (2026-11-04): HTML entities in titles decoded; --mask-terms (on J-STAGE "Society of Japan" made every title an East
Asian studies candidate: 1,249 of 2,641 review rows).
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, html, json, re, sys, time, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from build_anthropology_universe import Countries, clean_issns  # noqa: E402

FIELDS = ['source', 'record_id', 'title', 'issn', 'country', 'country_basis', 'publisher', 'start_year', 'end_year',
          'status', 'scope_basis']
RXH = re.compile(r'\d{4}-\d{3}[\dX]')
ALIASES = {'congo, democratic republic': 'CD', 'egypt, arab rep.': 'EG', 'gambia, the': 'GM',
           'bogota': 'CO', 'colombioa': 'CO', 'colomcia': 'CO', 'federacion de rusia': 'RU'}   # last three: typos in SciELO v310 (r5)
csv.field_size_limit(sys.maxsize)
# CNPq "grandes areas" (Miguilim writes some subjects as the bare top-level name): never used for review matching
TOP_AREAS = {'ciencias agrarias', 'ciencias biologicas', 'ciencias da saude', 'ciencias exatas e da terra', 'ciencias humanas',
             'ciencias sociais aplicadas', 'engenharias', 'linguistica, letras e artes', 'multidisciplinar', 'outros',
             # SciELO thematic areas (v441), same level as the CNPq "grandes areas" (r5)
             'applied social sciences', 'human sciences', 'linguistics, letters and arts', 'health sciences',
             'agricultural sciences', 'biological sciences', 'engineering', 'exact and earth sciences'}


def fold(s):
    s = unicodedata.normalize('NFKD', html.unescape(s or ''))
    return ''.join(c for c in s if not unicodedata.combining(c)).casefold().strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--list', type=Path, required=True, help='journals.csv written by harvest_south.py')
    ap.add_argument('--source', required=True, help='slug: ajol, dergipark, jstage')
    ap.add_argument('--journals', type=Path, required=True, help='crossref_coverage_map journals.csv.gz of the current map')
    ap.add_argument('--prefix', required=True, help='universe prefix, e.g. $D/universe-20261101-e13')
    ap.add_argument('--profiles', type=Path, default=BASE / 'discipline_profiles.json')
    ap.add_argument('--country-ref', type=Path, default=BASE / 'country_reference.json')
    ap.add_argument('--platform-country', default='', help='ISO2 country of the platform, used for every journal')
    ap.add_argument('--subject-review', action='store_true', help='also match the platform subject labels')
    ap.add_argument('--mask-terms', default='', help='regex blanked out of titles before keyword matching, e.g. the '
                    'platform country name on a single-country platform (J-STAGE: "japan|japanese|nippon|nihon")')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--min-votes', type=int, default=10)
    ap.add_argument('--min-agree', type=float, default=0.85)
    a = ap.parse_args()
    if a.out.exists(): sys.exit(f'Output exists; choose a new path: {a.out}')
    if not re.fullmatch(r'[a-z][a-z0-9_]{1,30}', a.source): sys.exit('--source must be a short lowercase slug')
    C = Countries(a.country_ref)
    basis0 = f'{a.source}_platform_country' if a.platform_country else f'{a.source}_country'
    recs = []
    with a.list.open(encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh):
            j, p, bad = clean_issns([r.get('issns', '')])
            lab = a.platform_country or (r.get('country_label') or '').strip()
            code = (C.code(lab) or ALIASES.get(fold(lab), '')) if lab else ''
            st = '; '.join(x for x in [r.get('status', ''), 'url=' + r['url'] if r.get('url') else '',
                                       'subjects=' + r['subjects'][:300] if r.get('subjects') else '',
                                       'invalid_issn=' + ','.join(bad) if bad else ''] if x)
            sy = (r.get('start_year') or '').strip()
            recs.append({'rid': r['record_id'], 'title': html.unescape(r.get('title') or '').strip(), 'alt': html.unescape(r.get('title_alt') or '').strip(),
                         'j': j, 'p': p, 'label': lab, 'code': code.replace('HIST:', '') if code else '',
                         'pub': (r.get('publisher') or '').strip(), 'sy': sy if re.fullmatch(r'1[5-9]\d\d|20[0-2]\d', sy) else '',
                         'subj': r.get('subjects') or '', 'status': st})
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
    a.out.mkdir(parents=True)
    with (a.out / 'country_labels.csv').open('w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh); w.writerow(['label', 'records', 'code', 'votes', 'agree', 'agreement', 'demoted', 'disagreements'])
        for lab, n in n_lab.most_common():
            v = votes.get(lab, Counter()); tot = sum(v.values()); ag = v['agree']
            code = next((x['code'] for x in recs if x['label'] == lab and x['code']), '')
            dem = bool(code) and tot >= a.min_votes and ag / tot < a.min_agree
            if dem: low.add(lab)
            w.writerow([lab, n, code, tot, ag, round(ag / tot, 3) if tot else '', int(dem),
                        ' '.join(f'{k[4:]}:{c}' for k, c in v.most_common() if k != 'agree')[:300]])

    def row(x, scope, extra='', with_p=False):
        return {'source': a.source, 'record_id': x['rid'], 'title': x['title'], 'issn': ';'.join(x['j'] + (x['p'] if with_p else [])),
                'country': x['code'], 'country_basis': (basis0 + ('_low_agreement' if x['label'] in low else '')) if x['code'] else '',
                'publisher': x['pub'], 'start_year': x['sy'], 'end_year': '',
                'status': x['status'] + (f'; title_alt={x["alt"]}' if x['alt'] else '') + extra, 'scope_basis': scope}

    prof = json.loads(a.profiles.read_text(encoding='utf-8'))['disciplines']
    mask = re.compile(a.mask_terms, re.I) if a.mask_terms else None
    mk = lambda t: mask.sub(' ', t) if mask else t
    # hierarchical subjects ("CNPQ::Ciencias humanas::Antropologia"): match only the leaf, otherwise every journal under
    # "Linguistica, letras e artes" or "Ciencias sociais aplicadas" becomes an arts / sociology candidate (r3)
    def leaf(s):
        out = []
        for p in re.split(r';\s*', s or ''):
            parts = [x for x in p.split('::') if x and x.upper() != 'CNPQ']
            if not parts: continue
            if '::' in p and len(parts) < 2: continue      # top-level area only (e.g. CNPQ::Ciencias humanas): too broad
            if fold(parts[-1]) in TOP_AREAS: continue        # the same top-level areas written without the CNPQ:: path
            out.append(parts[-1])
        return '; '.join(out)
    ft = [(mk(fold(x['title'])), mk(fold(x['alt'])), fold(leaf(x['subj']))) for x in recs]
    by_disc, missing, in_any = {}, [], set()
    for disc, v in prof.items():
        f = Path(f'{a.prefix}-{disc}') / 'universe_clusters.csv'
        if not f.is_file(): missing.append(disc); continue
        have = set()
        with f.open(encoding='utf-8-sig', newline='') as fh:
            for r in csv.DictReader(fh):
                s = RXH.findall((r.get('issns') or '').upper())
                if r.get('universe_status') == 'in_universe_candidate': in_any.update(s); have.update(s)   # review clusters stay candidates (2026-11-08)
        kw = re.compile(v['keywords'], re.I) if v.get('keywords') else None
        ex = re.compile(v['exclude'], re.I) if v.get('exclude') else None
        rk = re.compile(v['review_keywords'], re.I) if v.get('review_keywords') else None
        enr, rev, c = [], [], Counter()
        for x, (t, t2, sj) in zip(recs, ft):
            if set(x['j']) & have: enr.append(row(x, 'enrichment_only')); continue
            hit, how = None, ''
            for txt, lab in ((t, 'title_match'), (t2, 'title_match')) + (((sj, 'subject_match'),) if a.subject_review else ()):
                if not txt or (ex and ex.search(txt) and lab == 'title_match'): continue
                m = (kw and kw.search(txt)) or (rk and rk.search(txt))
                if m: hit, how = m, lab; break
            if not hit: continue
            c[how] += 1
            rev.append(row(x, f'{a.source}_title_scope_review', f'; {how}={hit.group(0)}', with_p=True))
        o = a.out / disc; o.mkdir()
        for name, rs in ((f'extra_{a.source}.csv', enr), (f'extra_{a.source}_review.csv', rev)):
            with (o / name).open('w', newline='', encoding='utf-8') as fh:
                w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(rs)
        by_disc[disc] = {'attach': len(enr), 'review': len(rev), **c}

    ag = sum(v['agree'] for v in votes.values()); al = sum(sum(v.values()) for v in votes.values())
    summary = {'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'source': a.source,
               'list': str(a.list), 'list_sha256': hashlib.sha256(a.list.read_bytes()).hexdigest(), 'universe_prefix': a.prefix,
               'journals': len(recs), 'with_real_issn': sum(bool(x['j']) for x in recs),
               'in_some_universe': sum(1 for x in recs if set(x['j']) & in_any),
               'with_issn_not_in_any_universe': sum(1 for x in recs if x['j'] and not set(x['j']) & in_any),
               'with_country': sum(bool(x['code']) for x in recs), 'country_basis': basis0,
               'country_agreement_with_anchored': {'agree': ag, 'votes': al, 'share': round(ag / al, 4) if al else None},
               'labels_demoted': sorted(low), 'labels_unmapped': sorted(l for l in n_lab if l and not any(x['code'] for x in recs if x['label'] == l)),
               'low_agreement_rule': f'>= {a.min_votes} votes and < {a.min_agree:.0%} agreement',
               'subject_review': a.subject_review, 'mask_terms': a.mask_terms, 'profiles': str(a.profiles),
               'attach_rows_total': sum(v['attach'] for v in by_disc.values()),
               'review_rows_total': sum(v['review'] for v in by_disc.values()),
               'review_top': sorted(((v['review'], d) for d, v in by_disc.items()), reverse=True)[:12],
               'by_discipline': by_disc, 'disciplines_missing_universe': missing, 'network_requests': 0, 'automatic_merges': 0}
    (a.out / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k not in ('by_discipline', 'disciplines_missing_universe')},
                     indent=1, ensure_ascii=False))


if __name__ == '__main__':
    main()
