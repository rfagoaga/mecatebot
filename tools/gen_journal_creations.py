#!/usr/bin/env python3
"""
gen_journal_creations.py — MecateBot stage 1: creation plans for register journals verified ABSENT from
Wikidata. Offline (no network). Writes plans for mecatebot.py (action "create"); never edits Wikidata.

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
import argparse, collections, csv, datetime, html, json, os, random, re, sys

csv.field_size_limit(sys.maxsize)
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


def clean_title(t):
    t = html.unescape(t or "")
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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--register", required=True)
    ap.add_argument("--verify", required=True, help="wikidata-verify-all-*/sample_check.csv")
    ap.add_argument("--openalex-qid-check", required=True, help="absent_with_openalex_qid_checked_*.csv")
    ap.add_argument("--crossref-profile", required=True, help="crossref-journal-profile-*/journal_profile.csv")
    ap.add_argument("--crossref-issn-type", required=True, help="crossref-journal-profile-*/issn_type.csv")
    ap.add_argument("--openalex", required=True, help="openalex-sources-*/journal_openalex.csv")
    ap.add_argument("--countries", required=True, help="country_qids.json (ISO alpha-2 → QID, label)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--trial", type=int, default=25)
    ap.add_argument("--seed", type=int, default=20261114)
    ap.add_argument("--today", default=datetime.date.today().isoformat())
    a = ap.parse_args()
    if os.path.exists(a.out):
        sys.exit(f"ERROR: {a.out} exists; never overwrite outputs.")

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

    os.makedirs(a.out)
    plans, review = [], []
    reasons = collections.Counter()

    def hold(j, why):
        reasons[why.split(":")[0]] += 1
        review.append({"journal_id": j, "title": reg.get(j, {}).get("title", ""), "reason": why})

    for j, v in verdict.items():
        if v != "absent":
            continue
        r = reg.get(j)
        if not r:
            hold(j, "not in register e21"); continue
        if r["quality_tier"] != "core":
            hold(j, f"quality_tier: {r['quality_tier']}"); continue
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
        label = fix_case(label)
        letters = [ch for ch in label if ch.isalpha() and ch.upper() != ch.lower()]
        if len(letters) > 6 and sum(ch.isupper() for ch in letters) > 0.8 * len(letters):
            hold(j, "label mostly in capitals (needs manual casing)"); continue
        if not label or len(label) > 250:
            hold(j, "no usable title"); continue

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
        # P1476
        if c and c.get("lang_main") and float(c.get("pct_lang_main") or 0) >= 80 and label_src == "crossref" \
                and re.fullmatch(r"[a-z]{2,3}", c["lang_main"]):
            claims.append(statement("P1476", {"value": {"text": label, "language": c["lang_main"]},
                                              "type": "monolingualtext"}, "monolingualtext",
                                    reference("crossref", a.today, issn=main_issn)))
        desc = f"academic journal published in {country}" if country else "academic journal"
        g = "unknown" if not r["region"] else ("North" if r["region"] in NORTH or cc in NCC else "South")
        plans.append({
            "action": "create", "plan_id": f"new:{j}", "qid": None, "journal_id": j, "title": label,
            "label_source": label_src, "register_title": r["title"], "country_code": cc, "north_south": g,
            "match_issns": issns, "search_titles": sorted({label, clean_title(r["title"])}),
            "data": {"labels": {"mul": {"language": "mul", "value": label}},
                     "descriptions": {"en": {"language": "en", "value": desc}},
                     "claims": claims}})

    with open(os.path.join(a.out, "creation_plans.jsonl"), "w", encoding="utf-8") as f:
        for p in plans:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    # trial: South first, one per country before repeating, rich plans (Crossref + OpenAlex) preferred
    rnd = random.Random(a.seed)
    pool = [p for p in plans if any(c["mainsnak"]["property"] == "P495" for c in p["data"]["claims"])]
    rnd.shuffle(pool)
    pool.sort(key=lambda p: (p["north_south"] != "South", -len(p["data"]["claims"])))
    trial, seen_cc = [], collections.Counter()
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
    with open(os.path.join(a.out, "trial_plans.jsonl"), "w", encoding="utf-8") as f:
        for p in trial:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    with open(os.path.join(a.out, "trial_review.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["journal_id", "label (mul)", "description (en)", "label_source", "register_title", "country",
                    "north_south", "statements", "issn_portal", "crossref", "openalex"])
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
                        p["register_title"], p["country_code"], p["north_south"], " ; ".join(st),
                        " ".join(f"https://portal.issn.org/resource/ISSN/{x}" for x in p["match_issns"]),
                        f"https://api.crossref.org/journals/{p['match_issns'][0]}",
                        f"https://openalex.org/{sid}" if sid else ""])
    with open(os.path.join(a.out, "review.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["journal_id", "title", "reason"])
        w.writeheader()
        w.writerows(review)
    prop_counts = collections.Counter(c["mainsnak"]["property"] for p in plans for c in p["data"]["claims"])
    s = {"script": "gen_journal_creations.py", "run_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
         "absent_verdicts": sum(1 for v in verdict.values() if v == "absent"), "eligible_plans": len(plans),
         "held_for_review": len(review), "review_reasons": dict(reasons.most_common()),
         "statements": dict(prop_counts), "plans_with_P495": sum(1 for p in plans if any(
             c["mainsnak"]["property"] == "P495" for c in p["data"]["claims"])),
         "label_sources": dict(collections.Counter(p["label_source"] for p in plans)),
         "by_region": dict(collections.Counter(p["north_south"] for p in plans)),
         "trial": len(trial), "trial_by_region": dict(collections.Counter(p["north_south"] for p in trial)),
         "trial_countries": dict(collections.Counter(p["country_code"] for p in trial)), "today": a.today}
    with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1, ensure_ascii=False)
    print(json.dumps(s, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
