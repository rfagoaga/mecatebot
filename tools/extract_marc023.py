#!/usr/bin/env python3
"""
extract_marc023.py (r1, 2026-11-17) — cluster ISSNs (ISSN-L / ISSN-H) from the raw catalogue records already on disk.

Offline, stdlib only, read-only on the inputs. Reads every *.xml.gz under each --raw folder
(<raw>/<catalogue>/<batch>.xml.gz: Alma SRU sweep and the non-Alma SRU sweep) and keeps, per bibliographic record:
  * MARC 21: field 023 (cluster ISSN). ind1 0 = ISSN-L, 1 = ISSN-H; $a value, $y incorrect, $z cancelled,
    $0/$1 URIs. A value is classed ISSN-H when ind1=1, or the value starts with 9, or a URI says ISSN-H.
  * UNIMARC (SUDOC): field 011 $f = ISSN-L ($g cancelled ISSN-L); any 9xxx value in 011 is reported as ISSN-H.
  * the record's own ISSNs (MARC 022 $a/$l; UNIMARC 011 $a) to link the record to register journals.
Every value is checksum-validated; invalid values are kept in the values file with valid=0 and never aggregated.

Outputs (--out, must not exist):
  marc023_values.csv     one row per cluster value seen (catalogue, batch, record id, record ISSNs, kind, value,
                         valid, ind1, source field/subfield, uri)
  journal_issnh.csv      register journal -> ISSN-H (n records, n catalogues, catalogues); conflict = >1 ISSN-H
  issnh_clusters.csv     ISSN-H -> register journals it groups (title histories: the point for MecateBot)
  journal_issnl_marc.csv register journal -> ISSN-L asserted by catalogues; agrees_with_table when --issnl-table given
  summary.json
Usage:
  python3 extract_marc023.py --raw <alma raw> --raw <non-alma raw> --register register.csv \
      [--issnl-table 20261101.ISSN-to-ISSN-L.txt] --out <new folder>
"""
from __future__ import annotations
import argparse, csv, gzip, json, os, re, sys, time
from collections import Counter, defaultdict
from pathlib import Path

csv.field_size_limit(sys.maxsize)
RX = re.compile(r'\d{4}-?\d{3}[\dXx]')
FIELD = re.compile(r'<(?:\w+:)?datafield\b([^>]*)>(.*?)</(?:\w+:)?datafield>', re.S)
CTRL001 = re.compile(r'<(?:\w+:)?controlfield\b[^>]*tag="001"[^>]*>([^<]*)<', re.S)
SUB = re.compile(r'<(?:\w+:)?subfield\b[^>]*code="([^"])"[^>]*>([^<]*)<', re.S)
ATTR = re.compile(r'(\w+)="([^"]*)"')


def norm(s):
    m = RX.search((s or '').upper())
    if not m:
        return ''
    d = m.group(0).replace('-', '').upper()
    return d[:4] + '-' + d[4:]


def valid(issn):
    if not issn:
        return False
    d = issn.replace('-', '')
    t = sum(int(d[k]) * (8 - k) for k in range(7))
    c = (11 - t % 11) % 11
    return ('X' if c == 10 else str(c)) == d[7]


def records(text):
    """Yield the inner XML of each bibliographic record (works for MARCXML and UNIMARC SRU responses)."""
    for m in re.finditer(r'<(?:\w+:)?recordData\b[^>]*>(.*?)</(?:\w+:)?recordData>', text, re.S):
        yield m.group(1)


def parse_record(xml):
    rid = (CTRL001.search(xml).group(1).strip() if CTRL001.search(xml) else '')
    own, vals = set(), []
    for attrs, body in FIELD.findall(xml):
        a = dict(ATTR.findall(attrs))
        tag, ind1 = a.get('tag', ''), a.get('ind1', ' ')
        if tag not in ('022', '023', '011'):
            continue
        subs = SUB.findall(body)
        if tag == '022':
            for code, v in subs:
                if code in ('a', 'l') and norm(v):
                    own.add(norm(v))
        elif tag == '023':
            uris = [v.strip() for c, v in subs if c in ('0', '1')]
            is_h_uri = any('ISSN-H' in u for u in uris)
            for code, v in subs:
                if code not in ('a', 'y', 'z'):
                    continue
                n = norm(v)
                if not n:
                    continue
                kind = 'ISSN-H' if (ind1 == '1' or n.startswith('9') or is_h_uri) else 'ISSN-L'
                vals.append(dict(kind=kind, value=n, sub=f'023{code}', ind1=ind1.strip(),
                                 status={'a': 'current', 'y': 'incorrect', 'z': 'cancelled'}[code],
                                 uri=' '.join(uris)))
        elif tag == '011':  # UNIMARC
            for code, v in subs:
                n = norm(v)
                if not n:
                    continue
                if code == 'a':
                    own.add(n)
                if n.startswith('9'):
                    vals.append(dict(kind='ISSN-H', value=n, sub=f'011{code}', ind1='', status='current', uri=''))
                elif code in ('f', 'g'):
                    vals.append(dict(kind='ISSN-L', value=n, sub=f'011{code}', ind1='',
                                     status='current' if code == 'f' else 'cancelled', uri=''))
    return rid, own, vals


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--raw', action='append', required=True, help='folder <raw>/<catalogue>/*.xml.gz (repeatable)')
    ap.add_argument('--register', required=True)
    ap.add_argument('--issnl-table', help='ISSN-to-ISSN-L.txt (issn.org) to check agreement; optional')
    ap.add_argument('--out', required=True)
    ap.add_argument('--limit-files', type=int, default=0, help='test only: max files per catalogue')
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists():
        sys.exit(f'refusing to overwrite: {out} exists')

    issn2j = defaultdict(set)
    with open(a.register, newline='', encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            for x in RX.findall((r.get('issns', '') + ' ' + r.get('issns_enrichment', '')).upper()):
                issn2j[norm(x)].add(r['journal_id'])
    table = {}
    if a.issnl_table:
        with open(a.issnl_table, encoding='utf-8', errors='replace') as fh:
            next(fh, None)
            for line in fh:
                p = line.rstrip('\n').split('\t')
                if len(p) >= 2:
                    table[p[0].strip()] = p[1].strip()

    out.mkdir(parents=True)
    t0 = time.time()
    st = Counter()
    per_cat = defaultdict(Counter)
    jh = defaultdict(lambda: defaultdict(lambda: [0, set()]))   # journal -> issnh -> [records, catalogues]
    jl = defaultdict(lambda: defaultdict(lambda: [0, set()]))
    seen_rec = set()
    vf = open(out / 'marc023_values.csv', 'w', newline='', encoding='utf-8')
    vw = csv.writer(vf)
    vw.writerow(['catalogue', 'batch', 'record_id', 'record_issns', 'journal_ids', 'kind', 'value', 'valid',
                 'status', 'ind1', 'field', 'uri'])
    for raw in a.raw:
        for cat_dir in sorted(p for p in Path(raw).iterdir() if p.is_dir()):
            cat = cat_dir.name
            files = sorted(cat_dir.glob('*.xml.gz'))
            if a.limit_files:
                files = files[:a.limit_files]
            for f in files:
                try:
                    text = gzip.open(f, 'rt', encoding='utf-8', errors='replace').read()
                except Exception as e:  # unreadable file: counted, never silent
                    st['files_unreadable'] += 1
                    per_cat[cat]['files_unreadable'] += 1
                    continue
                st['files'] += 1
                per_cat[cat]['files'] += 1
                for xml in records(text):
                    rid, own, vals = parse_record(xml)
                    key = (cat, rid) if rid else None
                    dup = key in seen_rec if key else False
                    if key:
                        seen_rec.add(key)
                    st['records'] += 1
                    per_cat[cat]['records'] += 1
                    if dup:
                        st['records_repeated'] += 1   # same record returned by several batches: write once
                        continue
                    js = set().union(*(issn2j.get(i, set()) for i in own)) if own else set()
                    for v in vals:
                        ok = valid(v['value'])
                        st[f"values_{v['kind']}_{'valid' if ok else 'invalid'}"] += 1
                        per_cat[cat][f"{v['kind']}"] += 1
                        vw.writerow([cat, f.stem.replace('.xml', ''), rid, '|'.join(sorted(own)), '|'.join(sorted(js)),
                                     v['kind'], v['value'], int(ok), v['status'], v['ind1'], v['sub'], v['uri']])
                        if not ok or v['status'] != 'current':
                            continue
                        target = jh if v['kind'] == 'ISSN-H' else jl
                        for j in js:
                            target[j][v['value']][0] += 1
                            target[j][v['value']][1].add(cat)
    vf.close()

    with open(out / 'journal_issnh.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['journal_id', 'issnh', 'n_records', 'n_catalogues', 'catalogues', 'conflict'])
        for j in sorted(jh):
            conflict = int(len(jh[j]) > 1)
            for h, (n, cats) in sorted(jh[j].items()):
                w.writerow([j, h, n, len(cats), '|'.join(sorted(cats)), conflict])
    clusters = defaultdict(set)
    for j, hs in jh.items():
        for h in hs:
            clusters[h].add(j)
    with open(out / 'issnh_clusters.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['issnh', 'n_register_journals', 'journal_ids'])
        for h in sorted(clusters):
            w.writerow([h, len(clusters[h]), '|'.join(sorted(clusters[h]))])
    agree = Counter()
    with open(out / 'journal_issnl_marc.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['journal_id', 'issnl_marc', 'n_records', 'n_catalogues', 'catalogues', 'agrees_with_table'])
        for j in sorted(jl):
            for l, (n, cats) in sorted(jl[j].items()):
                if table:
                    tbl = {table.get(i) for i in issn2j_rev(j, issn2j)} - {None}
                    ag = 'yes' if l in tbl else ('no' if tbl else 'not_in_table')
                else:
                    ag = ''
                agree[ag] += 1
                w.writerow([j, l, n, len(cats), '|'.join(sorted(cats)), ag])
    summary = dict(script='extract_marc023.py r1', inputs=dict(raw=a.raw, register=a.register,
                   issnl_table=a.issnl_table or ''), limit_files=a.limit_files, counts=dict(st),
                   journals_with_issnh=len(jh), journals_with_issnh_conflict=sum(1 for j in jh if len(jh[j]) > 1),
                   distinct_issnh=len(clusters), issnh_clusters_with_2plus_journals=sum(1 for v in clusters.values() if len(v) > 1),
                   journals_with_marc_issnl=len(jl), issnl_agreement=dict(agree),
                   per_catalogue={k: dict(v) for k, v in sorted(per_cat.items())},
                   seconds=round(time.time() - t0, 1))
    (out / 'summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: summary[k] for k in ('counts', 'journals_with_issnh', 'distinct_issnh',
                                              'issnh_clusters_with_2plus_journals', 'journals_with_marc_issnl',
                                              'issnl_agreement', 'seconds')}, indent=1))


_rev_cache = {}


def issn2j_rev(j, issn2j):
    """ISSNs of register journal j (built once)."""
    if not _rev_cache:
        for i, js in issn2j.items():
            for x in js:
                _rev_cache.setdefault(x, set()).add(i)
    return _rev_cache.get(j, set())


if __name__ == '__main__':
    main()
