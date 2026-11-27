#!/usr/bin/env python3
"""CJ7: Nordic national journal registers -> --extra CSVs. No network.

--format kanalregister  Norwegian register (HK-dir Kanalregister, "Searchresults.xlsx"): id, navn, navn_en,
                        tidsskriftISSNP, tidsskriftISSNE, land_id (numeric, no published code table), utgiver,
                        npi_fagfelt_org_id, uhrNivaa_id (level 0/1/2/X), nedlagt (ceased year), spraak_spraak_id, oa_*.
--format jufo           Finnish Publication Forum export (jfp-export.csv): ISO2 country_code, start/end years, level;
                        only 'Series' rows (book publishers and conferences skipped).

Country codes that are numeric are decoded by votes, like ERIH PLUS: records whose ISSN belongs to a journal already
ANCHORED in the current map (--journals) vote code -> country; a code is confirmed with >= --min-votes votes and
>= --min-agree agreement (basis <source>_country). Unconfirmed codes give no country (raw code kept in status).
Country names / ISO codes (JUFO) are mapped with the country reference and vote-checked; labels with >= --min-votes
votes and < --min-name-agree agreement give no country (JUFO 2026-11: CN 64% — Taiwanese journals labelled CN —, HK, PK).

Outputs, never admitting a journal by themselves:
1. <enrich-out>/extra_<source>.csv  scope_basis enrichment_only (rows with >= 1 valid ISSN); split per discipline
   with split_enrichment.py --routes <source> (kanalregister / jufo).
2. <review-out>/<discipline>/extra_<source>_review.csv  scope_basis <source>_title_scope_review: titles not in that
   discipline's universe whose title matches the discipline's profile keywords.
Level, national field id, OA flags, language are kept in status as information; never used to assign disciplines.
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, json, re, sys, time, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from build_anthropology_universe import Countries, clean_issns  # noqa: E402
from harvest_group1_routes import read_table, pick  # noqa: E402

FIELDS = ['source', 'record_id', 'title', 'issn', 'country', 'country_basis', 'publisher', 'start_year', 'end_year',
          'status', 'scope_basis']
RXH = re.compile(r'\d{4}-\d{3}[\dX]')
YEAR = re.compile(r'^(1[5-9]\d\d|20[0-2]\d)')
csv.field_size_limit(sys.maxsize)


def fold(s):
    s = unicodedata.normalize('NFKD', s or '')
    return ''.join(c for c in s if not unicodedata.combining(c)).casefold().strip()


def rows_kanalregister(path):
    for r in read_table(path, 1):
        yield {'rid': r.get('id', ''), 'title': r.get('navn_en') or r.get('navn', ''), 'alt': r.get('navn', ''),
               'issn': ' '.join(filter(None, [r.get('tidsskriftISSNP'), r.get('tidsskriftISSNE'), r.get('issn_cdrom')])),
               'country_raw': r.get('land_id', ''), 'publisher': r.get('utgiver', ''), 'start': '',
               'end': r.get('nedlagt', ''),
               'info': {'level': r.get('uhrNivaa_id', ''), 'npi_field': r.get('npi_fagfelt_org_id', ''),
                        'lang_id': r.get('spraak_spraak_id', ''), 'oa_doaj': r.get('oa_doaj', ''), 'url': r.get('url', '')}}


def rows_jufo(path):
    """JUFO export columns: Jufo_ID, Name, Other_Title, ISSNL, ISSN1, ISSN2, country_code (ISO2 or 'empty'), Publisher,
    Year_Start, Year_End, Level, panels, Type_en (Series / Book publisher / Conference), Discipline_Norway,
    Discipline_Scopus, isScientific, openalex_id. Only Type_en == Series rows are read."""
    for r in read_table(path, 1):
        if (r.get('Type_en') or '').strip() != 'Series': continue
        cc = (r.get('country_code') or '').strip()
        yield {'rid': r.get('Jufo_ID', ''), 'title': r.get('Name', ''), 'alt': r.get('Other_Title', ''),
               'issn': ' '.join(filter(None, [r.get('ISSN1'), r.get('ISSN2'), r.get('ISSNL')])),
               'country_raw': '' if cc.lower() in ('', 'empty') else cc, 'publisher': r.get('Publisher', ''),
               'start': r.get('Year_Start', ''), 'end': r.get('Year_End', ''),
               'info': {'level': r.get('Level', ''), 'panel': r.get('panels', ''), 'npi_field': r.get('Discipline_Norway', ''),
                        'scopus_fields': (r.get('Discipline_Scopus') or '')[:120], 'scientific': r.get('isScientific', ''),
                        'lang': r.get('lang_code3', ''), 'openalex': (r.get('openalex_id') or '').rsplit('/', 1)[-1]}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--input', type=Path, required=True)
    ap.add_argument('--format', choices=['kanalregister', 'jufo'], required=True)
    ap.add_argument('--journals', type=Path, required=True)
    ap.add_argument('--prefix', required=True)
    ap.add_argument('--profiles', type=Path, default=BASE / 'discipline_profiles.json')
    ap.add_argument('--country-ref', type=Path, default=BASE / 'country_reference.json')
    ap.add_argument('--enrich-out', type=Path, required=True)
    ap.add_argument('--review-out', type=Path, required=True)
    ap.add_argument('--min-votes', type=int, default=10)
    ap.add_argument('--min-agree', type=float, default=0.9)
    ap.add_argument('--min-name-agree', type=float, default=0.85, help='country names/ISO codes below this agreement -> no country (e.g. JUFO CN for Taiwanese journals)')
    a = ap.parse_args()
    for o in (a.enrich_out, a.review_out):
        if o.exists(): sys.exit(f'Output exists; choose a new path: {o}')
    src = a.format
    C = Countries(a.country_ref)
    recs = []
    for x in (rows_kanalregister(a.input) if src == 'kanalregister' else rows_jufo(a.input)):
        x['j'], x['p'], _ = clean_issns([x['issn']])
        raw = (x['country_raw'] or '').strip()
        x['raw'] = raw
        x['named'] = (C.code(raw) or '') if raw and not raw.isdigit() else ''
        recs.append(x)
    if recs and not any(x['title'] for x in recs): sys.exit('No titles read: check the column names of the input')
    anch = {}
    with gzip.open(a.journals, 'rt', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh):
            if r['country_status'] == 'anchored' and r['country_code']:
                for s in r['issns'].split(';'):
                    if s: anch[s] = r['country_code']
    votes = defaultdict(Counter)
    for x in recs:
        cs = {anch[s] for s in x['j'] if s in anch}
        if x['raw'] and len(cs) == 1: votes[x['raw']][next(iter(cs))] += 1
    decoded, low = {}, set()
    a.enrich_out.mkdir(parents=True)
    with (a.enrich_out / f'{src}_country_codes.csv').open('w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh); w.writerow(['code', 'records', 'named_as', 'votes', 'top', 'top_votes', 'agreement', 'decision', 'all_votes'])
        n_raw = Counter(x['raw'] for x in recs if x['raw'])
        named = {x['raw']: x['named'] for x in recs if x['named']}
        for code, n in n_raw.most_common():
            v = votes.get(code, Counter()); tot = sum(v.values())
            top, tv = v.most_common(1)[0] if v else ('', 0)
            if code in named:   # a country name: accept the mapping unless the votes clearly contradict it
                agree = sum(c for k, c in v.items() if C.compatible(k, named[code]))
                dec = 'name_low_agreement' if tot >= a.min_votes and agree / tot < a.min_name_agree else 'name_mapped'
                if dec == 'name_mapped': decoded[code] = named[code]
                else: low.add(code)
            else:
                dec = 'confirmed' if tot >= a.min_votes and tv / tot >= a.min_agree else 'unconfirmed'
                if dec == 'confirmed': decoded[code] = top
            w.writerow([code, n, named.get(code, ''), tot, top, tv, round(tv / tot, 3) if tot else '', dec,
                        ' '.join(f'{k}:{c}' for k, c in v.most_common(6))])

    def row(x, scope, extra=''):
        cc = decoded.get(x['raw'], '')
        info = '; '.join(f'{k}={v}' for k, v in x['info'].items() if v)
        st = f'{src}_id={x["rid"]}; country_raw={x["raw"]}' + (f'; {info}' if info else '') + extra
        if x['p']: st += '; placeholder_issn=' + ','.join(x['p'])
        return {'source': src, 'record_id': x['rid'], 'title': x['title'],
                'issn': ';'.join(x['j'] + (x['p'] if scope != 'enrichment_only' else [])),
                'country': cc.replace('HIST:', ''), 'country_basis': f'{src}_country' if cc else '',
                'publisher': x['publisher'], 'start_year': YEAR.match(x['start']).group(1) if YEAR.match(x['start'] or '') else '',
                'end_year': YEAR.match(x['end']).group(1) if YEAR.match(x['end'] or '') else '', 'status': st, 'scope_basis': scope}

    rows = [row(x, 'enrichment_only') for x in recs if x['j']]
    with (a.enrich_out / f'extra_{src}.csv').open('w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
    prof = json.loads(a.profiles.read_text(encoding='utf-8'))['disciplines']
    folded = [fold(x['title'] + ' | ' + x['alt']) for x in recs]
    rev, missing = {}, []
    for disc, v in prof.items():
        f = Path(f'{a.prefix}-{disc}') / 'universe_clusters.csv'
        if not f.is_file(): missing.append(disc); continue
        have = set()
        with f.open(encoding='utf-8-sig', newline='') as fh:
            for r in csv.DictReader(fh):   # only journals IN the universe; review clusters stay candidates (2026-11-08)
                if r.get('universe_status') == 'in_universe_candidate': have.update(RXH.findall(((r.get('issns') or '') + ' ' + (r.get('issns_enrichment') or '')).upper()))
        kw = re.compile(v['keywords'], re.I) if v.get('keywords') else None
        ex = re.compile(v['exclude'], re.I) if v.get('exclude') else None
        out = []
        for x, t in zip(recs, folded):
            hit = kw.search(t) if kw else None
            if not hit or (ex and ex.search(t)) or (set(x['j']) & have): continue
            out.append(row(x, f'{src}_title_scope_review', f'; title_match={hit.group(0)}'))
        o = a.review_out / disc; o.mkdir(parents=True)
        with (o / f'extra_{src}_review.csv').open('w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(out)
        rev[disc] = len(out)
    inmap = set()
    with gzip.open(a.journals, 'rt', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh): inmap.update(s for s in (r['issns'] + ';' + r.get('issns_enrichment', '')).split(';') if s)
    ok = [c for c in decoded]
    ag = sum(sum(c for k, c in votes[code].items() if C.compatible(k, decoded[code])) for code in ok)
    al = sum(sum(votes[code].values()) for code in ok)
    summary = {'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'source': src, 'input': str(a.input),
               'input_sha256': hashlib.sha256(a.input.read_bytes()).hexdigest(), 'records': len(recs),
               'records_with_issn': sum(bool(x['j']) for x in recs), 'records_in_map': sum(1 for x in recs if set(x['j']) & inmap),
               'records_ceased': sum(1 for x in recs if YEAR.match(x['end'] or '')),
               'country_codes': len({x['raw'] for x in recs if x['raw']}), 'codes_decoded': len(decoded),
               'records_with_decoded_country': sum(1 for x in recs if x['raw'] in decoded),
               'agreement_of_decoded_codes': round(ag / al, 4) if al else None, 'labels_low_agreement': sorted(low),
               'decode_rule': f'numeric codes: >= {a.min_votes} votes and >= {a.min_agree:.0%}',
               'enrichment_rows': len(rows), 'review_rows_total': sum(rev.values()),
               'review_top': sorted(((n, d) for d, n in rev.items()), reverse=True)[:12],
               'disciplines_missing_universe': missing, 'network_requests': 0, 'automatic_merges': 0}
    for o in (a.enrich_out, a.review_out):
        (o / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'disciplines_missing_universe'}, indent=1, ensure_ascii=False))


if __name__ == '__main__':
    main()
