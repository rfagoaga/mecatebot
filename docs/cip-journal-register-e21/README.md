# CIP journal register e21 construction

This package documents the November 8, 2026 register cited in the MecateBot discussion. It contains 80,214 journal records across 87 disciplines, 70,280 with an ISSN. The project maps social sciences and humanities journals from the late nineteenth century through 2025 and investigates where article and reference metadata can be found.

## From sources to register

1. Look for titles in catalogues, national registers, curated lists, general indexes and regional publishing platforms. The Digital Commons taxonomy provides the discipline profiles. Different sources supply different evidence, such as title variants, print and online identifiers, country and subject coverage. The selected importers in scripts/ show how source records were normalized.
2. Build one universe per discipline. build_all_disciplines.sh invokes build_anthropology_universe.py with the normalized discovery files and includes the legacy anthropology inputs. Upstream inputs and their recorded hashes are listed per discipline in manifest/upstream-inputs.csv. A title can guide discovery or flag a record for review. Automated identity links use source-record keys and identifier assertions.
3. Run crossref_coverage_map.py on the saved discipline universes and the per-ISSN statistics from the March 2026 Crossref Public Data File. Coverage counts record deposited data visible in that file.
4. Run export_register.py on those discipline universes and the coverage output. The exporter groups records sharing an identity ISSN across disciplines. It keeps enrichment-only ISSNs separate. These may contribute to coverage lookups. Scope-review candidates are excluded from the export.

## Verification and commands

The final export was rerun from the 87 saved e21 cluster files, the saved Crossref coverage file and the discipline profiles. The resulting register.csv matches the archived e21 CSV byte for byte. manifest/export-files.csv records SHA-256 hashes for those inputs, the upstream Crossref statistics and the expected register.

Run from the package root with Python 3. Set INPUT_ROOT to a directory following the paths in manifest/export-files.csv. Use a fresh output directory.

```sh
python3 scripts/export_register.py \
  --prefix "$INPUT_ROOT/universe-20261101-e21" \
  --coverage "$INPUT_ROOT/crossref-coverage-20261101-e21" \
  --profiles scripts/discipline_profiles.json \
  --out ./rebuilt-e21
shasum -a 256 rebuilt-e21/register.csv
```

To regenerate coverage from the archived clusters and ISSN statistics:

```sh
python3 scripts/crossref_coverage_map.py \
  --prefix "$INPUT_ROOT/universe-20261101-e21" \
  --issn-stats "$INPUT_ROOT/CJ7-CROSSREF-PDF-202603-SCAN-001/issn_stats.csv.gz" \
  --profiles scripts/discipline_profiles.json \
  --out ./rebuilt-coverage
```

The upstream scripts preserve historical local path defaults. Use --help and supply your own paths when inspecting or rerunning them. The exact historical harvests and full intermediate datasets require separate access. The archive includes code, configuration, fingerprints and an evidence trace. Final-export verification used the archived intermediates locally. A fresh end-to-end harvest was outside that verification.

## Worked example

Antec: Revista Peruana de Investigación Musical entered the music discipline as cluster ANTH-U-00082. The archived observations include an OpenAlex source (S5407004410) listing both ISSNs, Swisscovery catalogue evidence for the online ISSN and an ISSN-L observation linking the two formats. The DOAJ list and PKP Beacon supplied supplementary observations. The export retained a single row, journal_id 2521-8565, with 2521-8565 (print) and 2616-681X (online) in the identity ISSN field.

- [Publisher record](https://revistas.unm.edu.pe/index.php/Antec/)
- [ISSN Portal print record](https://portal.issn.org/resource/ISSN/2521-8565)
- [ISSN Portal online record](https://portal.issn.org/resource/ISSN/2616-681X)
- [OpenAlex source](https://openalex.org/S5407004410)
- [Wikidata item created in the later MecateBot trial](https://www.wikidata.org/wiki/Q142311036)

The register published at [Harvard Dataverse](https://doi.org/10.7910/DVN/ZMUEQL) reflects a later release. Use the e21 checksums here when validating the build cited in the request. The source inventories document the historical inputs without bundling the bulk ISSN table, catalogue exports or raw harvests.
