#!/bin/bash
# Rigenera il dataset autovelox: OSM + registro MIT + Allegato B -> out/velox.db + out/manifest.json
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
mkdir -p work out
cp allegato_b.json work/
cd work
if command -v osmium >/dev/null; then
  echo "== OSM da Geofabrik + osmium =="
  $PY ../osm_geofabrik.py
else
  echo "== osmium non installato: uso Overpass (lento) =="
  $PY ../scarica_osm.py
  $PY ../strade.py || echo "ATTENZIONE: strade non disponibili, proseguo senza asse stradale"
fi
$PY ../scarica_mit.py | grep -E "righe ricevute|dispositivi:|campi" || true
test -s mit_registro.json
$PY ../classifica.py 2>&1 | grep -v "Possible issue" | grep -E "decreti|postazioni|stato post|registro dispositivi|corridoi|tutor|limiti|velox.db"
$PY ../pubblica.py
echo "== controlli mobili della Polizia Stradale (settimana) =="
$PY ../controlli_mobili.py || echo "ATTENZIONE: controlli mobili non aggiornati"
echo "== incassi dei Comuni dagli autovelox (dalla cache) =="
$PY ../proventi_comuni.py 0 || echo "ATTENZIONE: classifica dei Comuni non aggiornata"
cp ../sito/*.html ../out/
