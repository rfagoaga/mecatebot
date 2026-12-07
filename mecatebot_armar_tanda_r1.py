#!/usr/bin/env python3
"""mecatebot_armar_tanda_r1.py (r1, 2026-12-07) — MecateBot: build one run's plan list from the generator output.

What goes in (Chi, 7 Dec: first what we are sure of and what we can enrich; no plan that needs human review):
  1. the tanda01 plans (trial creations with P7363 + completion trial), minus --exclude;
  2. every other creation plan that already carries a sourced journal language (P407 from DOAJ);
  3. every other completion plan (journal language from DOAJ on an existing item).
Plans already created/edited in earlier runs (--done-logs edit_log.jsonl files) are left out.
Order: Global South first, then the rest; stable (hash of journal_id), so a rerun gives the same list.
Plans the generator held (review.csv) are never here. The runner (mecatebot_titulos_r4_2.py) re-checks every plan
live and sends anything doubtful to review without stopping.

Output (new folder under /Volumes/Fagoaga CIP/runs/): plans.jsonl, plans_review.csv (one line per plan), summary.json.
Next step: mecatebot_titulos_r4_2.py --write-scope-draft on plans.jsonl -> Chi approves -> live run in blocks of 50.
"""
import argparse, collections, csv, datetime, hashlib, json, os, sys, time

CHAT = "MecateBot"
SCRIPT, VERSION = "mecatebot_armar_tanda_r1.py", "r1"
SHA256 = hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest()
RUNS_ROOT = "/Volumes/Fagoaga CIP/runs"


def read_jsonl(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def has_p407(p):
    return any(c["mainsnak"]["property"] == "P407" and c.get("references") for c in p["data"]["claims"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gen", required=True, help="folder of gen_journal_creations_r5.py")
    ap.add_argument("--exclude", default="", help="plan_ids to leave out, comma separated")
    ap.add_argument("--done-logs", nargs="*", default=[], help="edit_log.jsonl of earlier live runs")
    ap.add_argument("--max-plans", type=int, default=0, help="0 = all")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if os.path.exists(a.out):
        sys.exit(f"ERROR: {a.out} exists; never overwrite outputs.")
    if not os.path.realpath(a.out).startswith(RUNS_ROOT + "/"):
        sys.exit(f"ERROR: --out must be under {RUNS_ROOT}/")
    start = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    t0 = time.time()
    header = f"CIP/CJ7 · chat: {CHAT} · {SCRIPT} {VERSION} (sha256 {SHA256[:12]}) · salida: {a.out} · inicio {start}"
    print(header, flush=True)

    exclude = {x.strip() for x in a.exclude.split(",") if x.strip()}
    done = set()
    for lf in a.done_logs:
        for x in read_jsonl(lf):
            if x.get("result") in ("created", "edited", "corrected"):
                done.add(x.get("plan_qid"))
    files = {k: os.path.join(a.gen, f) for k, f in (("tanda01", "tanda01_plans.jsonl"), ("create", "creation_plans.jsonl"),
                                                    ("complete", "completion_plans.jsonl"))}
    tanda01 = read_jsonl(files["tanda01"])
    creates = read_jsonl(files["create"])
    completes = read_jsonl(files["complete"])
    total_in = len(creates) + len(completes)

    def order(p):
        return (p.get("north_south") != "South", hashlib.sha256(p["journal_id"].encode()).hexdigest())

    seen, plans, why_out = set(), [], collections.Counter()

    def take(p, group):
        pid = p["plan_id"]
        if pid in seen:
            return
        seen.add(pid)
        if pid in exclude:
            why_out["excluded by Chi"] += 1; return
        if pid in done:
            why_out["already done in an earlier run"] += 1; return
        if p["action"] == "create" and not has_p407(p):
            why_out["creation without DOAJ language (later, with other sources)"] += 1; return
        p = dict(p); p["tanda_group"] = group
        plans.append(p)

    for i, p in enumerate(tanda01, 1):
        take(p, "tanda01")
    for p in sorted(creates, key=order):
        take(p, "create_with_language")
    for p in sorted(completes, key=order):
        take(p, "complete_language")
    for p in creates:              # count the rest for the summary
        if p["plan_id"] not in seen:
            seen.add(p["plan_id"])
            why_out["creation without DOAJ language (later, with other sources)"] += 1
    if a.max_plans:
        plans = plans[:a.max_plans]
    print(f"[100.0 %] {total_in:,}/{total_in:,} plans read · {(time.time() - t0) / 60:.1f} min", flush=True)

    os.makedirs(a.out)
    with open(os.path.join(a.out, "plans.jsonl"), "w", encoding="utf-8") as fh:
        for p in plans:
            fh.write(json.dumps(p, ensure_ascii=False) + "\n")
    with open(os.path.join(a.out, "plans_review.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["n", "plan_id", "group", "action", "qid", "journal_id", "title", "country", "north_south", "properties"])
        for n, p in enumerate(plans, 1):
            w.writerow([n, p["plan_id"], p["tanda_group"], p["action"], p.get("qid") or "", p["journal_id"], p["title"],
                        p.get("country_code", ""), p.get("north_south", ""),
                        " ".join(c["mainsnak"]["property"] for c in p["data"]["claims"])])
    s = {"chat": CHAT, "script": SCRIPT, "version": VERSION, "sha256": SHA256, "start_utc": start,
         "end_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
         "percent_done": 100.0, "status": "done", "gen_folder": a.gen,
         "inputs_sha256": {k: hashlib.sha256(open(v, "rb").read()).hexdigest() for k, v in files.items()},
         "done_logs": a.done_logs, "excluded": sorted(exclude), "plans": len(plans),
         "by_group": dict(collections.Counter(p["tanda_group"] for p in plans)),
         "by_action": dict(collections.Counter(p["action"] for p in plans)),
         "by_region": dict(collections.Counter(p.get("north_south", "") for p in plans)),
         "with_P7363": sum(1 for p in plans if any(c["mainsnak"]["property"] == "P7363" for c in p["data"]["claims"])),
         "left_out": dict(why_out.most_common()), "blocks_of_50": -(-len(plans) // 50)}
    with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(s, fh, indent=1, ensure_ascii=False)
    print(json.dumps(s, indent=1, ensure_ascii=False))
    print(header.replace(" · inicio ", " · fin " + s["end_utc"] + " · inicio "), flush=True)


if __name__ == "__main__":
    main()
