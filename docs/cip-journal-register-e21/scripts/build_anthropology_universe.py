#!/usr/bin/env python3
"""CJ7 Anthropology journal universe — offline consolidation of candidate observations.

Every journal enters, with or without ISSN, active or ceased (late 19th c. to 2025).
Reads preserved files only: no network, no source modification, no automatic authority merge.

Clusters are built ONLY from evidence the sources themselves assert:
  * shared checksum-valid ISSN / ISSN-L (BNE-style 99xx placeholders never join);
  * AIO linking several title rows to one AIO catalogue record.
Exact-title matches between clusters are written as review candidates, never joined.

Country (decision 2026-10-31): where the ISSN is registered, or what the journal itself states.
  accepted bases : issn_centre, journal_statement, catalogue_place_of_publication
  hint only      : national portal / platform (DergiPark, J-STAGE, KCI...), never anchors
Publisher-platform country (Brill, Wiley...) is not collected as a country claim.
"""
from __future__ import annotations
import argparse, csv, json, re, sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from prepare_terminal_tasks import norm, aio_records, sha, DEFAULT_AIO  # noqa: E402

DEFAULT_REGISTER = Path('/Volumes/Fagoaga Super Naranja/z-PROJECTS/Citation 3.0/runs/CJ5-ANTHROPOLOGY-CONSOLIDATED-REGISTER-V1-20261007-001/register_records.jsonl')
DEFAULT_CROSSREF_LIST = BASE / 'anthropology_journal_article_bibliography.csv'
DEFAULT_COUNTRY_REF = BASE / 'country_reference.json'

ACCEPTED_BASES = {'issn_centre', 'journal_statement', 'catalogue_place_of_publication'}
NON_ADMITTING_BASES = {'cj5_linked_comparison_only', 'enrichment_only', 'issn_l_link'}  # add evidence, never admit a journal
PORTAL_HINTS = {'dergipark': 'TR', 'j_stage': 'JP', 'kci': 'KR', 'thaijo': 'TH', 'tci_directory': 'TH',
                'nepjol': 'NP', 'banglajol': 'BD', 'sljol': 'LK', 'vjol': 'VN', 'inah_janium': 'MX',
                'erudit': 'CA', 'persee': 'FR', 'openedition': 'FR'}
GENERIC_TITLE_MAX_WORDS = 1  # one-word titles ("Boletín", "Africa") are flagged as generic in title candidates


# ---------------------------------------------------------------- identifiers
def issn_checksum_ok(d8: str) -> bool:
    if not re.fullmatch(r'\d{7}[\dX]', d8): return False
    total = sum(int(c) * w for c, w in zip(d8[:7], range(8, 1, -1)))
    check = (11 - total % 11) % 11
    return d8[7] == ('X' if check == 10 else str(check))


def clean_issns(values):
    """Return (joinable, placeholder, invalid) ISSN lists, formatted NNNN-NNNN."""
    joinable, placeholder, invalid = set(), set(), set()
    for v in values:
        for part in re.split(r'[|;,\s]+', str(v or '')):
            d = re.sub(r'[^0-9Xx]', '', part).upper()
            if not d: continue
            if len(d) != 8: invalid.add(part.strip()); continue
            f = d[:4] + '-' + d[4:]
            if d.startswith('99'): placeholder.add(f)
            elif issn_checksum_ok(d): joinable.add(f)
            else: invalid.add(f)
    return sorted(joinable), sorted(placeholder), sorted(invalid)


# ---------------------------------------------------------------- countries
class Countries:
    def __init__(self, path: Path):
        ref = json.loads(path.read_text(encoding='utf-8'))
        self.countries = ref['countries']; self.hist = ref['historical']
        self.names = ref['name_to_code']; self.marc = ref['marc_country_codes']
        self.iso3 = {v['iso3']: k for k, v in self.countries.items() if v.get('iso3')}

    def code(self, raw: str):
        """Map a raw country value to ISO2 or 'HIST:XXXX'. None if unknown."""
        if not raw: return None
        s = str(raw).strip()
        m = re.fullmatch(r'X[A-E]-([A-Z]{2,4})', s)          # ZDB style XA-SK, XA-CSHH
        if m: s = m.group(1)
        if re.fullmatch(r'[A-Z]{2}', s) and s in self.countries: return s
        if re.fullmatch(r'[A-Z]{4}', s) and s in self.hist: return 'HIST:' + s
        if re.fullmatch(r'[A-Z]{3}', s) and s in self.iso3: return self.iso3[s]   # ISO3 (e.g. ISSN Register 044$c USA)
        low = s.casefold()
        if low in self.marc: return self.marc[low]
        if re.fullmatch(r'[a-z]{2}[ucak]', s) and low[2] in 'ucak':   # MARC state codes e.g. nyu, onc, nsa (lowercase only; USA/BRA/DNK are ISO3)
            return {'u': 'US', 'c': 'CA', 'a': 'AU', 'k': 'GB'}[low[2]]
        return self.names.get(norm(s))

    def successors(self, code):
        return self.hist.get(code[5:], {}).get('successors', []) if code and code.startswith('HIST:') else [code]

    def compatible(self, a, b):
        return a == b or bool(set(self.successors(a)) & set(self.successors(b)))

    def region(self, code):
        for c in self.successors(code):
            if c in self.countries: return self.countries[c].get('un_region') or self.countries[c].get('continent')
        return None

    def label(self, code):
        if not code: return ''
        if code.startswith('HIST:'): return self.hist.get(code[5:], {}).get('name_en', code) + ' (historical)'
        return self.countries.get(code, {}).get('name_es', code)


# ---------------------------------------------------------------- observations
def obs_template(**kw):
    o = {'observation_id': '', 'source': '', 'source_record_id': '', 'scope_basis': '', 'scope_detail': '',
         'titles': [], 'issns': [], 'placeholder_issns': [], 'invalid_issns': [], 'catalogue_link_key': '',
         'country_claims': [], 'publisher': '', 'status': '', 'start_year': '', 'end_year': '', 'dates_source': '',
         'form': '', 'form_check_needed': False, 'provenance': ''}
    o.update(kw); return o


class RawRuns:
    """Lazy read-only access to preserved run artefacts referenced by CJ5 observation_references."""
    def __init__(self, root: Path | None):
        self.root = root; self._alma = {}; self._mirabel = {}; self.missing = Counter()

    def alma(self, run_id, locator):
        if not self.root: return None
        if run_id not in self._alma:
            p = self.root / run_id / 'record_assessments.jsonl'; idx = {}
            if p.is_file():
                for line in p.open(encoding='utf-8'):
                    if line.strip():
                        x = json.loads(line); idx[x['record_observation_id']] = x
            else: self.missing['alma_assessments:' + run_id] += 1
            self._alma[run_id] = idx
        return self._alma[run_id].get(locator)

    def mirabel(self, run_id, locator):
        if not self.root: return None
        m = re.fullmatch(r'(raw-\d+\.json)#record=(\d+)', locator or '')
        if not m: return None
        key = (run_id, m.group(1))
        if key not in self._mirabel:
            p = self.root / run_id / m.group(1)
            self._mirabel[key] = json.loads(p.read_text(encoding='utf-8')) if p.is_file() else []
            if not p.is_file(): self.missing['mirabel_raw:' + run_id] += 1
        rows = self._mirabel[key]; i = int(m.group(2)) - 1
        return rows[i] if 0 <= i < len(rows) else None

    def marc(self, run_id, request_ordinal, control_number):
        if not self.root or not request_ordinal or not control_number: return None
        p = self.root / run_id / f'raw-{int(request_ordinal):03}.xml'
        key = str(p)
        if not hasattr(self, '_marc'): self._marc = {}
        if key not in self._marc:
            self._marc[key] = _marc_index(p) if p.is_file() else {}
            if not p.is_file(): self.missing['marc_raw:' + run_id] += 1
        return self._marc[key].get(str(control_number).strip())


def _marc_index(path: Path):
    """Index an SRU MARC21-xml or UNIMARC response by control number 001 -> {'008':..., '100a':..., 'leader':...}."""
    import xml.etree.ElementTree as ET
    idx = {}
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return idx
    for rec in root.iter():
        if not rec.tag.endswith('}record') and rec.tag != 'record': continue
        cf = {}; leader = ''; f100a = ''
        for ch in rec:
            t = ch.tag.rsplit('}', 1)[-1]
            if t == 'leader': leader = (ch.text or '')
            elif t == 'controlfield': cf[ch.get('tag')] = ch.text or ''
            elif t == 'datafield' and ch.get('tag') == '100':
                for sf in ch:
                    if sf.get('code') == 'a': f100a = sf.text or ''
        if cf.get('001'): idx[cf['001'].strip()] = {'008': cf.get('008', ''), '100a': f100a, 'leader': leader}
    return idx


def parse_unimarc_100(f100a: str):
    """UNIMARC 100$a: 8 date type, 9-12 date1, 13-16 date2 (9999 = open)."""
    out = {'start_year': '', 'end_year': ''}
    if len(f100a) >= 17:
        d1, d2 = f100a[9:13], f100a[13:17]
        if re.fullmatch(r'\d{4}', d1): out['start_year'] = d1
        if re.fullmatch(r'\d{4}', d2) and d2 != '9999': out['end_year'] = d2
    return out


def parse_008_serial(f008: str):
    """MARC 008 for continuing resources: 06 status, 07-10 date1, 11-14 date2, 15-17 place."""
    out = {'status_008': '', 'start_year': '', 'end_year': '', 'place': ''}
    if not f008 or len(f008) < 18: return out
    out['status_008'] = f008[6]
    d1, d2 = f008[7:11], f008[11:15]
    if re.fullmatch(r'\d{4}', d1): out['start_year'] = d1
    if re.fullmatch(r'\d{4}', d2) and d2 != '9999': out['end_year'] = d2
    out['place'] = f008[15:18].strip(' |')
    return out


def from_register(path: Path, C: Countries, raw: RawRuns):
    for line_no, line in enumerate(path.open(encoding='utf-8'), 1):
        if not line.strip(): continue
        r = json.loads(line)
        ref = (r.get('observation_references') or [{}])[0]
        route = ref.get('route', 'unknown')
        snr = r.get('source_native_record') or {}
        titles = sorted({t['value'].strip() for t in r.get('titles', []) if t.get('value')})
        j, p, inv = clean_issns(i.get('value') for i in r.get('identifiers', []))
        claims = []
        if route.startswith('latindex') and snr.get('nombre_largo'):
            v = snr['nombre_largo']
            # Latindex groups some titles under non-country categories (Iberoamericanistas-Europa, Organismos Internacionales)
            nc = v.startswith('Iberoamericanistas') or v.startswith('Organismos')
            claims.append(('latindex_non_country_category' if nc else 'journal_statement', v))
        if route == 'doaj' and snr.get('Country of publisher'):
            claims.append(('journal_statement', snr['Country of publisher']))
        for c in snr.get('source_native_countries') or []:
            claims.append(('catalogue_place_of_publication', c))
        if route in PORTAL_HINTS:
            claims.append(('portal_hint', PORTAL_HINTS[route]))
        direct = r.get('register_role', '').startswith('direct')
        extra = {'form': '', 'start_year': '', 'end_year': '', 'dates_source': '', 'catalogue_link_key': ''}
        run_id, loc = ref.get('source_run_id', ''), ref.get('record_locator', '')
        if route == 'alma':
            a = raw.alma(run_id, loc)
            if a:
                sig = {s['signal']: s.get('value') for s in a.get('serial_signals', []) if s.get('value') is not None}
                ldr = sig.get('leader_type_and_bib_level', '') or ''
                extra['form'] = ('serial' if len(ldr) > 1 and ldr[1] in 'si' else
                                 f'non_serial_leader_{ldr}' if ldr else 'form_unknown')
                if extra['form'] == 'serial':
                    p = parse_008_serial(sig.get('fixed_length_008', ''))
                    extra.update(start_year=p['start_year'], end_year=p['end_year'], dates_source='alma:008' if p['start_year'] else '')
                    if p['place']: claims.append(('catalogue_place_of_publication', p['place']))
            else:
                extra['form'] = 'form_unknown'
        if route in ('zdb', 'sudoc'):
            mr = raw.marc(run_id, snr.get('request_ordinal'), snr.get('source_native_id'))
            if mr:
                if route == 'zdb':
                    p = parse_008_serial(mr['008']); src = 'zdb:008'
                else:
                    p = parse_unimarc_100(mr['100a']); src = 'sudoc:100$a'
                if p.get('start_year'):
                    extra.update(start_year=p['start_year'], end_year=p['end_year'], dates_source=src)
            else:
                raw.missing[f'marc_record_not_found:{route}'] += 1
        if route == 'mirabel':
            m = raw.mirabel(run_id, loc)
            if m:
                extra.update(start_year=str(m.get('datedebut') or '')[:4], end_year=str(m.get('datefin') or '')[:4],
                             dates_source='mirabel:datedebut/datefin' if m.get('datedebut') else '')
                if m.get('revueid'): extra['catalogue_link_key'] = f'MIRABEL:{m["revueid"]}'
                if not publisher_from_native(snr) and m.get('editeurs'): snr = {**snr, 'Publisher': '; '.join(m['editeurs'])}
        yield obs_template(
            observation_id=f'CJ5:{r["authority_id"]}', source=f'cj5:{route}', source_record_id=r['authority_id'],
            scope_basis='cj5_direct_anthropology_candidate' if direct else 'cj5_linked_comparison_only',
            scope_detail=json.dumps([e.get('basis') for e in r.get('anthropology_selection_evidence', [])], ensure_ascii=False),
            titles=titles, issns=j, placeholder_issns=p, invalid_issns=inv,
            country_claims=[{'basis': b, 'raw': str(v), 'code': C.code(v), 'source': f'cj5:{route}'} for b, v in claims],
            publisher=publisher_from_native(snr),
            form=extra['form'], start_year=extra['start_year'], end_year=extra['end_year'], dates_source=extra['dates_source'],
            catalogue_link_key=extra['catalogue_link_key'],
            form_check_needed=((route == 'alma' and extra['form'] == 'form_unknown') or (route == 'spain' and not j)),
            provenance=f'{path.name}#line={line_no};run={run_id}')


def publisher_from_native(snr):
    return str(snr.get('nombre_edi') or snr.get('Publisher') or '')


def from_crossref_list(path: Path):
    with path.open(newline='', encoding='utf-8-sig') as f:
        for i, row in enumerate(csv.DictReader(f), 1):
            j, p, inv = clean_issns([row.get('route_issn', ''), row.get('other_issns', '')])
            yield obs_template(
                observation_id=f'CRX617:{row.get("route_issn") or i}', source='cj6:crossref_617_routes',
                source_record_id=row.get('route_issn', ''), scope_basis='cj6_crossref_route_list',
                scope_detail=row.get('discipline_evidence', ''), titles=[row['title'].strip()] if row.get('title') else [],
                issns=j, placeholder_issns=p, invalid_issns=inv, provenance=f'{path.name}#row={i}')


def from_aio(path: Path):
    for r in aio_records(path):
        titles = sorted({t for t in (r['title'], r['current_title']) if t})
        if not titles and r['abbreviation']: titles = [r['abbreviation']]
        yield obs_template(
            observation_id=r['observation_id'], source='aio', source_record_id=r['record_id'],
            scope_basis='aio_index_listing', scope_detail=r['status'], titles=titles,
            catalogue_link_key=r['record_id'] if r['record_id'].startswith('AIO:') and 'row-' not in r['record_id'] else '',
            status=r['status'], provenance=f'{path.name}#line={r["source_row"]}')


def from_extra(path: Path, C: Countries):
    """Generic CSV: source,record_id,title,issn,country,country_basis,publisher,start_year,end_year,status,scope_basis"""
    with path.open(newline='', encoding='utf-8-sig') as f:
        for i, row in enumerate(csv.DictReader(f), 1):
            src = row.get('source') or path.stem
            j, p, inv = clean_issns([row.get('issn', '')])
            claims = []
            if row.get('country'):
                b = row.get('country_basis') or 'journal_statement'
                claims.append({'basis': b, 'raw': row['country'], 'code': C.code(row['country']), 'source': src})
            yield obs_template(
                observation_id=f'EXTRA:{path.name}:{i}', source=f'extra:{src}', source_record_id=row.get('record_id', ''),
                scope_basis=row.get('scope_basis') or f'extra:{src}', titles=[row['title'].strip()] if row.get('title') else [],
                issns=j, placeholder_issns=p, invalid_issns=inv, country_claims=claims, publisher=row.get('publisher', ''),
                catalogue_link_key=(f'EXTRA:{src}:{row["record_id"]}' if row.get('record_id') else ''),
                status=row.get('status', ''), start_year=row.get('start_year', ''), end_year=row.get('end_year', ''),
                provenance=f'{path.name}#row={i}')


# ---------------------------------------------------------------- clustering
class UF:
    def __init__(self): self.p = {}
    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]; a = self.p[a]
        return a
    def union(self, a, b): self.p[self.find(a)] = self.find(b)


def build(args):
    if args.out.exists(): raise SystemExit(f'Output already exists; choose a new path: {args.out}')
    C = Countries(args.country_ref)
    ACCEPTED_BASES.update(args.accept_country_basis or [])
    base = {} if args.skip_base else {'register': args.register, 'crossref_list': args.crossref_list, 'aio': args.aio}
    inputs = {**base, 'country_reference': args.country_ref, **{f'extra_{i}': p for i, p in enumerate(args.extra or [])}}
    for k, p in inputs.items():
        if not p.is_file(): raise SystemExit(f'Input not found ({k}): {p}')
    raw = RawRuns(args.runs_root or args.register.parent.parent)
    obs = [] if args.skip_base else (list(from_register(args.register, C, raw)) + list(from_crossref_list(args.crossref_list)) + list(from_aio(args.aio)))
    for x in args.extra or []: obs += list(from_extra(x, C))

    # Enrichment rows (scope_basis enrichment_only: Wikidata/OpenAlex looked up by ISSN) never create links between
    # clusters: their ISSN lists can be wrong or merged, and chaining them joined thousands of journals into one
    # cluster (2026-11-01). They attach to the single cluster they match (ISSN or record key); a row matching
    # several clusters stays apart and is counted, so the conflict is visible instead of merged.
    linkers = [o for o in obs if o['scope_basis'] != 'enrichment_only']
    attachers = [o for o in obs if o['scope_basis'] == 'enrichment_only']
    uf = UF()
    for o in linkers:
        uf.find(('O', o['observation_id']))
        for s in o['issns']: uf.union(('O', o['observation_id']), ('I', s))
        if o['catalogue_link_key']: uf.union(('O', o['observation_id']), ('A', o['catalogue_link_key']))
    members = defaultdict(list)
    for o in linkers: members[uf.find(('O', o['observation_id']))].append(o)
    attach_stats = Counter()
    for o in attachers:
        keys = [('I', s) for s in o['issns']] + ([('A', o['catalogue_link_key'])] if o['catalogue_link_key'] else [])
        roots = {uf.find(k) for k in keys if k in uf.p}
        if len(roots) == 1:
            members[roots.pop()].append(o); attach_stats['attached'] += 1
        else:
            if len(roots) > 1:
                o.setdefault('review_flags_obs', []).append(f'enrichment_matches_{len(roots)}_clusters_not_attached')
                attach_stats['matches_several_clusters_not_attached'] += 1
            else:
                attach_stats['no_matching_cluster'] += 1
            members[('E', o['observation_id'])].append(o)

    clusters = []
    for root, ms in members.items():
        ms.sort(key=lambda o: o['observation_id'])
        # Cluster ISSNs come only from linking sources. ISSNs carried by attached enrichment rows (DOAJ, Mir@bel,
        # KBART lists, Beacon...) are kept apart in issns_enrichment: platforms often list a predecessor's or a wrong
        # ISSN, and letting them into 'issns' joined distinct journals across disciplines (e12: 287 journals). r10.
        link_obs = [o for o in ms if o['scope_basis'] != 'enrichment_only'] or ms
        issns = sorted({s for o in link_obs for s in o['issns']})
        issns_enrichment = sorted({s for o in ms for s in o['issns']} - set(issns))
        tcount = Counter(t for o in ms for t in o['titles'])
        bases = sorted({o['scope_basis'] for o in ms})
        qualifying = [o for o in ms if o['scope_basis'] not in NON_ADMITTING_BASES]
        serial_ok = [o for o in qualifying if not o['form'].startswith('non_serial')]
        admitting = [o for o in serial_ok if not o['scope_basis'].endswith('_scope_review')]
        universe_status = ('in_universe_candidate' if admitting else
                           'scope_review_candidate' if serial_ok else
                           'excluded_non_serial_form' if qualifying else 'linked_comparison_only')
        starts = sorted(int(o['start_year']) for o in ms if str(o['start_year']).isdigit())
        ends = sorted(int(o['end_year']) for o in ms if str(o['end_year']).isdigit())
        claims = [c for o in ms for c in o['country_claims']]
        acc = [c for c in claims if c['basis'] in ACCEPTED_BASES and c['code']]
        hints = [c for c in claims if c['basis'] not in ACCEPTED_BASES and c['code']]
        unmapped = sorted({c['raw'] for c in claims if not c['code'] and c['basis'] in ACCEPTED_BASES and c['raw'] != 'ZZ'})
        codes = [c['code'] for c in acc]
        if acc:
            conflict = any(not C.compatible(a, b) for a in codes for b in codes)
            current = [c for c in codes if not c.startswith('HIST:')]
            primary = Counter(current or codes).most_common(1)[0][0]
            cstatus = 'conflict_review' if conflict else 'anchored'
        elif hints:
            primary = Counter(c['code'] for c in hints).most_common(1)[0][0]; cstatus = 'hint_only'
        else:
            primary = None; cstatus = 'no_country_evidence'
        titles_norm = {norm(t) for t in tcount}
        flags = []
        if len(issns) > 4: flags.append('many_issns_possible_title_history_or_overmerge')
        if len(titles_norm) > 3: flags.append('many_title_variants')
        if any(o['form_check_needed'] for o in ms) and not issns: flags.append('form_check_catalogue_record_may_be_monograph')
        if any(o['placeholder_issns'] for o in ms): flags.append('has_placeholder_99xx_issn_not_joined')
        if unmapped: flags.append('unmapped_country_values')
        clusters.append({
            'cluster_id': '', 'universe_status': universe_status,
            'preferred_title': tcount.most_common(1)[0][0] if tcount else '',
            'all_titles': sorted(tcount), 'issns': issns, 'issns_enrichment': issns_enrichment, 'has_issn': bool(issns),
            'placeholder_issns': sorted({s for o in ms for s in o['placeholder_issns']}),
            'sources': sorted({o['source'] for o in ms}), 'n_sources': len({o['source'] for o in ms}),
            'scope_bases': bases, 'in_crossref_617': 'cj6_crossref_route_list' in bases,
            'aio_statuses': sorted({o['status'] for o in ms if o['source'] == 'aio' and o['status']}),
            'country_status': cstatus, 'country_code': primary or '', 'country_label': C.label(primary),
            'region': C.region(primary) if primary else '',
            'country_claims': [{k: c[k] for k in ('basis', 'raw', 'code', 'source')} for c in claims],
            'unmapped_country_values': unmapped, 'publishers': sorted({o['publisher'] for o in ms if o['publisher']}),
            'start_year': starts[0] if starts else '', 'end_year': ends[-1] if ends else '',
            'dates_status': ('from_sources' if starts else 'not_in_current_inputs'),
            'dates_sources': sorted({o['dates_source'] for o in ms if o['dates_source']}),
            'forms': sorted({o['form'] for o in ms if o['form']}),
            'review_flags': flags, 'observation_ids': [o['observation_id'] for o in ms],
            '_titles_norm': titles_norm})
    clusters.sort(key=lambda c: (c['universe_status'], norm(c['preferred_title']), c['issns']))
    for i, c in enumerate(clusters, 1): c['cluster_id'] = f'ANTH-U-{i:05}'
    cid_of = {oid: c['cluster_id'] for c in clusters for oid in c['observation_ids']}

    # Exact-title candidates between clusters (review only).
    by_title = defaultdict(set)
    for c in clusters:
        for t in c['_titles_norm']:
            if t: by_title[t].add(c['cluster_id'])
    cmap = {c['cluster_id']: c for c in clusters}
    title_cands = []
    for t, ids in sorted(by_title.items()):
        if len(ids) < 2: continue
        ids = sorted(ids)
        for a_i in range(len(ids)):
            for b_i in range(a_i + 1, len(ids)):
                a, b = cmap[ids[a_i]], cmap[ids[b_i]]
                ca, cb = a['country_code'], b['country_code']
                title_cands.append({'cluster_a': a['cluster_id'], 'cluster_b': b['cluster_id'], 'normalized_title': t,
                    'generic_title': len(t.split()) <= GENERIC_TITLE_MAX_WORDS,
                    'issn_a': ';'.join(a['issns']), 'issn_b': ';'.join(b['issns']),
                    'country_a': ca, 'country_b': cb,
                    'country_agreement': ('same' if ca and cb and C.compatible(ca, cb) else 'different' if ca and cb else 'unknown'),
                    'sources_a': ';'.join(a['sources']), 'sources_b': ';'.join(b['sources']),
                    'decision': 'review', 'automatic_merge': False})
    linked_no_issn = {x for tc in title_cands for x in (tc['cluster_a'], tc['cluster_b'])
                      if not cmap[x]['has_issn'] and not tc['generic_title']}
    for c in clusters:
        c['title_candidate_links'] = sum(1 for tc in title_cands if c['cluster_id'] in (tc['cluster_a'], tc['cluster_b']))
        del c['_titles_norm']

    # ------------------------------------------------------------ outputs
    out = args.out; out.mkdir(parents=True, exist_ok=False)
    with (out / 'universe_observations.jsonl').open('w', encoding='utf-8') as f:
        for o in obs: f.write(json.dumps({**o, 'cluster_id': cid_of[o['observation_id']]}, ensure_ascii=False) + '\n')
    with (out / 'universe_clusters.jsonl').open('w', encoding='utf-8') as f:
        for c in clusters: f.write(json.dumps(c, ensure_ascii=False) + '\n')
    flat = ['cluster_id', 'universe_status', 'preferred_title', 'issns', 'has_issn', 'start_year', 'end_year', 'country_status', 'country_code',
            'country_label', 'region', 'n_sources', 'sources', 'in_crossref_617', 'aio_statuses', 'publishers',
            'title_candidate_links', 'review_flags', 'forms', 'all_titles', 'dates_status', 'dates_sources', 'issns_enrichment']
    with (out / 'universe_clusters.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=flat); w.writeheader()
        for c in clusters:
            w.writerow({k: (' | '.join(map(str, c[k])) if isinstance(c[k], list) else c[k]) for k in flat})
    with (out / 'title_link_candidates.csv').open('w', newline='', encoding='utf-8-sig') as f:
        cols = list(title_cands[0].keys()) if title_cands else ['cluster_a', 'cluster_b']
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(title_cands)
    uni = [c for c in clusters if c['universe_status'] == 'in_universe_candidate']
    by_country = Counter((c['region'] or '(sin región)', c['country_label'] or '(sin país)', c['country_status']) for c in uni)
    with (out / 'country_summary.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(['region', 'country', 'country_status', 'clusters'])
        for (r, c, s), n in sorted(by_country.items(), key=lambda x: (x[0][0], -x[1], x[0][1])): w.writerow([r, c, s, n])

    no_issn = [c for c in uni if not c['has_issn']]
    summary = {
        'generated_at_utc': datetime.now(timezone.utc).isoformat(), 'discipline': args.discipline, 'skip_base': args.skip_base,
        'inputs': {k: {'path': str(p), 'sha256': sha(p)} for k, p in inputs.items()},
        'observations': len(obs), 'observations_by_source': dict(Counter(o['source'] for o in obs).most_common()),
        'clusters_total': len(clusters),
        'clusters_in_universe_candidate': len(uni),
        'clusters_linked_comparison_only': len(clusters) - len(uni),
        'universe_with_issn': len(uni) - len(no_issn), 'universe_without_issn': len(no_issn),
        'universe_without_issn_having_exact_title_candidate': len([c for c in no_issn if c['cluster_id'] in linked_no_issn]),
        'universe_country_status': dict(Counter(c['country_status'] for c in uni)),
        'universe_by_region': dict(Counter(c['region'] or '(sin región)' for c in uni).most_common()),
        'universe_review_flags': dict(Counter(f for c in uni for f in c['review_flags'])),
        'universe_in_crossref_617': sum(c['in_crossref_617'] for c in uni),
        'clusters_excluded_non_serial_form': sum(c['universe_status'] == 'excluded_non_serial_form' for c in clusters),
        'clusters_scope_review_candidate': sum(c['universe_status'] == 'scope_review_candidate' for c in clusters),
        'universe_with_start_year': sum(bool(c['start_year']) for c in uni),
        'universe_by_start_period': dict(sorted(Counter((('<1900' if c['start_year'] < 1900 else f"{c['start_year']//25*25}-{c['start_year']//25*25+24}") if c['start_year'] else 'sin fecha') for c in uni).items())),
        'raw_inputs_missing': dict(raw.missing),
        'title_link_candidates': len(title_cands),
        'dates': 'Start/end years from Alma serial 008 and Mir@bel datedebut/datefin; other sources pending (ZDB/SUDOC MARC, Latindex, AIO).',
        'clustering_rule': 'Union only on shared checksum-valid ISSN/ISSN-L (99xx placeholders excluded), AIO catalogue-record linkage, Mir@bel revue (title-history) linkage, and identical record_id within one --extra source (e.g. one Wikidata QID, one OpenAlex source). ISSN-L table rows (issn_l_link, ISSN International Centre) link print/electronic ISSNs but never admit. Enrichment-only rows (lookups by ISSN) never link clusters: they attach to the one cluster they match, or stay apart if they match several. Exact titles are review candidates, never merged. Alma records whose leader is not serial (bib level s/i) are kept but labelled excluded_non_serial_form.',
        'country_rule': 'Decision 2026-10-31: ISSN registration country or journal statement. Accepted bases: ' + ', '.join(sorted(ACCEPTED_BASES)) + '. Any other basis (portal, Wikidata, OpenAlex, SCImago, Scopus, WoS, national list) is a hint only unless accepted with --accept-country-basis.',
        'universe_country_hint_bases': dict(Counter(c['basis'] for cl in uni for c in cl['country_claims'] if c['basis'] not in ACCEPTED_BASES)),
        'range_note': 'Universe size lies between (with_issn + no_issn_without_title_candidate) and clusters_in_universe_candidate, pending review of title candidates and form checks.',
        'enrichment_attachment': dict(attach_stats),
        'network_requests': 0, 'source_files_modified': 0, 'automatic_merges': 0}
    summary['universe_size_lower_estimate'] = summary['universe_with_issn'] + summary['universe_without_issn'] - summary['universe_without_issn_having_exact_title_candidate']
    (out / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'inputs'}, ensure_ascii=False, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--register', type=Path, default=DEFAULT_REGISTER)
    p.add_argument('--crossref-list', type=Path, default=DEFAULT_CROSSREF_LIST)
    p.add_argument('--aio', type=Path, default=DEFAULT_AIO)
    p.add_argument('--country-ref', type=Path, default=DEFAULT_COUNTRY_REF)
    p.add_argument('--runs-root', type=Path, default=None, help='Folder with preserved runs (default: parent of the register run)')
    p.add_argument('--accept-country-basis', nargs='+', help='Extra country bases to treat as anchors, e.g. wikidata_country_of_origin')
    p.add_argument('--skip-base', action='store_true', help='Build from --extra files only (other disciplines: no CJ5 anthropology register, 617 list or AIO)')
    p.add_argument('--discipline', default='anthropology', help='Label written to the summary')
    p.add_argument('--extra', type=Path, action='append', help='Additional CSV list (see from_extra docstring)')
    p.add_argument('--out', type=Path, required=True)
    build(p.parse_args())


if __name__ == '__main__':
    main()
