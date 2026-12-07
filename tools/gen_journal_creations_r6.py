#!/usr/bin/env python3
"""
gen_journal_creations_r6.py (r6, 2026-12-07) — MecateBot stage 1: creation plans for register journals verified
ABSENT from Wikidata, and completion plans (journal language) for register journals that already have an item.
Offline (no network). Writes plans for mecatebot_titulos_r4_1.py; never edits Wikidata.

r6 = r5 (sha256 91348beb…) + the DOAJ reference cites the DOAJ journal ID (P5115 = ISSN, formatter
https://doaj.org/toc/$1) instead of a doaj.org URL (P854). First live run, 7 Dec: every edit carrying a new doaj.org
URL was refused with a CAPTCHA (account not yet autoconfirmed); identical edits without that domain had passed on
24 and 27 Nov. Citing the identifier is also the standard way to reference a database that has a Wikidata property.

r5 = r4 (sha256 4f7f3bc7…) + DOAJ language evidence (buzón #6 step 2; Chi 7 Dec: the language is part of the creation):
  * P407 language of work, one statement per DOAJ language, reference P248 = DOAJ (Q1227538, verified 7 Dec),
    P854 = https://doaj.org/toc/<ISSN> (doaj_url), P813 = date the DOAJ dump was retrieved (--doaj-date). Source:
    DOAJ Public Data Dump snapshot 2026-11-03 (CC0), runs/doaj-perfil-20261202b/revistas_doaj.tsv; credit to DOAJ;
  * DOAJ ISO 639-1 codes -> QID by an explicit table (--lang-map, built from Wikidata P218, saved with sha256);
    a code without a QID, or flagged in the table for human check, holds the journal for review (never guessed);
  * a DOAJ record whose ISSNs belong to more than one register journal holds those journals (ISSN conflict);
  * journals in the list of misassigned DOIs (buzón #2, --journal-check) are held;
  * the creation trial takes only plans WITH a sourced P407 (P7363 needs it), so every trial plan has its language;
  * NEW completion plans (action "complete"): register journals with DOAJ language whose ISSN is on exactly ONE
    journal item in the Wikidata dump (--wikidata-journals, mapa reader 23 Nov), that item carries no ISSN of
    another register journal and has NO P407 yet -> add P407 from DOAJ. The runner re-checks every item live;
  * tanda01_plans.jsonl = creation trial + completion trial (the list for the --write-scope-draft step);
  * output folder must be under /Volumes/Fagoaga CIP/runs/ (never /tmp or Black).

Previous header (r4) follows.

gen_journal_creations_r4.py (r4, 2026-11-22) — MecateBot stage 1: creation plans for register journals verified
ABSENT from Wikidata. Offline (no network). Writes plans for mecatebot_r3.py (action "create"); never edits Wikidata.

r4 (= "r3.1") = r3 + three label fixes from the review of the r3 trial and the first sandbox edit (approved by Chi,
22 Nov):
  * when the Crossref/OpenAlex label LOSES small words (and, of, the, de, y...) that the register title has (same
    words in the same order, only small words missing, no "&" in the label, and the register title keeps the label's
    punctuation and capitals; e.g. "Social Sciences Development Review" vs register "Social Sciences and Development Review",
    2350-7055), the journal is held for manual check (neither version can be trusted blindly);
  * an English-looking label in sentence case (two or more content words after the first in lower case, e.g.
    "Journal of teaching language skills", 2008-8191) is held for manual casing;
  * trial order is stable (hash of seed + journal_id, not a shuffle of the whole pool), so later rule changes that
    remove a few journals no longer reshuffle the trial (the r4 trial itself differs once from r3);
  * Arabic titles written with the Persian kaf (U+06A9 ک) get the Arabic kaf (U+0643 ك) when the title also has
    the Arabic-only teh marbuta (U+0629 ة); Persian titles are untouched (2636-2961, 2535-2334). The original
    spelling stays in search_titles for the live duplicate search.

r3 = r2 + three fixes from the review of the 18 Nov trial (approved by Chi, 21 Nov):
  * P1476 (title, monolingual) only when the SCRIPT of the title matches the language Crossref reports, and an
    English-looking title is only tagged "en" (and an "en" tag is never put on a title with Romance/German/
    Indonesian/Turkish function words). Otherwise P1476 is left out (plan field p1476_skipped says why);
    unknown languages are left out too. Fixes 2181-1091 uz, 2076-8958 ar, 1658-8053 ar, 2709-4642 fa;
  * labels that combine titles in two scripts (e.g. Latin + Chinese, Latin + Thai) are held for manual check
    (one script group per label; Japanese kana/kanji and Korean hangul/hanja count as one group);
  * U+2024 ONE DOT LEADER in titles becomes a full stop (2953-8165);
  * CIP/CJ7 script rule (21 Nov): CHAT constant, start header with own sha256, progress with %, and chat/script/
    version/sha256/start_utc/end_utc/percent_done/status in summary.json.

r2 = r1 + the rules of DECISION_mecatebot_reglas_etapa1_2026-11-17 (public commitments to ArthurPSmith, 17 Nov):
  * input register e22 (same journal_id as the published Dataverse v1.0, doi:10.7910/DVN/ZMUEQL);
  * ONE ITEM PER JOURNAL ACROSS TITLE CHANGES: journals with a former/later title in library catalogues
    (Alma 780/785, --title-relations) or sharing an ISSN-H with another register journal (--marc023) are held;
    journals whose ISSNs map to more than one ISSN-L (separate ISSN records) get no P7363 and stay out of the trial;
  * labels that mix scripts inside a word (homoglyphs) or contain ' / ', ' | ', ' = ' are held for manual check;
  * an ISSN starting with 9 in the ISSN fields is an ISSN-H, not an ISSN: held;
  * P31 academic journal (Q737498) only with evidence: (A) a curated scholarly list (DOAJ, ERIH PLUS, ROAD,
    Norwegian register / JUFO level >= 1, Latindex Catalogo, SciELO, Redalyc, J-STAGE, ThaiJO, NepJOL, BanglaJOL,
    Hrcak, DergiPark, Miguilim, Garuda, OpenEdition, AJOL, TCI, Anthropological Literature) or (B) scholarly
    metadata (Crossref >= 10 % works with references or >= 10 % with author affiliations or >= 30 % with
    abstracts; or OpenAlex type journal, is_core, >= 20 works). Otherwise held;
  * every ISSN of the journal, INCLUDING issns_enrichment, goes to the live duplicate search (search_issns), and
    any catalogue ISSN-H (9xxx only) goes to search_issnh; nothing from issns_enrichment becomes a statement;
  * ISSN Portal statements (P7363 ISSN-L, P437 print/online from the ISSN-L table medium code when Crossref does
    not declare it): only on TRIAL plans by default (--issn-portal-statements trial); 'all' only after the ISSN
    International Centre confirms bulk use; P7363 skipped when >= 2 catalogues disagree with the table;
  * P14237 is NOT added in r2 (catalogue ISSN-H needs the catalogue as reference: later step); trial excludes
    journals with an ISSN-H;
  * each plan carries summary_note (DOI + journal_id) for the edit summary;
  * trial: Global South first, different countries, and edge cases (non-Latin script, diacritics, print+online).

Who is eligible (all must hold; otherwise the journal goes to review.csv with the reason):
  * verdict "absent" in the journal-by-journal search-API check (wikidata-verify-all-*/sample_check.csv);
  * quality_tier core (checksum-valid ISSN), no form_flag, no date_flag;
  * not linked by OpenAlex to a Wikidata item that is the same journal, another journal or a series
    (absent_with_openalex_qid_checked_*.csv; only "openalex_wrong_qid" rows stay eligible);
  * Crossref and OpenAlex titles, when present, are identical to the register title (normalised);
  * at most two ISSNs (print + electronic); more suggests merged journals or a title history;
  * none of its ISSNs is shared with another register journal;
  * at least one ISSN can be referenced (Crossref deposit or ISSN Portal via the ISSN-L table).

What each new item gets (every statement with a reference: P248 stated in, P854 URL, P813 retrieved):
  label     mul = journal title (Crossref title if it matches the register, else OpenAlex, else register),
            cleaned of catalogue markup (<< >>, control characters, trailing ISBD punctuation)
  descr.    en  = "academic journal published in <country>" (if P495 is added) or "academic journal"
  P31       Q737498 academic journal                     ref: Crossref (if in Crossref) else ISSN Portal
  P236      each ISSN; qualifier P437 printed matter (Q1261026) / online publication (Q1714118) only when
            Crossref declares the type                   ref: Crossref /journals/{issn}, else ISSN Portal
  P495      country of origin, only if the register country is "anchored" AND OpenAlex states the same
            country                                      ref: OpenAlex /sources/{id}
  P10283    OpenAlex ID, only if exactly one OpenAlex source and its title matches   ref: OpenAlex
  P1476     title (monolingual), only if Crossref gives one dominant language (>= 80% of works)
Not added in stage 1: P123 publisher, P571 inception, P921 subject (separate reviewed steps).

Outputs (new folder):
  creation_plans.jsonl     all eligible journals (one plan per line, for mecatebot.py)
  trial_plans.jsonl        --trial N plans (default 25), stratified: Global South first, varied countries
  trial_review.csv         the trial in human-readable form (label, ISSNs, statements, links to check by eye)
  review.csv               journals held back and why
  summary.json
"""
import argparse, collections, csv, datetime, glob, gzip, hashlib, html, json, os, re, sys, time, unicodedata

csv.field_size_limit(sys.maxsize)
DOI = "10.7910/DVN/ZMUEQL"
CHAT = "MecateBot"
SCRIPT, VERSION = "gen_journal_creations_r6.py", "r6"
SHA256 = hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest()
# language (Crossref lang_main) -> accepted script groups of the title (r3: P1476 only when they match)
LANG_SCRIPT = {**{l: {"LATIN"} for l in (
    "en es pt fr de it nl ca gl eu ro pl cs sk sl hr bs sq hu fi et lv lt sv no nb nn da is id ms tl tr az uz vi "
    "sw af ha yo ig so mt ga cy lb eo la qu gn").split()},
    **{l: {"CYRILLIC"} for l in "ru uk be bg mk kk ky tg mn".split()}, "sr": {"CYRILLIC", "LATIN"},
    **{l: {"ARABIC"} for l in "ar fa ur ps ku sd ug".split()},
    "zh": {"CJK"}, "ja": {"CJK"}, "ko": {"CJK"}, "th": {"THAI"}, "he": {"HEBREW"}, "el": {"GREEK"},
    **{l: {"DEVANAGARI"} for l in "hi mr ne sa".split()}, "bn": {"BENGALI"}, "ta": {"TAMIL"}, "te": {"TELUGU"},
    "kn": {"KANNADA"}, "ml": {"MALAYALAM"}, "gu": {"GUJARATI"}, "pa": {"GURMUKHI"}, "si": {"SINHALA"},
    "ka": {"GEORGIAN"}, "hy": {"ARMENIAN"}, "km": {"KHMER"}, "lo": {"LAO"}, "my": {"MYANMAR"}, "am": {"ETHIOPIC"}}
SCRIPT_GROUP = {"HIRAGANA": "CJK", "KATAKANA": "CJK", "HANGUL": "CJK", "CJK": "CJK", "IDEOGRAPHIC": "CJK"}
EN_MARK = {"the", "of", "and", "for", "journal", "review", "studies", "research", "international", "bulletin",
           "annals", "proceedings", "quarterly", "letters", "science", "sciences", "perspectives"}
NOT_EN_MARK = {"de", "del", "la", "las", "los", "el", "y", "e", "et", "le", "les", "des", "du", "da", "do", "dos",
               "das", "revista", "revue", "zeitschrift", "für", "und", "der", "die", "di", "della", "dan", "dergisi",
               "jurnal", "studi", "ve", "kajian", "majalah", "rivista", "tijdschrift", "och", "og", "och", "és"}
LIST_A = {"doaj_list", "dc_doaj", "cj5:doaj", "erihplus_list", "road_issn_register", "cj5:latindex-catalogo-2",
          "scielo", "redalyc", "jstage", "thaijo", "cj5:thaijo", "nepjol", "banglajol", "hrcak", "dergipark",
          "miguilim", "garuda", "openedition", "cj5:ajol", "cj5:tci_directory", "cj5:anthropological_literature"}
LEVELLED = {"kanalregister", "jufo"}          # count only with level >= 1
MEDIUM = {"ta": "print", "cr": "electronic"}  # ISSN-L table medium code -> P437 key
SRC = {
    "crossref": {"qid": "Q5188229", "url": "https://api.crossref.org/journals/{issn}"},
    "issn": {"qid": "Q70460099", "url": "https://portal.issn.org/resource/ISSN/{issn}"},
    "openalex": {"qid": "Q107507571", "url": "https://api.openalex.org/sources/{sid}"},
}
P437 = {"print": "Q1261026", "electronic": "Q1714118"}
NORTH = {"Northern America", "Western Europe", "Eastern Europe", "Northern Europe", "Southern Europe",
         "Australia and New Zealand"}
NCC = {"JP", "KR", "IL", "TW", "SG", "HK"}


def snak(prop, dv, dtype):
    return {"snaktype": "value", "property": prop, "datavalue": dv, "datatype": dtype}


def item_dv(q):
    return {"value": {"entity-type": "item", "numeric-id": int(q[1:]), "id": q}, "type": "wikibase-entityid"}


def str_dv(s):
    return {"value": s, "type": "string"}


def reference(src, today, **fmt):
    s = SRC[src]
    snaks = {"P248": [snak("P248", item_dv(s["qid"]), "wikibase-item")],
             "P854": [snak("P854", str_dv(s["url"].format(**fmt)), "url")],
             "P813": [snak("P813", {"value": {"time": f"+{today}T00:00:00Z", "timezone": 0, "before": 0, "after": 0,
                                              "precision": 11, "calendarmodel": "http://www.wikidata.org/entity/Q1985727"},
                                    "type": "time"}, "time")]}
    return {"snaks": snaks, "snaks-order": ["P248", "P854", "P813"]}


DOAJ_QID = "Q1227538"
RUNS_ROOT = "/Volumes/Fagoaga CIP/runs"
JOURNAL_TYPES = {"Q5633421", "Q737498", "Q1002697", "Q41298", "Q2217301", "Q1700470"}
SANDBOX = {"Q4115189", "Q13406268", "Q15397819"}


def doaj_reference(url, date):
    doaj_id = url.rstrip("/").rsplit("/", 1)[-1]          # https://doaj.org/toc/<ISSN> -> <ISSN> (P5115 value)
    if not re.fullmatch(r"[0-9]{4}-[0-9]{3}[0-9X]", doaj_id):
        raise ValueError(f"DOAJ URL without an ISSN: {url}")
    return {"snaks": {"P248": [snak("P248", item_dv(DOAJ_QID), "wikibase-item")],
                      "P5115": [snak("P5115", str_dv(doaj_id), "external-id")],
                      "P813": [snak("P813", {"value": {"time": f"+{date}T00:00:00Z", "timezone": 0, "before": 0, "after": 0,
                                                       "precision": 11, "calendarmodel": "http://www.wikidata.org/entity/Q1985727"},
                                             "type": "time"}, "time")]},
            "snaks-order": ["P248", "P5115", "P813"]}


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def statement(prop, dv, dtype, ref, qualifiers=None):
    st = {"mainsnak": snak(prop, dv, dtype), "type": "statement", "rank": "normal", "references": [ref]}
    if qualifiers:
        st["qualifiers"] = qualifiers
        st["qualifiers-order"] = list(qualifiers)
    return st


def norm_issn(s):
    s = (s or "").strip().upper().replace(" ", "")
    if re.fullmatch(r"\d{7}[\dX]", s):
        s = s[:4] + "-" + s[4:]
    if not re.fullmatch(r"\d{4}-\d{3}[\dX]", s) or s == "0000-0000":
        return ""
    d = s.replace("-", "")
    chk = (11 - sum(int(c) * w for c, w in zip(d[:7], range(8, 1, -1))) % 11) % 11
    return s if d[7] == ("X" if chk == 10 else str(chk)) else ""


def fix_arabic(t):
    """r4: Persian kaf -> Arabic kaf in Arabic titles (teh marbuta present); Persian titles untouched."""
    return t.replace("\u06a9", "\u0643") if "\u0629" in t and "\u06a9" in t else t


def words_of(t):
    return [w.lower() for w in re.findall(r"[^\W_]+", t)]


def is_subsequence(short, long):
    it = iter(long)
    return all(w in it for w in short)


def sentence_case_english(t):
    """r4: English-looking Latin title whose content words after the first are in lower case (>= 2 of them)."""
    if script_groups(t) != {"LATIN"}:
        return False
    ws = re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", t)
    low = {w.lower() for w in ws}
    if not (low & EN_MARK) or (low & NOT_EN_MARK):
        return False
    content = [w for w in ws[1:] if w.lower() not in SMALL and len(w) > 2]
    lower = [w for w in content if w[0].islower()]
    return len(lower) >= 2 and len(lower) == len(content)


def clean_title(t):
    t = html.unescape(t or "").replace("\u2024", ".")      # r3: ONE DOT LEADER -> full stop
    t = fix_arabic(t)                                       # r4: Persian kaf in Arabic titles
    t = re.sub(r"<<|>>|[\x00-\x1f\x7f-\x9f]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s*[/:;=,.]\s*$", "", t).strip()
    if t and t[0].islower():
        t = t[0].upper() + t[1:]
    return t


SMALL = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of", "on", "or", "the", "to", "with",
         "de", "del", "da", "das", "do", "dos", "e", "y", "la", "las", "el", "los", "en", "et", "des", "du", "le",
         "les", "di", "della", "dei", "und", "für", "der", "die", "das", "van", "voor", "dan"}


def is_caps(t):
    letters = [ch for ch in t if ch.isalpha()]
    return len(letters) >= 6 and all(ch.isupper() for ch in letters if ch.isascii() or ch.upper() != ch.lower())


def fix_case(t):
    """All-caps → title case with small words lower; 'Of'/'And' inside mixed-case titles → lower."""
    words = t.split(" ")
    out = []
    for i, w in enumerate(words):
        core = w.lower()
        after_break = i == 0 or words[i - 1] in ("/", "-", "–", ":", "=") or words[i - 1][-1:] in (":", ".", "/")
        if is_caps(t):
            w = core if (not after_break and core in SMALL) else (core[:1].upper() + core[1:])
        elif not after_break and core in SMALL and w[:1].isupper() and w[1:].islower():
            w = core
        out.append(w)
    return " ".join(out)


def top_title(field):
    """'Title A (73) | Title B (6)' → 'Title A'"""
    first = (field or "").split(" | ")[0]
    return re.sub(r"\s*\(\d+\)\s*$", "", first).strip()


def load_issnl(path, wanted):
    """ISSN-to-ISSN-L table (issn.org): issn -> (issnl, medium code), only for wanted ISSNs."""
    out = {}
    with open(path, encoding="utf-8", errors="replace") as fh:
        next(fh, None)
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2 and p[0].strip() in wanted:
                out[p[0].strip()] = (p[1].strip(), (p[2].strip() if len(p) > 2 else ""))
    return out


def load_levels(discovery):
    """ISSN -> max level (int) per channel source from Kanalregister/JUFO lists (status field 'level=N')."""
    lv = collections.defaultdict(lambda: -1)
    files = []
    for d in ("kanalregister", "kanalregister-review", "jufo", "jufo-review"):
        files += glob.glob(os.path.join(discovery, d, "*", "extra_*.csv"))
    for f in files:
        for r in csv.DictReader(open(f, newline="", encoding="utf-8")):
            m = re.search(r"level=(\d+)", r.get("status", ""))
            if not m:
                continue
            for x in re.split(r"[;|, ]+", r.get("issn", "")):
                x = norm_issn(x)
                if x:
                    lv[x] = max(lv[x], int(m.group(1)))
    return lv, len(files)


def load_title_relations(path):
    """journal_id -> number of former/later title rows in library catalogues (Alma 780/785)."""
    out = collections.Counter()
    for r in csv.DictReader(open(path, newline="", encoding="utf-8")):
        if r.get("relation") in ("former", "later"):
            out[r["journal_id"]] += 1
    return out


def load_marc023(d):
    """(journal -> set of ISSN-H 9xxx), (journal -> cluster size), (journal -> set of ISSN-L disputed by >= 2 catalogues)."""
    jh = collections.defaultdict(set)
    for r in csv.DictReader(open(os.path.join(d, "journal_issnh.csv"), newline="", encoding="utf-8")):
        if r["issnh"].startswith("9"):          # ISSN-H = 9xxx only (P14237 format constraint)
            jh[r["journal_id"]].add(r["issnh"])
    csize = {}
    for r in csv.DictReader(open(os.path.join(d, "issnh_clusters.csv"), newline="", encoding="utf-8")):
        if r["issnh"].startswith("9"):
            for j in r["journal_ids"].split("|"):
                csize[j] = max(csize.get(j, 0), int(r["n_register_journals"]))
    disputed = collections.defaultdict(set)
    for r in csv.DictReader(open(os.path.join(d, "journal_issnl_marc.csv"), newline="", encoding="utf-8")):
        if r["agrees_with_table"] == "no" and int(r["n_catalogues"] or 0) >= 2:
            disputed[r["journal_id"]].add(r["issnl_marc"])
    return jh, csize, disputed


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def char_script(ch):
    """Coarse script of a letter from its Unicode name (LATIN, CYRILLIC, GREEK, ARABIC, ...); '' for modifiers."""
    if unicodedata.category(ch) == "Lm":
        return ""
    name = unicodedata.name(ch, "")
    return name.split(" ")[0] if name else ""


def script_groups(t):
    """Script groups of the letters of a title (Japanese kana/kanji and Korean hangul/hanja = one group 'CJK')."""
    out = set()
    for ch in unicodedata.normalize("NFKD", t):     # NFKD: º/ª -> o/a, fullwidth -> ASCII
        if ch.isalpha():
            sc = char_script(ch)
            if sc:
                out.add(SCRIPT_GROUP.get(sc, sc))
    return out


def p1476_check(title, lang):
    """r3: '' if P1476 may carry this language tag, else the reason to leave P1476 out."""
    want = LANG_SCRIPT.get(lang)
    if not want:
        return f"language '{lang}' not in the script table"
    groups = script_groups(title)
    if not groups or not groups <= want:
        return f"title script {'+'.join(sorted(groups)) or '?'} does not match language '{lang}'"
    if groups == {"LATIN"}:
        words = {w.lower() for w in re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", title)}
        en_like = bool(words & EN_MARK) and not (words & NOT_EN_MARK)
        if en_like and lang != "en":
            return f"English-looking title tagged '{lang}' (language of the articles, not of the title)"
        if lang == "en" and (words & NOT_EN_MARK):
            return "title tagged 'en' but has non-English function words"
    return ""


def script_kind(t):
    """'mixed' if a word mixes scripts (homoglyphs such as Cyrillic o in a Latin word), 'nonlatin' if letters are
    outside the Latin script, 'diacritics' if Latin with accents, else 'plain'."""
    for w in re.findall(r"\w+", t):
        sc = {char_script(ch) for ch in w if ch.isalpha()} - {""}
        if len(sc) > 1:
            return "mixed"
    letters = [ch for ch in t if ch.isalpha() and char_script(ch)]
    if any(char_script(ch) != "LATIN" for ch in letters):
        return "nonlatin"
    if any(unicodedata.decomposition(ch) for ch in letters):
        return "diacritics"
    return "plain"


def apply_portal(p, today):
    """Add ISSN Portal statements to a plan: P7363 (ISSN-L) and, where Crossref did not declare the medium,
    P437 on P236 from the ISSN-L table medium code, with an ISSN Portal reference. Idempotent."""
    if p.get("portal_applied"):
        return p
    claims = p["data"]["claims"]
    for st in claims:
        if st["mainsnak"]["property"] != "P236" or "P437" in st.get("qualifiers", {}):
            continue
        x = st["mainsnak"]["datavalue"]["value"]
        m = p["portal"]["medium"].get(x)
        if not m or x in p.get("medium_conflict", []):
            continue
        st["qualifiers"] = {"P437": [snak("P437", item_dv(P437[m]), "wikibase-item")]}
        st["qualifiers-order"] = ["P437"]
        if st["references"][0]["snaks"]["P248"][0]["datavalue"]["value"]["id"] != SRC["issn"]["qid"]:
            st["references"].append(reference("issn", today, issn=x))
    l1 = p["portal"]["issnl"]
    if l1 and not any(c["mainsnak"]["property"] == "P7363" for c in claims):
        pos = max(i for i, c in enumerate(claims) if c["mainsnak"]["property"] == "P236") + 1
        claims.insert(pos, statement("P7363", str_dv(l1), "external-id", reference("issn", today, issn=l1)))
    p["portal_applied"] = True
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--register", required=True)
    ap.add_argument("--verify", required=True, help="wikidata-verify-all-*/sample_check.csv")
    ap.add_argument("--openalex-qid-check", required=True, help="absent_with_openalex_qid_checked_*.csv")
    ap.add_argument("--crossref-profile", required=True, help="crossref-journal-profile-*/journal_profile.csv")
    ap.add_argument("--crossref-issn-type", required=True, help="crossref-journal-profile-*/issn_type.csv")
    ap.add_argument("--openalex", required=True, help="openalex-sources-*/journal_openalex.csv")
    ap.add_argument("--countries", required=True, help="country_qids.json (ISO alpha-2 → QID, label)")
    ap.add_argument("--issnl-table", required=True, help="issn.org ISSN-to-ISSN-L.txt (never redistributed)")
    ap.add_argument("--title-relations", required=True, help="alma-import-*/journal_titles.csv (780/785)")
    ap.add_argument("--marc023", required=True, help="marc023-* folder (extract_marc023.py)")
    ap.add_argument("--discovery", required=True, help="discovery-*-full folder (Kanalregister/JUFO levels)")
    ap.add_argument("--issn-portal-statements", choices=["trial", "all", "none"], default="trial",
                    help="P7363 and table-based P437: trial only (default) until the ISSN IC confirms bulk use")
    ap.add_argument("--doaj", required=True, help="runs/doaj-perfil-*/revistas_doaj.tsv")
    ap.add_argument("--doaj-date", default="2026-12-02", help="date the DOAJ dump was retrieved (P813)")
    ap.add_argument("--lang-map", required=True, help="doaj_lang_qids_*.json (ISO 639-1 -> QID, from Wikidata P218)")
    ap.add_argument("--journal-check", required=True, help="articles-journalcheck-*/journal_check_by_journal_South.csv")
    ap.add_argument("--wikidata-journals", required=True, help="runs/mapa-wikidata-*/revistas.tsv.gz (dump reader)")
    ap.add_argument("--completion-trial", type=int, default=12)
    ap.add_argument("--out", required=True)
    ap.add_argument("--trial", type=int, default=13)
    ap.add_argument("--seed", type=int, default=20261114)
    ap.add_argument("--today", default=datetime.date.today().isoformat())
    a = ap.parse_args()
    if os.path.exists(a.out):
        sys.exit(f"ERROR: {a.out} exists; never overwrite outputs.")
    if not os.path.realpath(a.out).startswith(RUNS_ROOT + "/"):
        sys.exit(f"ERROR: --out must be under {RUNS_ROOT}/ (never /tmp or Black).")
    t0 = time.time()
    start_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    header = (f"CIP/CJ7 · chat: {CHAT} · {SCRIPT} {VERSION} (sha256 {SHA256[:12]}) · salida: {a.out} · "
              f"inicio {start_utc}")
    print(header, flush=True)
    print("  loading inputs (register, verdicts, Crossref, OpenAlex, ISSN-L table, catalogues)...", flush=True)

    reg = {r["journal_id"]: r for r in csv.DictReader(open(a.register, newline="", encoding="utf-8"))}
    verdict = {r["journal_id"]: r["verdict"] for r in csv.DictReader(open(a.verify, newline="", encoding="utf-8"))}
    oaq = {r["journal_id"]: r["action"].split(" ")[0]
           for r in csv.DictReader(open(a.openalex_qid_check, newline="", encoding="utf-8"))}
    crp = {r["journal_id"]: r for r in csv.DictReader(open(a.crossref_profile, newline="", encoding="utf-8"))}
    ityp = {r["issn"]: r for r in csv.DictReader(open(a.crossref_issn_type, newline="", encoding="utf-8"))}
    oa = {r["journal_id"]: r for r in csv.DictReader(open(a.openalex, newline="", encoding="utf-8"))}
    countries = json.load(open(a.countries, encoding="utf-8"))
    issn_owner = collections.defaultdict(set)
    for j, r in reg.items():
        for x in (r["issns"] + "|" + r["issns_enrichment"]).split("|"):
            x = norm_issn(x)
            if x:
                issn_owner[x].add(j)
    issnl = load_issnl(a.issnl_table, set(issn_owner))
    levels, n_level_files = load_levels(a.discovery)
    trel = load_title_relations(a.title_relations)
    jh, csize, disputed = load_marc023(a.marc023)
    type_evidence = collections.Counter()
    lmap = json.load(open(a.lang_map, encoding="utf-8"))
    lang_qid, lang_review = lmap["map"], lmap.get("review_codes", {})
    doaj, doaj_conflict = {}, set()
    for d in csv.DictReader(open(a.doaj, newline="", encoding="utf-8"), delimiter="\t"):
        owners = set()
        for x in (d["pissn"], d["eissn"]):
            x = norm_issn(x)
            if x:
                owners |= issn_owner.get(x, set())
        if len(owners) > 1:
            doaj_conflict |= owners
        if d["journal_id"] and d["languages"]:
            doaj[d["journal_id"]] = {"langs": [c for c in d["languages"].split("|") if c], "url": d["doaj_url"]}
    misassigned = {r["journal_id"] for r in csv.DictReader(open(a.journal_check, newline="", encoding="utf-8"))}

    def doaj_lang(j):
        """(P407 statements, problem): problem holds the journal; ([], '') if no DOAJ language."""
        d = doaj.get(j)
        if not d:
            return [], ""
        if j in doaj_conflict:
            return [], "DOAJ record with ISSNs of more than one register journal"
        bad = [c for c in d["langs"] if c not in lang_qid or c in lang_review]
        if bad:
            return [], f"DOAJ language code needs human check: {' '.join(bad)}"
        sts = [statement("P407", item_dv(lang_qid[c]["qid"]), "wikibase-item", doaj_reference(d["url"], a.doaj_date))
               for c in dict.fromkeys(d["langs"])]
        return sts, ""

    os.makedirs(a.out)
    plans, review = [], []
    reasons = collections.Counter()

    def hold(j, why):
        reasons[re.sub(r"\s*\(.*$", "", why.split(":")[0]).strip()] += 1
        review.append({"journal_id": j, "title": reg.get(j, {}).get("title", ""), "reason": why})

    total = len(verdict)
    last_print = [0.0]

    def progress(n, force=False):
        now = time.time()
        if not force and n % 2000 and now - last_print[0] < 300:
            return
        last_print[0] = now
        el = now - t_loop
        eta = el / n * (total - n) if n else 0
        end_local = datetime.datetime.now() + datetime.timedelta(seconds=eta)
        print(f"[{100 * n / total:5.1f} %] {n:,}/{total:,} revistas · {el / 60:.1f} min · ETA {eta / 60:.1f} min "
              f"(≈ {end_local:%Y-%m-%d %H:%M} local)", flush=True)

    t_loop = time.time()
    print(f"  inputs loaded in {(t_loop - t0) / 60:.1f} min; checking {total:,} journals", flush=True)
    for n_seen, (j, v) in enumerate(verdict.items(), 1):
        progress(n_seen)
        if v != "absent":
            continue
        r = reg.get(j)
        if not r:
            hold(j, "not in register"); continue
        if r.get("scope_status") or r.get("candidate_status"):
            hold(j, f"register scope/candidate status: {r.get('scope_status') or r.get('candidate_status')}"); continue
        if r["quality_tier"] != "core":
            hold(j, f"quality_tier: {r['quality_tier']}"); continue
        if j in misassigned:
            hold(j, "in the list of misassigned DOIs (buzón #2): check openalex_id, ISSN and title first"); continue
        p407, lang_problem = doaj_lang(j)
        if lang_problem:
            hold(j, lang_problem); continue
        if r["form_flag"]:
            hold(j, f"form_flag: {r['form_flag']}"); continue
        if r["date_flag"]:
            hold(j, f"date_flag: {r['date_flag']}"); continue
        if j in oaq and oaq[j] != "openalex_wrong_qid":
            hold(j, f"OpenAlex links a Wikidata item: {oaq[j]}"); continue
        c, o = crp.get(j), oa.get(j)
        if c and c.get("cr_title_matches_register") not in ("yes", "", None):
            hold(j, f"Crossref title not identical to register ({c.get('cr_title_matches_register')})"); continue
        if o and o.get("oa_title_matches_register") not in ("yes", "", None):
            hold(j, f"OpenAlex title not identical to register ({o.get('oa_title_matches_register')})"); continue
        issns = sorted({norm_issn(x) for x in r["issns"].split("|") if norm_issn(x)})
        if not issns:
            hold(j, "no checksum-valid identity ISSN"); continue
        if len(issns) > 2:
            hold(j, f"more than two ISSNs ({len(issns)}): possible merged journals or title history"); continue
        shared = [x for x in issns if len(issn_owner[x]) > 1]
        if shared:
            hold(j, f"ISSN shared with another register journal: {' '.join(shared)}"); continue
        enrich = sorted({norm_issn(x) for x in r["issns_enrichment"].split("|") if norm_issn(x)} - set(issns))
        if any(x.startswith("9") for x in issns + enrich):
            hold(j, "ISSN-H in the ISSN fields (9xxx): review"); continue
        # one item per journal across title changes
        if trel.get(j):
            hold(j, f"title history in library catalogues (780/785: {trel[j]})"); continue
        if csize.get(j, 0) >= 2:
            hold(j, f"ISSN-H shared with {csize[j] - 1} other register journal(s): title history"); continue
        if len(jh.get(j, ())) > 1:
            hold(j, f"several ISSN-H in catalogues: {' '.join(sorted(jh[j]))}"); continue
        ls = {issnl[x][0] for x in issns if x in issnl}   # > 1: separate ISSN records; no P7363, not in the trial
        # P31 evidence (A curated scholarly list, B scholarly metadata)
        srcs = {s.strip() for s in r["sources"].split("|")}
        ev = sorted(srcs & LIST_A)
        for s in LEVELLED & srcs:
            if max((levels.get(x, -1) for x in issns + enrich), default=-1) >= 1:
                ev.append(f"{s}>=1")
        c0, o0 = crp.get(j) or {}, oa.get(j) or {}
        if not ev:
            if fnum(c0.get("pct_refs")) >= 10:
                ev.append("crossref_refs")
            elif fnum(c0.get("pct_authors_affiliation")) >= 10:
                ev.append("crossref_affiliations")
            elif fnum(c0.get("pct_abstract")) >= 30:
                ev.append("crossref_abstracts")
            elif o0.get("oa_type") == "journal" and o0.get("is_core") in ("True", "true", "1") \
                    and fnum(o0.get("oa_works")) >= 20:
                ev.append("openalex_core")
        if not ev:
            hold(j, "no evidence of an academic journal (type rule A/B)"); continue
        type_evidence["A" if (set(ev) & LIST_A or any(e.endswith(">=1") for e in ev)) else "B"] += 1
        in_issn_portal = "issn_l_table" in r["sources"] or "issn_ranges" in r["sources"]

        # label
        if c and c.get("cr_title_matches_register") == "yes" and top_title(c["cr_titles_top"]):
            label, label_src = clean_title(top_title(c["cr_titles_top"])), "crossref"
        elif o and o.get("oa_title_matches_register") == "yes" and o.get("oa_display_name"):
            label, label_src = clean_title(o["oa_display_name"]), "openalex"
        else:
            label, label_src = clean_title(r["title"]), "register"
        if is_caps(label):
            alts = [clean_title(x) for x in (o.get("oa_display_name") if o else "", r["title"]) if x]
            alts = [x for x in alts if x and not is_caps(x)]
            if alts:
                label = alts[0]
        reg_clean = fix_case(clean_title(r["title"]))
        lw, rw = words_of(label), words_of(reg_clean)
        extra = collections.Counter(rw) - collections.Counter(lw)
        if label_src != "register" and extra and sum(extra.values()) <= 3 and set(extra) <= SMALL \
                and lw and rw[0] == lw[0] and is_subsequence(lw, rw) and not sentence_case_english(reg_clean) \
                and "&" not in label and not (collections.Counter(re.findall(r"[,:;()]", label))
                                              - collections.Counter(re.findall(r"[,:;()]", reg_clean))) \
                and sum(ch.isupper() for ch in reg_clean) >= sum(ch.isupper() for ch in label):
            hold(j, f"source label lost small words of the register title ({label_src}: {label} | register: {reg_clean}): needs manual check"); continue
        label = fix_case(label)
        if sentence_case_english(label):
            hold(j, "English title in sentence case (needs manual casing)"); continue
        letters = [ch for ch in label if ch.isalpha() and ch.upper() != ch.lower()]
        if len(letters) > 6 and sum(ch.isupper() for ch in letters) > 0.8 * len(letters):
            hold(j, "label mostly in capitals (needs manual casing)"); continue
        if not label or len(label) > 250:
            hold(j, "no usable title"); continue
        if script_kind(label) == "mixed":
            hold(j, "label mixes scripts inside a word (homoglyphs): needs manual check"); continue
        if len(script_groups(label)) > 1:
            hold(j, f"label combines titles in two scripts ({'+'.join(sorted(script_groups(label)))}): needs manual check"); continue
        if " / " in label or " | " in label or " = " in label:
            hold(j, "title with ' / ', ' | ' or ' = ' (parallel title or statement of responsibility): needs manual check"); continue

        claims, notes = [], []
        # P236
        p236 = []
        for x in issns:
            t = ityp.get(x)
            if t and (int(t["print"] or 0) + int(t["electronic"] or 0)) > 0:
                q = {}
                if t["declared_type"] in P437:
                    q = {"P437": [snak("P437", item_dv(P437[t["declared_type"]]), "wikibase-item")]}
                p236.append(statement("P236", str_dv(x), "external-id", reference("crossref", a.today, issn=x), q))
            elif in_issn_portal:
                p236.append(statement("P236", str_dv(x), "external-id", reference("issn", a.today, issn=x)))
        if not p236:
            hold(j, "no referenceable ISSN"); continue
        main_src = "crossref" if any(s["references"][0]["snaks"]["P248"][0]["datavalue"]["value"]["id"] == SRC["crossref"]["qid"]
                                     for s in p236) else "issn"
        main_issn = next((x for x in issns if ityp.get(x)), issns[0]) if main_src == "crossref" else issns[0]
        claims.append(statement("P31", item_dv("Q737498"), "wikibase-item", reference(main_src, a.today, issn=main_issn)))
        claims += p236
        # P495
        country = ""
        cc = r["country_code"]
        if r["country_status"] == "anchored" and o and o.get("oa_country_hint") == cc and cc in countries:
            sid = o["openalex_ids"].split(" | ")[0]
            claims.append(statement("P495", item_dv(countries[cc]["qid"]), "wikibase-item",
                                    reference("openalex", a.today, sid=sid)))
            country = countries[cc]["label"]
        # P10283
        if o and o.get("n_openalex_sources") == "1" and o.get("oa_title_matches_register") == "yes":
            sid = o["openalex_ids"].strip()
            claims.append(statement("P10283", str_dv(sid), "external-id", reference("openalex", a.today, sid=sid)))
        # P1476 (r3: only when the title's script and the language agree)
        p1476_skipped = ""
        if c and c.get("lang_main") and float(c.get("pct_lang_main") or 0) >= 80 and label_src == "crossref" \
                and re.fullmatch(r"[a-z]{2,3}", c["lang_main"]):
            p1476_skipped = p1476_check(label, c["lang_main"])
        if c and c.get("lang_main") and float(c.get("pct_lang_main") or 0) >= 80 and label_src == "crossref" \
                and re.fullmatch(r"[a-z]{2,3}", c["lang_main"]) and not p1476_skipped:
            claims.append(statement("P1476", {"value": {"text": label, "language": c["lang_main"]},
                                              "type": "monolingualtext"}, "monolingualtext",
                                    reference("crossref", a.today, issn=main_issn)))
        claims += p407
        desc = f"academic journal published in {country}" if country else "academic journal"
        g = "unknown" if not r["region"] else ("North" if r["region"] in NORTH or cc in NCC else "South")
        # ISSN Portal statements (kept apart; applied to trial plans, or to all with --issn-portal-statements all)
        portal = {"issnl": "", "medium": {}}
        if len(ls) == 1:
            l1 = next(iter(ls))
            if l1 not in disputed.get(j, set()) and not disputed.get(j):
                portal["issnl"] = l1
        medium_conflict = []
        for x in issns:
            if x in issnl and issnl[x][1] in MEDIUM:
                portal["medium"][x] = MEDIUM[issnl[x][1]]
                cr_type = (ityp.get(x) or {}).get("declared_type")
                if cr_type in P437 and cr_type != MEDIUM[issnl[x][1]]:
                    medium_conflict.append(x)
        final_medium = {}
        for x in issns:
            cr_type = (ityp.get(x) or {}).get("declared_type")
            final_medium[x] = cr_type if cr_type in P437 else portal["medium"].get(x, "")
        plans.append({
            "action": "create", "plan_id": f"new:{j}", "qid": None, "journal_id": j, "title": label,
            "label_source": label_src, "register_title": r["title"], "country_code": cc, "north_south": g,
            "match_issns": issns, "search_issns": sorted(set(issns) | set(enrich)),
            "search_issnh": sorted(jh.get(j, ())), "type_evidence": ev, "portal": portal,
            "doaj_languages": doaj.get(j, {}).get("langs", []) if p407 else [],
            "script_kind": script_kind(label), "p1476_skipped": p1476_skipped, "issnl_ambiguous": len(ls) > 1, "medium_conflict": medium_conflict,
            "medium_pair_ok": len(issns) == 1 or sorted(final_medium.values()) == ["electronic", "print"],
            "summary_note": f"source: CIP Journal Register v1.0 doi:{DOI}, journal_id {j}",
            "search_titles": sorted({label, clean_title(r["title"])} | ({r["title"].strip()} - {""})
                                    | ({top_title(c["cr_titles_top"]).strip()} - {""} if c else set())),
            "data": {"labels": {"mul": {"language": "mul", "value": label}},
                     "descriptions": {"en": {"language": "en", "value": desc}},
                     "claims": claims}})

    progress(total, force=True)
    if a.issn_portal_statements == "all":
        for p in plans:
            apply_portal(p, a.today)
    with open(os.path.join(a.out, "creation_plans.jsonl"), "w", encoding="utf-8") as f:
        for p in plans:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    # trial: South first, one per country before repeating, rich plans preferred; no ISSN-H journals (P14237 is a
    # later step); edge cases first: non-Latin script, diacritics, print+online pairs
    # r4: stable order (hash of seed + journal_id) instead of shuffling the whole pool, so that a rule that removes a
    # few journals does not reshuffle the rest of the trial
    pool = [p for p in plans if any(c["mainsnak"]["property"] == "P495" for c in p["data"]["claims"])
            and any(c["mainsnak"]["property"] == "P407" for c in p["data"]["claims"])
            and not p["search_issnh"] and not p["issnl_ambiguous"] and not p["medium_conflict"] and p["medium_pair_ok"]]
    pool.sort(key=lambda p: (p["north_south"] != "South", -len(p["data"]["claims"]),
                             hashlib.sha256(f"{a.seed}:{p['journal_id']}".encode()).hexdigest()))
    trial, seen_cc = [], collections.Counter()
    quotas = [("nonlatin", lambda p: p["script_kind"] == "nonlatin", 4),
              ("diacritics", lambda p: p["script_kind"] == "diacritics", 4),
              ("print+online", lambda p: len(p["match_issns"]) == 2, 5)]
    for _, test, n in quotas:
        k = 0
        for p in pool:
            if len(trial) >= a.trial or k >= n:
                break
            if p in trial or seen_cc[p["country_code"]] >= 1 or not test(p):
                continue
            trial.append(p); seen_cc[p["country_code"]] += 1; k += 1
    for limit in (1, 2, 3, 99):
        for p in pool:
            if len(trial) >= a.trial:
                break
            if p in trial or seen_cc[p["country_code"]] >= limit:
                continue
            if p["north_south"] == "North" and sum(1 for t in trial if t["north_south"] == "South") < int(a.trial * 0.6) \
                    and limit < 99:
                continue
            trial.append(p)
            seen_cc[p["country_code"]] += 1
    if a.issn_portal_statements in ("trial", "all"):
        for p in trial:
            apply_portal(p, a.today)
    with open(os.path.join(a.out, "trial_plans.jsonl"), "w", encoding="utf-8") as f:
        for p in trial:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    with open(os.path.join(a.out, "trial_review.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["journal_id", "label (mul)", "description (en)", "label_source", "register_title", "country",
                    "north_south", "script", "p1476_skipped", "type_evidence", "search_issns", "statements", "issn_portal", "crossref",
                    "openalex"])
        for p in trial:
            cl = p["data"]["claims"]
            st = []
            for c in cl:
                v = c["mainsnak"]["datavalue"]["value"]
                v = v.get("id") or v.get("text") if isinstance(v, dict) else v
                q = c.get("qualifiers", {}).get("P437")
                src = c["references"][0]["snaks"]["P248"][0]["datavalue"]["value"]["id"]
                st.append(f"{c['mainsnak']['property']}={v}" + (f"[P437={q[0]['datavalue']['value']['id']}]" if q else "")
                          + f" <{src}>")
            sid = next((c["mainsnak"]["datavalue"]["value"] for c in cl if c["mainsnak"]["property"] == "P10283"), "")
            w.writerow([p["journal_id"], p["title"], p["data"]["descriptions"]["en"]["value"], p["label_source"],
                        p["register_title"], p["country_code"], p["north_south"], p["script_kind"], p.get("p1476_skipped", ""),
                        " ".join(p["type_evidence"]), " ".join(p["search_issns"]), " ; ".join(st),
                        " ".join(f"https://portal.issn.org/resource/ISSN/{x}" for x in p["match_issns"]),
                        f"https://api.crossref.org/journals/{p['match_issns'][0]}",
                        f"https://openalex.org/{sid}" if sid else ""])
    # ---- completion plans: journal language from DOAJ on existing items without P407
    print("  completion plans: reading the Wikidata journal items (dump reader)...", flush=True)
    items, issn_items = {}, collections.defaultdict(set)
    with gzip.open(a.wikidata_journals, "rt", encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            q = row["qid"]
            iss = {norm_issn(x) for x in row["p236"].split("|") if norm_issn(x)}
            items[q] = {"p31": set(row["p31"].split("|")) - {""}, "issns": iss, "p407": row["p407"], "label": row["label"]}
            for x in iss:
                issn_items[x].add(q)
    completions, comp_reasons = [], collections.Counter()
    for j, d in doaj.items():
        r = reg.get(j)
        if not r or r.get("scope_status") or r.get("candidate_status") or r["quality_tier"] != "core":
            comp_reasons["not core / out of scope"] += 1; continue
        issns = sorted({norm_issn(x) for x in r["issns"].split("|") if norm_issn(x)})
        qs = set().union(*(issn_items.get(x, set()) for x in issns)) if issns else set()
        if not qs:
            comp_reasons["no item (creation side)"] += 1; continue
        if len(qs) > 1:
            comp_reasons["ISSN on several items (never edited, reported)"] += 1; continue
        q = next(iter(qs)); it = items[q]
        if q in SANDBOX:
            comp_reasons["sandbox item"] += 1; continue
        if not (it["p31"] & JOURNAL_TYPES):
            comp_reasons["item is not typed as a journal"] += 1; continue
        if any(issn_owner.get(x, set()) - {j} for x in it["issns"]):
            comp_reasons["item carries an ISSN of another register journal"] += 1; continue
        if it["p407"]:
            comp_reasons["item already has P407"] += 1; continue
        if j in misassigned:
            comp_reasons["misassigned DOI list (buzón #2)"] += 1; continue
        p407, problem = doaj_lang(j)
        if problem or not p407:
            comp_reasons[problem or "no language"] += 1; continue
        enrich = sorted({norm_issn(x) for x in r["issns_enrichment"].split("|") if norm_issn(x)} - set(issns))
        g = "unknown" if not r["region"] else ("North" if r["region"] in NORTH or r["country_code"] in NCC else "South")
        completions.append({
            "action": "complete", "plan_id": f"lang:{q}", "qid": q, "journal_id": j, "title": it["label"] or r["title"],
            "register_title": r["title"], "country_code": r["country_code"], "north_south": g,
            "match_issns": sorted(set(issns) & it["issns"]), "search_issns": sorted(set(issns) | set(enrich)),
            "doaj_languages": doaj[j]["langs"],
            "summary_note": f"journal language from DOAJ (CC0); CIP Journal Register v1.0 doi:{DOI}, journal_id {j}",
            "data": {"claims": p407}})
        comp_reasons["eligible"] += 1
    with open(os.path.join(a.out, "completion_plans.jsonl"), "w", encoding="utf-8") as f:
        for p in completions:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    completions.sort(key=lambda p: (p["north_south"] != "South",
                                    hashlib.sha256(f"{a.seed}:{p['journal_id']}".encode()).hexdigest()))
    ctrial, seen_c = [], collections.Counter()
    for limit in (1, 2, 99):
        for p in completions:
            if len(ctrial) >= a.completion_trial:
                break
            if p in ctrial or seen_c[p["country_code"]] >= limit:
                continue
            ctrial.append(p); seen_c[p["country_code"]] += 1
    with open(os.path.join(a.out, "completion_trial_plans.jsonl"), "w", encoding="utf-8") as f:
        for p in ctrial:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    with open(os.path.join(a.out, "tanda01_plans.jsonl"), "w", encoding="utf-8") as f:
        for p in trial + ctrial:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    with open(os.path.join(a.out, "tanda01_review.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["plan_id", "action", "qid", "journal_id", "title", "country", "north_south", "doaj_languages",
                    "properties", "check_wikidata", "check_doaj"])
        for p in trial + ctrial:
            w.writerow([p["plan_id"], p["action"], p.get("qid") or "", p["journal_id"], p["title"], p["country_code"],
                        p["north_south"], " ".join(p.get("doaj_languages", [])),
                        " ".join(c["mainsnak"]["property"] for c in p["data"]["claims"]),
                        f"https://www.wikidata.org/wiki/{p['qid']}" if p.get("qid") else "",
                        doaj.get(p["journal_id"], {}).get("url", "")])

    with open(os.path.join(a.out, "review.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["journal_id", "title", "reason"])
        w.writeheader()
        w.writerows(review)
    prop_counts = collections.Counter(c["mainsnak"]["property"] for p in plans for c in p["data"]["claims"])
    s = {"chat": CHAT, "script": SCRIPT, "version": VERSION, "sha256": SHA256, "start_utc": start_utc,
         "end_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
         "percent_done": 100.0, "status": "done",
         "run_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
         "register": a.register, "dataverse_doi": DOI, "issn_portal_statements": a.issn_portal_statements,
         "level_files": n_level_files, "type_evidence": dict(type_evidence),
         "plans_with_enrichment_issns": sum(1 for p in plans if len(p["search_issns"]) > len(p["match_issns"])),
         "plans_with_issnh": sum(1 for p in plans if p["search_issnh"]),
         "plans_with_issnl_available": sum(1 for p in plans if p["portal"]["issnl"]),
         "plans_with_several_issnl": sum(1 for p in plans if p["issnl_ambiguous"]),
         "plans_with_medium_conflict": sum(1 for p in plans if p["medium_conflict"]),
         "p1476_added": sum(1 for p in plans if any(c["mainsnak"]["property"] == "P1476" for c in p["data"]["claims"])),
         "p1476_skipped_r3": dict(collections.Counter(re.sub(r"'[^']*'", "'x'", p["p1476_skipped"])
                                                      for p in plans if p["p1476_skipped"])),
         "trial_script_kinds": dict(collections.Counter(p["script_kind"] for p in trial)),
         "absent_verdicts": sum(1 for v in verdict.values() if v == "absent"), "eligible_plans": len(plans),
         "held_for_review": len(review), "review_reasons": dict(reasons.most_common()),
         "statements": dict(prop_counts), "plans_with_P495": sum(1 for p in plans if any(
             c["mainsnak"]["property"] == "P495" for c in p["data"]["claims"])),
         "label_sources": dict(collections.Counter(p["label_source"] for p in plans)),
         "by_region": dict(collections.Counter(p["north_south"] for p in plans)),
         "trial": len(trial), "trial_by_region": dict(collections.Counter(p["north_south"] for p in trial)),
         "trial_countries": dict(collections.Counter(p["country_code"] for p in trial)), "today": a.today,
         "inputs_sha256": {k: sha_file(v) for k, v in (("register", a.register), ("doaj", a.doaj), ("lang_map", a.lang_map),
                                                       ("journal_check", a.journal_check),
                                                       ("wikidata_journals", a.wikidata_journals))},
         "doaj_journals_in_register": len(doaj), "doaj_conflict_journals": len(doaj_conflict),
         "plans_with_P407": sum(1 for p in plans if any(c["mainsnak"]["property"] == "P407" for c in p["data"]["claims"])),
         "completion_plans": len(completions), "completion_reasons": dict(comp_reasons.most_common()),
         "completion_trial": len(ctrial), "tanda01": len(trial) + len(ctrial)}
    with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1, ensure_ascii=False)
    print(json.dumps(s, indent=1, ensure_ascii=False))
    print(header.replace(" · inicio ", " · fin " + s["end_utc"] + " · inicio "), flush=True)


if __name__ == "__main__":
    main()
