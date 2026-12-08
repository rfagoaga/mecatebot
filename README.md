# MecateBot

Research bot for Wikidata operated by [Romano1920](https://www.wikidata.org/wiki/User:Romano1920).
A *mecate* is a rope: MecateBot ties together journals, articles and citations of the social
sciences and humanities, with particular attention to the Global South.

Approval request: https://www.wikidata.org/wiki/Wikidata:Requests_for_permissions/Bot/MecateBot
Data source: CIP Journal Register v1.0, Harvard Dataverse, https://doi.org/10.7910/DVN/ZMUEQL (CC0).
Project: Citational Invisibility Project (CIP).

## Stages
1. **Journals** – complete existing items and create missing journals with ISSN (this repository, current work).
2. **Articles** – create/complete article items from Crossref/DataCite metadata (separate request, later).
3. **Citations** – add P2860 from checked reference lists (separate request, later).

## Current scripts (stage 1)
| file | role | sha256 (first 12) |
|---|---|---|
| `mecatebot_titulos_r4_6.py` | **current runner**: create / complete / correct, in revertible blocks; retries maxlag and lost connections every 60 s; stops at once on a CAPTCHA | `7ce78b52f61a` |
| `mecatebot_armar_tanda_r1.py` | builds one run's plan list from the generator output | `f57f04a156f9` |
| `tools/gen_journal_creations_r6.py` | **current generator**: creation and completion plans (offline); DOAJ cited by its ID (P5115) | `308e0d2f91bc` |
| `tools/doaj_lang_qids_20261207.json` | DOAJ ISO 639-1 language codes → Wikidata QIDs (from P218) | `8be7f48e2f16` |

Earlier versions are kept for the record (never edited in place): `mecatebot.py` (r1), `mecatebot_r2.py`,
`mecatebot_r3.py` (used for the first sandbox and item edits, Nov 2026), `mecatebot_titulos.py`,
`mecatebot_titulos_r4.py`, `mecatebot_titulos_r4_1.py`, `mecatebot_titulos_r4_2.py`, `mecatebot_titulos_r4_3.py`, `mecatebot_titulos_r4_4.py`, `mecatebot_titulos_r4_5.py`; generators `tools/gen_journal_creations*.py` (r1–r5);
`tools/extract_marc023.py` (ISSN-H / ISSN-L from MARC 023 of library catalogues).

## How a run works
1. **Plans** are built offline from the register (`tools/gen_journal_creations_r5.py`). Journals that need human
   review are held out (title history in catalogues, no evidence of an academic journal, doubtful titles or
   scripts, several ISSNs, ISSN shared with another journal, list of misassigned DOIs, …).
2. **Approved scope**: the operator approves a closed list of `plan_id` + sha256 of each plan
   (`--write-scope-draft`, then `--approved-scope`). A changed or missing plan stops the run before login.
3. **Live run in blocks of 50.** Each block has its own EditGroups id in the edit summary
   (`[[:toollabs:editgroups/b/CB/<id>|details]]`), so a block can be reviewed or reverted as a whole at
   https://editgroups.toolforge.org/. After each block the runner checks every logged revision against Wikidata.
4. **Live checks before every edit**: every ISSN of the journal (including secondary ones) is searched in P236,
   P7363 and P14237, with all QIDs recorded; titles (and each part of bilingual titles) are searched among journal
   items; the Crossref journal ID (P8375) is used only to discover candidates. Any hit, or any search that fails,
   sends the plan to review (an error is never taken as absence). The Wikidata sandbox items never count as hits.
5. **Automatic stops**: an uncertain API response; a revision not found after a block; more than 2 API errors in a
   block; more than 30 % of a block going to review. A file named `STOP` in the run folder halts the bot.
6. **Logs**: `edit_log.jsonl` (plan, plan sha256, QID, revision ID, block, EditGroups id), `edit_log.csv`,
   `run_summary.json` (written even if the run stops), `blocks.csv`, `block_NNN_summary.json`.

## Rules (summary)
- Every statement referenced (P248 stated in, P854 URL, P813 retrieved). Journal language (P407) from DOAJ
  (P248 Q1227538 + DOAJ journal ID P5115); an added official website (P856) needs its own language qualifier.
- One `mul` label, one English description; nothing is removed; others' statements are never replaced; no merges.
  Corrections of our own edits go through the same runner and only replace a statement that is still exactly as
  expected.
- Not added: P8375 (discovery only; CrossrefIDsBot adds it), P356 at stage 1; ISSN-L (P7363) only in approved trial
  batches until the ISSN International Centre confirms bulk use. A second title (P1476) is not added to an item
  that already has one.
- `maxlag=5` (while Wikidata reports lag the bot waits, up to 8 h; a refused edit is logged as not written), at most 10 edits per minute before the bot flag, `assert=user` (`assert=bot` once flagged).

## Tests and control battery
- `tests/`: offline tests with a simulated API (`python3 tests/test_mecatebot_titulos_r4_6_offline.py`: 45/45).
- `controls/2026-12-07/`: 15 control plans with real QIDs (shared ISSN, print/online split, title change, original
  script, mistyped item, generic titles, P8375, completion cases), expected results and the dry-run log: 15/15 as
  expected.

## Credits
- [bhl-wikidata](https://github.com/rdmpage/bhl-wikidata) by Roderic Page — model for article creation.
  MIT License, Copyright (c) 2025 Roderic Page; full notice in `THIRD_PARTY_NOTICES.md`.
- Journal languages: DOAJ Public Data Dump (CC0). ISSN-L: ISSN International Centre, ISSN-L table.
- Community recommendations: User talk:Kanashimi ("Bot problems"), User talk:Romano1920, the reviewers of the
  approval request.

## License
MIT (see `LICENSE`). Third-party code: see `THIRD_PARTY_NOTICES.md`. Data added to Wikidata is CC0.
