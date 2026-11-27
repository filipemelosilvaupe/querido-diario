# Pernambuco fork: how it works

This fork collects municipal gazettes for the 184 municipalities of Pernambuco plus
Fernando de Noronha (state district). It is a fork of
[okfn-brasil/querido-diario](https://github.com/okfn-brasil/querido-diario) (MIT).

## Run a spider

```bash
make sync                      # one time, needs uv
make run_spider SPIDER=pe_recife
# or, with dates:
cd querido_diario_raspadores
uv run scrapy crawl -a start=2026-11-01 -a end=2026-11-26 pe_recife
```

Files go to `querido_diario_raspadores/data/` and records to the local SQLite file
`querido-diario.db` (`make sql`). Nothing reads the PDF text here.

## Spiders

| Spider | Source | Covers |
|---|---|---|
| `pe_recife` | Diário Oficial do Recife public API | Recife, from 2015-01-03 (47 early-2015 editions are text-only and skipped) |
| `pe_caruaru` | diariooficial.caruaru.pe.gov.br (JSON endpoint) | Caruaru, from 2011-12-07 |
| `pe_jaboatao_dos_guararapes` | diariooficial.jaboatao.pe.gov.br (HTML page per day) | Jaboatão, from 2015-10-01 |
| `pe_petrolina` | DOEM | Petrolina |
| `pe_cabrobo` | DOSP | Cabrobó |
| `pe_moreilandia` | Adiarios v1 | Moreilândia. File downloads were blocked by a Cloudflare challenge in a test run. Also in AMUPE |
| `pe_amupe` | AMUPE / SIGPUB, one PDF per day | About 175 towns, from 2009-11-12 |

`pe_amupe` stores each daily PDF under the state code `2600000`. That PDF mixes acts
from many towns. `gazette/utils/sigpub_acts.py` splits it into acts, each ending in a
`Código Identificador`, and assigns each act a town with a confidence:

- `high`: the town is named in the act header.
- `medium`: no town in the header, exactly one in the body. For human review only.
- `ambiguous` / `none`: not assigned.

```bash
cd querido_diario_raspadores
uv run --group analysis python tools/amupe_act_index.py GAZETTE.pdf acts.jsonl
```

Each act has its own official page: `https://www.diariomunicipal.com.br/amupe/materia/<id>`.

## Not covered yet

- Santa Cruz: its portal is behind a Cloudflare challenge, which the project middleware
  detects and aborts on. It is not bypassed.
- Fernando de Noronha: no municipal gazette portal found (state district).
- Bom Conselho and Serra Talhada: published through AMUPE (picked up by `pe_amupe`),
  but they appear rarely in the sampled editions.

## Limits to keep in mind

- Gazettes show what was published on a day, not what is in force. Consolidated
  legislation comes from each Câmara (many use SAPL, with an open `/api/`) and from
  prefeitura portals. That is not collected here yet.
- Many SAPL laws are scanned images with no text layer and need OCR (Tesseract).
  OCR text must be flagged and checked by a person before a rule counts as verified.
- Not decided yet and left untouched: Scrapy Cloud (`scrapinghub.yml`), Zyte proxy,
  S3 pins, `scheduler.py`, `commands/qd-sync-spiders.py`, `.github/workflows/`.
