# Legislation catalog for Pernambuco

A catalog of municipal laws and decrees (zoning, building code, master plan, licensing) with official
source links, plus a small prototype that answers questions from it. Nothing here is human-verified.

## What is committed here
| File | What it is |
|---|---|
| `coverage.csv` | One row per municipality (185): sites, gazette source, spider, status |
| `norms.jsonl.gz` | The catalog itself: 62,522 norms (18 MB compressed, 96 MB unpacked). Regenerate with the scripts; re-commit only at milestones, each version adds ~18 MB to history |
| `towns_summary.csv` | Per town: catalog tier (A 30+ norms, B 10-29, C 1-9, none), sources, urban-topic flags |
| `key_laws.csv` | Base and amending laws on Plano Diretor, land use, building code, urban instruments |
| `review_queue.csv` | 1,428 AMUPE acts whose town was uncertain. Not in the catalog; a person decides |
| `pilot_olinda/` | A hand-checked record for Olinda (17 laws with quoted evidence) and its search chunks |
| `scripts/` | Everything that builds the data (run with `cwd=catalog/data`) |
| `qa/` | Prototype question answering (see `qa/README.md`) |

## What is NOT committed (`data/`, regenerated; about 400 MB)
- `data/norms.jsonl` (96 MB, same content as the committed `norms.jsonl.gz`): 62,522 norms with town, type, number, year, ementa, topics, source URLs, status,
  amend/repeal relations with a quote. Text only for 3,032 norms.
- `data/leg/`: raw downloads (AMUPE acts per day, SAPL metadata, Recife LEGIS laws, Jaboatão acts, OCR output).
- `data/index.db`: the search index used by `qa/`.

## Rebuild
```bash
cd catalog/data
# fetch (slow; each can be re-run, they skip what exists)
uv run --project ../../querido_diario_raspadores --with requests --with pymupdf python ../scripts/mine.py 2009-11-12 2026-11-27 3   # AMUPE history, ~4 h
uv run --project ../../querido_diario_raspadores --with requests python ../scripts/sapl_fetch.py    # needs leg/inventory.json (scripts/inventory.py)
uv run --project ../../querido_diario_raspadores --with requests python ../scripts/legis_crawl.py 10000 17841   # Recife LEGIS
# build
python3 ../scripts/build_catalog.py && python3 ../scripts/key_laws.py
cd ../qa && python3 build_index.py
gzip -9 -c ../data/norms.jsonl > ../norms.jsonl.gz   # refresh the committed copy
```
A fresh clone can skip the fetching: `qa/build_index.py` reads `norms.jsonl.gz` when `data/norms.jsonl` is missing.
OCR needs Tesseract with Portuguese (`brew install tesseract tesseract-lang`); see `scripts/ocr_run.py`.

## Sources
SAPL (open API, 53 towns), the AMUPE gazette since 2009-11-12, Recife's official LEGIS database (to 2012),
Jaboatão gazette pages, Petrolina prefeitura pages, 3 link-only towns. Aggregators (Legisweb, LeisMunicipais)
are not used. Portals behind a Cloudflare challenge are not touched.

## Known gaps
- 170 of 185 towns have anything; only 98 have 30+ norms. 15 have nothing (list in `towns_summary.csv`).
- Recife's laws after 2012 (including the 2021 Plano Diretor) are not in the catalog.
- Most SAPL laws are metadata only. OCR text is noisy and its numbers must be checked.
- Status values are "no repeal found in what we hold", never "verified".
- The zoning map (which zone a lot is in) is not in the data.
