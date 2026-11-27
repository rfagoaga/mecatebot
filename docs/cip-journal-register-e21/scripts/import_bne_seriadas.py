#!/usr/bin/env python3
"""CJ7: BNE open-data set "Prensa y revistas" (seriadas-XML.zip -> ser/seriadas-XML.xml, edition 2025-03-31) -> --extra CSVs.
No network.

The BNE file is a converted (not MARC) XML: <list><item><id>..</id><pais_de_publicacion>España</pais_de_publicacion>
<fecha_de_publicacion>1870</fecha_de_publicacion><issn>..</issn><titulo_clave>..</titulo_clave><titulo>..</titulo>
<lugar_de_publicacion>..</lugar_de_publicacion><cdu>..</cdu><tema>..</tema>...</item>. It is NOT well-formed XML
(unescaped & and <), so items and fields are read with a strict tag regex (<tag>value</tag>, known lowercase tag
names) and entities unescaped. pais_de_publicacion is the country of publication recorded by BNE cataloguers
(MARC 008/15-17 rendered as a Spanish name) -> basis catalogue_place_of_publication; fecha_de_publicacion is 008/07-10
(first date) -> start_year when it is 4 digits ("198u" kept in status only).

Country names are mapped with the project country reference (name_to_code) plus a short documented alias table for
BNE labels it lacks. Each label is then checked against journals already ANCHORED in the current map
(--journals): a label with >= --min-votes votes and < --min-agree agreement is demoted to hint
(basis bne_country_low_agreement), same rule as extract_catalogue_places.py. Table written for audit.

Outputs, never admitting a journal by themselves (same design as import_ccpp_es.py):
1. <enrich-out>/extra_bne_seriadas.csv  scope_basis enrichment_only, records with >= 1 checksum-valid non-99xx ISSN.
   Split per discipline with split_enrichment.py --routes bne-seriadas.
2. <review-out>/<discipline>/extra_bne_seriadas_review.csv  scope_basis bne_title_scope_review (-> scope_review_candidate):
   records not already in that discipline's universe whose title (titulo / titulo_clave) matches the discipline's
   profile keywords (accent-insensitive; 'exclude' respected). Includes records without ISSN.
status keeps: bne id, id_symphony, place, CDU, subject headings, language, raw date, numbering.
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, html, json, re, sys, time, unicodedata, zipfile
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from build_anthropology_universe import Countries, clean_issns  # noqa: E402

FIELDS = ['source', 'record_id', 'title', 'issn', 'country', 'country_basis', 'publisher', 'start_year', 'end_year',
          'status', 'scope_basis']
ITEM = re.compile(r'<item>(.*?)</item>', re.S)
FLD = re.compile(r'<([a-z_]+)>(.*?)</\1>', re.S)
RXH = re.compile(r'\d{4}-\d{3}[\dX]')
# BNE labels missing from the country reference (checked by votes like every other label)
ALIASES = {'federacion rusa': 'RU', 'china (republica: 1949- )': 'CN', 'serbia y montenegro': 'CSXX',
           'congo (republica democratica)': 'CD', 'alemania oriental': 'DDDE', 'costa de marfil': 'CI',
           'georgia (republica)': 'GE', 'armenia (republica)': 'AM', 'antillas neerlandesas': 'ANHH',
           'islas bermudas': 'BM', 'timor portugues': 'TPTL', 'islas varias del reino unido': 'GB'}
csv.field_size_limit(sys.maxsize)


def fold(s):
    s = unicodedata.normalize('NFKD', s or '')
    return ''.join(c for c in s if not unicodedata.combining(c)).casefold().strip()


def read_items(path: Path):
    if path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as z:
            name = [n for n in z.namelist() if n.lower().endswith('.xml')][0]
            text = z.read(name).decode('utf-8')
    else:
        text = path.read_text(encoding='utf-8')
    for m in ITEM.finditer(text):
        d = {}
        for t, v in FLD.findall(m.group(1)):
            d.setdefault(t, html.unescape(v).strip())
        yield d


def clean_title(t):
    return re.sub(r'\s*::?\s+', ': ', t or '').strip(' .:/;')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--xml', type=Path, required=True, help='seriadas-XML.zip or the extracted .xml')
    ap.add_argument('--journals', type=Path, required=True, help='crossref_coverage_map journals.csv.gz of the current map')
    ap.add_argument('--prefix', required=True, help='universe prefix, e.g. $D/universe-20261101-e6')
    ap.add_argument('--profiles', type=Path, default=BASE / 'discipline_profiles.json')
    ap.add_argument('--country-ref', type=Path, default=BASE / 'country_reference.json')
    ap.add_argument('--enrich-out', type=Path, required=True)
    ap.add_argument('--review-out', type=Path, required=True)
    ap.add_argument('--min-votes', type=int, default=10)
    ap.add_argument('--min-agree', type=float, default=0.5)
    a = ap.parse_args()
    for o in (a.enrich_out, a.review_out):
        if o.exists(): sys.exit(f'Output exists; choose a new path: {o}')
    C = Countries(a.country_ref)
    t0 = time.time()
    recs = list(read_items(a.xml))
    print(f'{len(recs)} BNE serial records ({time.time() - t0:.0f}s)', file=sys.stderr)

    def label_code(p):
        if not p: return None
        if re.fullmatch(r'[a-z0-9#]{1,3}', p):   # stray codes (fre, por, spa...): only explicit MARC country codes count;
            return C.marc.get(p)                 # C.code would read e.g. 'fra'/'spa' as MARC state codes (-> AU)
        c = C.code(p)
        if c: return c
        al = ALIASES.get(fold(p))
        return C.code(al) if al else None

    anch = {}
    with gzip.open(a.journals, 'rt', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh):
            if r['country_status'] == 'anchored' and r['country_code']:
                for s in r['issns'].split(';'):
                    if s: anch[s] = r['country_code']
    for x in recs:
        x['_j'], x['_p'], _ = clean_issns([x.get('issn', '')])
        x['_label'] = x.get('pais_de_publicacion', '')
        x['_code'] = label_code(x['_label'])
    votes = defaultdict(Counter); n_lab = Counter(x['_label'] for x in recs)
    for x in recs:
        cs = {anch[s] for s in x['_j'] if s in anch}
        if x['_code'] and len(cs) == 1:
            votes[x['_label']]['agree' if C.compatible(x['_code'], next(iter(cs))) else 'disagree:' + next(iter(cs))] += 1
    low = set()
    a.enrich_out.mkdir(parents=True)
    with (a.enrich_out / 'bne_country_labels.csv').open('w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh); w.writerow(['label', 'records', 'code', 'votes', 'agree', 'agreement', 'demoted_to_hint', 'disagreements'])
        for lab, n in n_lab.most_common():
            v = votes.get(lab, Counter()); tot = sum(v.values()); ag = v['agree']
            code = label_code(lab) or ''
            dem = bool(code) and tot >= a.min_votes and ag / tot < a.min_agree
            if dem: low.add(lab)
            w.writerow([lab, n, code, tot, ag, round(ag / tot, 3) if tot else '', int(dem),
                        ' '.join(f'{k.split(":")[1]}:{c}' for k, c in v.most_common() if k != 'agree')[:200]])

    def row(x, scope, extra_status=''):
        code = x['_code'] or ''
        basis = ('bne_country_low_agreement' if x['_label'] in low else 'catalogue_place_of_publication') if code else ''
        fy = x.get('fecha_de_publicacion', '')
        st = '; '.join(f'{k}={v}' for k, v in [('bne', x.get('id', '')), ('symphony', x.get('id_symphony', '')),
                                                ('pais', x['_label']), ('place', x.get('lugar_de_publicacion', '')),
                                                ('date1', fy), ('cdu', x.get('cdu', '')), ('tema', x.get('tema', '')),
                                                ('lengua', x.get('lengua_principal', '')),
                                                ('numeracion', x.get('fechas_y_numeracion', ''))] if v)
        if x['_p']: st += '; bne_placeholder_issn=' + ','.join(x['_p'])
        return {'source': 'bne_seriadas', 'record_id': x.get('id', ''), 'title': clean_title(x.get('titulo_clave') or x.get('titulo', '')),
                'issn': ';'.join(x['_j'] + x['_p']) if scope != 'enrichment_only' else ';'.join(x['_j']),
                'country': code.replace('HIST:', ''), 'country_basis': basis, 'publisher': x.get('editorial', ''),
                'start_year': fy if re.fullmatch(r'1[5-9]\d\d|20[0-2]\d', fy) else '', 'end_year': '',
                'status': st + extra_status, 'scope_basis': scope}

    rows = [row(x, 'enrichment_only') for x in recs if x['_j']]
    with (a.enrich_out / 'extra_bne_seriadas.csv').open('w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)

    prof = json.loads(a.profiles.read_text(encoding='utf-8'))['disciplines']
    folded = [fold((x.get('titulo', '') + ' | ' + x.get('titulo_clave', ''))) for x in recs]
    rev = {}; missing = []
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
            if set(x['_j']) & have: c['already_in_universe'] += 1; continue
            c['real_issn' if x['_j'] else 'placeholder_only' if x['_p'] else 'no_issn'] += 1
            out.append(row(x, 'bne_title_scope_review', f'; title_match={hit.group(0)}'))
        o = a.review_out / disc; o.mkdir(parents=True)
        with (o / 'extra_bne_seriadas_review.csv').open('w', newline='', encoding='utf-8') as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(out)
        rev[disc] = {'review_rows': len(out), **c}

    agree = Counter()
    for x in recs:
        cs = {anch[s] for s in x['_j'] if s in anch}
        if x['_code'] and cs and x['_label'] not in low:
            agree['agree' if any(C.compatible(x['_code'], c) for c in cs) else 'disagree'] += 1
    summary = {'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
               'xml': str(a.xml), 'xml_sha256': hashlib.sha256(a.xml.read_bytes()).hexdigest(),
               'journals': str(a.journals), 'universe_prefix': a.prefix, 'records': len(recs),
               'records_with_real_issn': sum(bool(x['_j']) for x in recs),
               'records_placeholder_only': sum(bool(x['_p']) and not x['_j'] for x in recs),
               'records_no_issn': sum(not x['_j'] and not x['_p'] for x in recs),
               'records_with_country': sum(bool(x['_code']) for x in recs),
               'records_with_4digit_start_year': sum(bool(re.fullmatch(r'\d{4}', x.get('fecha_de_publicacion', ''))) for x in recs),
               'country_labels': len(n_lab), 'labels_unmapped': sorted(l for l in n_lab if not label_code(l)),
               'labels_demoted_to_hint': sorted(low), 'low_agreement_rule': f'>= {a.min_votes} votes and < {a.min_agree:.0%} agreement',
               'country_vs_anchored_records': dict(agree),
               'enrichment_rows': len(rows), 'enrichment_rows_with_accepted_country': sum(r['country_basis'] == 'catalogue_place_of_publication' for r in rows),
               'review_by_discipline': rev, 'disciplines_missing_universe': missing,
               'network_requests': 0, 'automatic_merges': 0}
    for o in (a.enrich_out, a.review_out):
        (o / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k not in ('review_by_discipline', 'disciplines_missing_universe')}, indent=1, ensure_ascii=False))
    print(json.dumps({'review_rows_total': sum(v['review_rows'] for v in rev.values()),
                      'top': sorted(((v['review_rows'], d) for d, v in rev.items()), reverse=True)[:12]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
