#!/bin/bash
# Build one universe per discipline from the discovery sweep (CJ7). No network. Usage:
#   bash cj7_consolidation_20261030/build_all_disciplines.sh <discovery_dir> <output_prefix> [profiles.json]
# Disciplines are read from the profiles file (default: discipline_profiles.json next to this script).
# Uses, when present: <discovery>/{openalex,wikidata,jstor,dc_inventory}/<disc>/extra_*.csv and the ISSN
# enrichment <discovery>/{wikidata-issn,openalex-issn}/<disc>/extra_*.csv written by enrich_all_disciplines.sh.
# Anthropology also uses its own base (CJ5 register, 617 Crossref list, AIO) and the earlier group-1 ISSN enrichment.
set -uo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
X="${1:?discovery dir, e.g. cj7_consolidation_20261030/discovery-20261031}"
P="${2:?output prefix, e.g. cj7_consolidation_20261030/universe-20261031}"
G="$D/group1-20261031"
# Country bases accepted as anchors besides ISSN centre / journal statement / catalogue place of publication.
# doaj_country_of_publisher and erihplus_country = country declared by the journal to DOAJ / ERIH PLUS (2026-11-01).
# issn_assigning_centre = country of the ISSN centre whose number block contains the ISSN (ROAD 699, 2026-11-02).
# ccpp_place_of_publication = CCPP Spain 260$a place decoded to a country by votes (>=5 anchored records, >=90%; 2026-11-02).
# kanalregister_country / jufo_country = Norwegian / Finnish register country, numeric codes decoded by votes (2026-11-03).
# mirabel_issn_country = paysalpha2issn of the title's ISSN records in Mir@bel (vote-checked; 2026-11-03).
# pkp_beacon_country = PKP OJS Beacon installation country (agreement with anchored 99.0%; labels < 85% demoted; 2026-11-03).
# jstage_country = J-STAGE contact address in Japan (agreement 440/440); dergipark_platform_country = hosted on DergiPark
# (TR; agreement 683/684); miguilim_country = listed in Miguilim, Ibict directory of Brazilian journals (2,143/2,143);
# hrcak/nepjol/banglajol_platform_country = hosted on the national portal (HR 168/177, NP 130/130, BD 14/14); scielo_country
# = SciELO journal record v310 (1,018/1,023) (2026-11-06);
# thaijo_platform_country = hosted on ThaiJO (TH 334/334); redalyc_country = Redalyc journal record (1,023/1,025) (2026-11-07);
# garuda_platform_country = listed in Garuda, Indonesia (ID 8,945/8,953) (2026-11-08). All read from $X/kbart/<source>/ written by import_platform_list.py (2026-11-04).
ACCEPT="${ACCEPT:-wikidata_country_of_origin doaj_country_of_publisher erihplus_country issn_assigning_centre ccpp_place_of_publication pkp_beacon_country mirabel_issn_country kanalregister_country jufo_country jstage_country dergipark_platform_country miguilim_country hrcak_platform_country nepjol_platform_country banglajol_platform_country scielo_country thaijo_platform_country redalyc_country garuda_platform_country}"
PROFILES="${3:-$D/discipline_profiles.json}"
DISCS=$(python3 -c "import json,sys; print(' '.join(json.load(open(sys.argv[1]))['disciplines']))" "$PROFILES") || exit 1
echo "profiles: $PROFILES ($(echo $DISCS | wc -w | tr -d ' ') disciplines)"
for disc in $DISCS; do
  args=(--discipline "$disc" --accept-country-basis $ACCEPT)
  [ "$disc" = anthropology ] || args+=(--skip-base)
  for f in "$X"/openalex/$disc/extra_openalex.csv "$X"/wikidata/$disc/extra_wikidata.csv \
           "$X"/jstor/$disc/extra_jstor.csv "$X"/dc_inventory/$disc/extra_dc_inventory.csv \
           "$X"/wikidata-issn/$disc/extra_wikidata_issn.csv "$X"/openalex-issn/$disc/extra_openalex_issn.csv \
           "$X"/issn-l/$disc/extra_issn_l.csv "$X"/doaj-list/$disc/extra_doaj_list.csv "$X"/erihplus/$disc/extra_erihplus.csv \
           "$X"/catalogue-places/$disc/extra_catalogue_places.csv "$X"/road/$disc/extra_road.csv \
           "$X"/issn-ranges/$disc/extra_issn_ranges.csv "$X"/ccpp-es/$disc/extra_ccpp_es.csv \
           "$X"/ccpp-es-review/$disc/extra_ccpp_es_review.csv "$X"/bne-seriadas/$disc/extra_bne_seriadas.csv \
           "$X"/bne-seriadas-review/$disc/extra_bne_seriadas_review.csv "$X"/wikidata-labels/$disc/extra_wikidata_labels.csv \
           "$X"/pkp-beacon/$disc/extra_pkp_beacon.csv "$X"/pkp-beacon-review/$disc/extra_pkp_beacon_review.csv \
           "$X"/mirabel/$disc/extra_mirabel.csv "$X"/mirabel-review/$disc/extra_mirabel_review.csv \
           "$X"/kanalregister/$disc/extra_kanalregister.csv "$X"/kanalregister-review/$disc/extra_kanalregister_review.csv \
           "$X"/jufo/$disc/extra_jufo.csv "$X"/jufo-review/$disc/extra_jufo_review.csv; do
    [ -f "$f" ] && args+=(--extra "$f")
  done
  for f in "$X"/kbart/*/$disc/extra_*.csv; do
    [ -f "$f" ] && args+=(--extra "$f")
  done
  if [ "$disc" = anthropology ]; then
    for f in "$G"/openalex-issn/extra_openalex_issn.csv "$G"/wikidata-issn/extra_wikidata_issn.csv; do
      [ -f "$f" ] && args+=(--extra "$f")
    done
  fi
  out="${P}-${disc}"
  if [ -e "$out" ]; then echo "SKIP $disc: $out already exists"; continue; fi
  echo "=== $disc"
  python3 "$D/build_anthropology_universe.py" "${args[@]}" --out "$out" 2>"$X/build-$disc.err" \
    | python3 -c "import json,sys; d=json.load(sys.stdin); print(json.dumps({k:d.get(k) for k in ['discipline','observations','clusters_in_universe_candidate','clusters_scope_review_candidate','universe_with_issn','universe_without_issn','universe_country_status','universe_with_start_year','universe_by_start_period','universe_by_region']}, ensure_ascii=False))" \
    || echo "FAILED $disc (see $X/build-$disc.err)"
done
