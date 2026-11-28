# Knowledge graph for Pernambuco municipal planning rules: design

Date: 2026-11-28. Status: draft, waiting for approval.

## 1. Intent and why

Moura Dubeux (a Recife real-estate developer) needs to know, when a new project starts, which municipal
rules apply and what the city will ask for: zone, building parameters (coeficiente, taxa de solo natural,
gabarito, afastamentos, vagas), impact-study duties, environmental licensing, heritage and federal limits,
procedure and timing, and which version of a law applies to a given filing date.

The owner wants a **knowledge-graph database** that is fed by an **extract, transform, load (ETL)**
process, so that when a new law appears (for example a new building law in Recife) it is read, structured
and loaded without rebuilding everything, and the graph can feed RAG and LLMs.

Why the current approach is not enough. A keyword-search prototype (`catalog/qa/`) over 62,522 laws gave
weak or wrong Recife answers because of four data problems, none of which a different database fixes by
itself:

1. **Stale law.** The catalog marks Recife's land-use law (Lei 16.176/1996) and the ARU law (Lei 16.719/2001)
   "in force, unverified". Lei 19.426/2025 (the new LPUOS) revoked both, with effect from 2025-12-03.
   The new law is not in the catalog, so nothing could mark them repealed.
2. **Flattened tables.** Zone parameters live in annex tables that were extracted as one run of text.
3. **No zone information.** The question "which zone is this lot in" has no data behind it.
4. **Noisy relations.** Amend/repeal links were read by regex from ementas.

The graph must therefore model **versions, effective dates and repeal links**, store **parameter tables as
structured data per zone**, and keep **where every fact came from**.

## 2. What we know (facts the design rests on)

Verification status is stated because there is no human reviewer (section 3).

- **Recife regime** (from a research report, my own web check, and for the LPUOS the law text itself):
  - Plano Diretor: Lei Complementar 02/2021, dated 2021-04-23 in the LPUOS text (replaces Lei 17.511/2008;
    the replacement is from the research report, not yet confirmed in the text of LC 02/2021).
  - Lei 19.426/2025, the LPUOS (parcelamento, uso e ocupação do solo). **Opened and read on 2026-11-28:**
    - Reachable official files: the law alone, 5.9 MB, 146 pages, real text layer (about 280,000 characters):
      `https://licenciamentounificado.recife.pe.gov.br/sites/default/files/2025-10/LEI%20N%C2%BA%2019.426_25%20-%20LPUOS%20%28LEI%20DE%20PARCELAMENTO%2C%20USO%20E%20OCUPA%C3%87%C3%83O%20DO%20SOLO%29.pdf`;
      and the whole DOM Recife edition of 2025-10-04 (109 MB):
      `https://licenciamentounificado.recife.pe.gov.br/sites/default/files/inline-files/Lei%20Municipal%20n%C2%BA%2019.426%20LPUOS%20-%20DOM%2020251004.pdf`.
      The landing page is `https://licenciamentounificado.recife.pe.gov.br/194262025` (ICPS also has a page).
      The report's own link to this law returned 404; use these.
    - Art. 201: "Ficam revogadas as Leis Municipais nº 16.176, de 1996; nº 16.286, de 1997; nº 16.719, de 2001,
      e nº 18.112, de 2015." Art. 204: "Esta Lei entrará em vigor 60 (sessenta) dias após a sua publicação",
      with a single paragraph on what applies between publication and entry into force (transitional rule).
      Publication in the DOM on 2025-10-04 comes from the file name and press, so the effective date 2025-12-03
      is still to be confirmed from the DOM edition itself.
    - Structure: Anexo II maps 1 to 7 (pages 81 to 89) are **images with no text** (zone geometry is not
      available as text); Anexo III is the ZEIS list (text); **Anexo IV, "Parâmetros urbanísticos de ocupação"
      (pages 94 to 98), is a real text table** with multi-level headers (zone, sector, coeficiente mínimo,
      básico and máximo, cota-parte, índice de áreas comuns, gabaritos by height band, afastamentos, taxa de
      ocupação), one cell per line with word coordinates, so it can be rebuilt with PyMuPDF word positions or
      `find_tables`; Anexo V has the ZEPH parameters; XV impact projects; XVIII solo natural (TSN) and
      contribuição ambiental (TCA).
  - Two SEDUL portarias (054 of 2026-07-04, 060 of 2026-07-30) explain how to apply it; the 054 PDF is
    reachable (`.../sites/default/files/2026-07/Portaria%20SEDUL%20n%C2%BA%20054%20Aplica%C3%A7%C3%A3o%20da%20LPUOS%202025%20-%20DOM%2020260704.pdf`).
  - Lei 19.177/2023 (EIV, estudo de impacto de vizinhança) with Decretos 38.069/2024 and 39.034/2025
    (EIV roteiro); Decreto 34.852/2021 (SILUR electronic licensing); Decreto 27.529/2013 (OPEI, replaced by VEI).
  - A new Lei de Edificações draft is in public consultation until 2026-12-08. Lei 16.292/1997 (building law)
    is still the one in force today according to the report.
  - Impact-project thresholds: lot above 3 ha or built area above 20,000 m², plus listed uses (older text;
    check against the LPUOS).
- **Question families** (research report in `docs/research/2026-11-28-moura-dubeux-questions-report.md`; 32
  question types): parameters for an address; impact studies and conditions; environmental licensing;
  heritage and federal limits; land and use; procedure, timing and change. The main chain is:
  address -> macrozone -> zone and sector -> parameters in the law annexes -> overlays (ZEIS, IEP, ZEPH, IPHAN
  entorno polygon, airport cone, conservation units) -> impact test -> EIV/VEI -> conditions imposed by the
  Comissão Municipal de Análise, CCU and CDU. Two questions are about time: which law version applies to a
  file submitted before a change, and which changes are pending.
  Limits of the report: Recife only; most sources read as snippets; team labels are inference; no question
  frequency data; no Moura Dubeux-specific job postings confirmed.
- **Existing code and data in this repo** (branch `feature/legislation-catalog`):
  - `catalog/norms.jsonl.gz`: 62,522 norms (town, type, number, year, ementa, topics, source URLs, relations).
  - `catalog/scripts/`: miners and builders; `catalog/qa/`: the keyword-search prototype and `llm.py`, a
    stdlib-only adapter for Anthropic, OpenAI and Gemini keys (keys from environment or `catalog/.env`).
  - Spiders under `querido_diario_raspadores/gazette/spiders/pe/` (`pe_recife` uses the DOM Recife public API
    `dome-backend.app.emprel.gov.br/api/publico`, `pe_amupe`, `pe_caruaru`, `pe_jaboatao_dos_guararapes`, ...).
  - `gazette/utils/sigpub_acts.py`: splits the shared AMUPE gazette into acts per town with a confidence.
  - Recife's old official consolidated database (LEGIS) covers laws only to 2012.
- **Nobody reviews the data yet.** No planner or lawyer is available to check extracted rules.

## 3. Goals, non-goals, anti-goals

Goals
1. A graph of laws, their provisions (articles, annexes, parameter tables), zones, overlays, procedure steps,
   bodies and past city opinions ("cases"), with effective dates and amend/repeal/replace links.
2. A repeatable, idempotent ETL: one command (and a schedulable job) discovers new documents, extracts them,
   transforms them with checks, and loads them. Re-running changes nothing. Adding a new law updates the graph
   and produces a report of what changed.
3. "As of date" queries: which provisions applied on a given date.
4. Retrieval for RAG: vector search over provision text plus graph expansion (amendments, repeals, zone
   parameters, overlays), returning a context pack with sources and warnings.
5. Every fact keeps its provenance: document, page, exact quote, retrieval date, content hash.
6. Local and cheap to run: `docker compose up` for the database.
7. First slice is Recife's current regime; Olinda follows to prove the model generalizes.

Non-goals (version 1)
- Zoning-map geometry (GIS). The graph stores references to maps and zone identifiers only.
- State and federal law, except as references on a provision or case.
- A review user interface, authentication, hosting, multiple tenants.
- Legal advice. Output is a lead to check, never an opinion.

Anti-goals (a failure even if it technically works)
- Presenting an unchecked fact as verified.
- Answering from a repealed or superseded law without saying so.
- A parameter value that is not backed by a quote found word for word in the source.
- Losing history: no overwrite or delete of an earlier version.
- Bypassing a Cloudflare or captcha challenge, or crawling a site hard.

## 4. Constraints

- Python 3.13, the repo's `uv` setup. The scraper project pins versions for Scrapy Cloud; do not change its
  dependencies. The graph code lives in a new top-level `kg/` folder with its own `pyproject.toml`.
- Neo4j Community Edition (GPLv3) in Docker, with the vector index. Single database; back up with dumps.
- LLM access only through a provider-agnostic function (reuse `catalog/qa/llm.py`); keys from environment or an
  ignored `.env`; model names configurable. The owner has a Gemini key; an Anthropic key may follow.
- Content is Brazilian Portuguese. Dates use ISO format in the graph.
- Public sources only; polite request rates; no Cloudflare bypass. Portals behind a challenge (for example the
  `transparenciamunicipal.online` portals) are out.
- No human reviewer: everything defaults to `unverified` or `machine_checked`.
- Legacy `catalog/` stays as the source for the first import and is not deleted.

## 5. Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A (chosen) | Neo4j Community in Docker, graph and vector index in one database | Mature, browser to explore, Cypher known by LLMs; single node, GPL community edition |
| B | Postgres with pgvector, graph by recursive queries | Easiest operations and good for dates and versions; not a graph database, which the owner asked for |
| C | Memgraph | Fast in-memory Cypher; smaller ecosystem, memory-bound |

Chosen by me (A), after the owner agreed to the direction on 2026-11-28.

## 6. Design

### 6.1 Graph model (node and relationship types; exact property names left to the builder)

Nodes
- `Municipality` (ibge id, name).
- `Source` (a document): url, title, publisher, retrieved_at, content_hash, format, page_count.
- `Law`: municipality, kind (Lei, Lei Complementar, Decreto, Portaria, Instrução Normativa), number, year,
  title/ementa, enacted_on, published_on, effective_from, effective_to (null if in force), derived `status`.
  Stable id such as `pe:recife:lei:2025:19426`.
- `Provision`: part of a law (article, paragraph, annex, table), with an ordinal path (`art. 78 §1 III`),
  text, text_hash, valid_from, valid_to. A new text for the same provision creates a new node linked
  `(:Provision)-[:SUPERSEDES]->(:Provision)`; earlier nodes are kept.
- `Zone` (ZAC Orla, Zona Centro, ZUP 1 and so on), `Sector`, `Macrozone`.
- `Parameter`: kind (coeficiente_basico, coeficiente_maximo, taxa_solo_natural, gabarito, afastamento_frontal,
  afastamento_lateral, afastamento_fundos, vagas, ...), value, unit, comparator (min, max, exact), conditions.
  Linked `(:Zone)-[:HAS_PARAMETER]->(:Parameter)-[:DEFINED_IN]->(:Provision)`.
- `Overlay`: ZEIS, ZEPH, IEP, IPHAN entorno, conservation unit, airport cone, terreno de marinha.
- `ProcedureStep` (consulta prévia, EIV/VEI, CCU, CDU, licença prévia, alvará, habite-se) and `Body`
  (CCU, CDU, SEDUL, EMLURB, CTTU, UNAV, ICPS, CPRH, IPHAN).
- `Condition` (what the city imposed) and `Case` (a city opinion on a project: project, date, parameters
  used, conditions imposed, outcome).
- `IngestRun` (what each ETL run loaded).

Relationships
- `(:Law)-[:AMENDS|REPEALS|REVISES|REGULATES|REPLACES {scope: total|partial, provisions: [...]}]->(:Law|:Provision)`
  Each carries `evidence` (see below).
- `(:Provision)-[:PART_OF]->(:Law)`; `(:Zone)-[:WITHIN]->(:Macrozone)`; `(:Overlay)-[:APPLIES_TO]->(:Zone|:Provision)`.
- `(:ProcedureStep)-[:REQUIRED_BY]->(:Law)`, `[:FOLLOWS]`, `(:Body)-[:PARTICIPATES_IN]->(:ProcedureStep)`.
- `(:Case)-[:APPLIED]->(:Provision)`, `[:IMPOSED]->(:Condition)`, `[:IN_ZONE]->(:Zone)`.
- `(:Source)-[:EVIDENCES {page, quote, quote_hash}]->(any fact node or relationship holder)`.

Review fields on every derived node and relationship: `verification` (`unverified`, `machine_checked`,
`human_verified`), `verified_by`, `verified_at`, `confidence`. Default is `machine_checked` only when all
validators pass, otherwise `unverified`. `human_verified` can only be set by a later review step.

Time model: **valid time** (when the rule applied: effective_from and effective_to from the law's own text)
and **record time** (`ingested_at`). Repeal handling: when a repeal is loaded, the target's `effective_to` and
`status` are set and the `REPEALS` edge keeps the quote. Nothing is deleted.

### 6.2 ETL pipeline

```
Watch -> Extract (raw documents) -> Transform (text, structure, LLM, checks) -> Load (graph) -> Report
```

Extract. A connector interface per source: `list_new(since)` returns document references; `fetch(ref)`
returns bytes, url, retrieved_at and content hash. Raw documents are stored content-addressed and are the
source of truth for re-processing. First connectors: DOM Recife public API (existing logic from the
`pe_recife` spider); Recife licensing, Conselho da Cidade and ICPS document pages (HTML listings with PDFs);
legacy catalog import (`catalog/norms.jsonl.gz`); SAPL API (existing fetchers); LEGIS Recife (existing).
Respect robots-style politeness, back off on errors, never bypass a challenge.

Transform.
1. Text: PDF text layer, OCR fallback (Tesseract with Portuguese) flagged `ocr`.
2. Structure by rules: split into articles, paragraphs and annexes; detect dates; parse amend/repeal phrases.
3. LLM structuring (through the provider function) for what rules cannot do: law metadata, amend/repeal
   relations with targets, parameter tables, procedure steps. Output is JSON against a schema.
4. Validators. A fact is loaded as a fact only if all pass:
   - V1 the quoted text appears word for word (after whitespace normalization) in the source text;
   - V2 any number in the value appears in the quote;
   - V3 the output matches the schema;
   - V4 dates are consistent (published on or after enacted; effective on or after published);
   - V5 amend/repeal targets resolve to a known law or are stored as an `unresolved_reference`;
   - V6 for parameter tables, two independent extractions (two prompts or two models) agree.
   Failures go to a `candidate` store with the reason; they are never used in answers.
5. Diff against the previous version of the same law to report changes.

Load. Cypher `MERGE` on stable ids; skip unchanged content by hash; create a new `Provision` version when text
changes; apply repeal effects; write an `IngestRun`. Safe to re-run. Constraints and the vector index are
created by an init script.

Report. After a run, write a Markdown and JSON report: new laws, changed provisions, laws newly marked
repealed or amended, candidates rejected and why, unresolved references.

Update. A `kg update` command runs Watch through Report. A scheduler stub (cron entry or workflow) calls it on
a schedule; the choice of host is left open.

### 6.3 Serving for RAG

A query layer takes a question's town, topic and an optional `as_of` date and returns a context pack:
provisions found by vector search over provision embeddings, expanded through the graph (amendments and
repeals, the zone's parameters, overlays, procedure steps, similar past cases). Each item carries its source,
page, quote, effective dates and verification state. The pack includes warnings: repealed or superseded,
transitional rule, unverified, OCR, and "zone not supplied". The existing Q&A page is changed to use this
pack instead of the SQLite index. Embeddings come from a configurable provider; the default is left to the builder.

### 6.4 Layout and run

```
kg/
  docker-compose.yml        Neo4j service, volume, ports, env; optional etl service
  pyproject.toml            own dependencies (neo4j driver, etc.)
  schema/                   constraints, indexes, node and relationship definitions
  etl/{extract,transform,load,report}/
  serve/                    query layer
  tests/
  README.md
```

## 7. First slice and acceptance criteria

Scope: Recife's current regime and the four city opinions, plus the Olinda records already in the legacy catalog.

- AC1 `docker compose up` in `kg/` starts Neo4j; an init script creates constraints and the vector index.
- AC2 Import the legacy catalog for Recife and Olinda as laws with the dates the catalog has.
- AC3 Ingest from official sources: LC 02/2021, Lei 19.426/2025, Lei 19.177/2023, Decretos 34.852/2021,
  38.069/2024 and 39.034/2025, Portarias SEDUL 054 and 060 of 2026. Record that Lei 19.426/2025 repeals Leis
  16.176/1996, 16.286/1997, 16.719/2001 and 18.112/2015 with the quoted clause, and set their `effective_to`
  from the law's own text (the expected date is 2025-12-03; the builder must confirm it in the text).
- AC4 As-of queries: for 2025-06-01 the height and setback provisions come from Lei 16.176/1996; for 2026-01-01
  they come from the LPUOS, with the transitional-rule warning.
- AC5 Re-running the same ingest changes nothing; adding one new document updates the graph and produces a report.
- AC6 A test feeds an LLM output whose quote is not in the source; it is rejected and recorded as a candidate.
- AC7 The LPUOS annex parameter tables are extracted per zone (coeficiente, taxa de solo natural, gabarito,
  afastamentos, vagas) with the dual extraction check; disagreements become candidates.
- AC8 Load the four city opinions (Mood Pina, Aurora AJAM, Cruz Cabugá, Morada Beberibe) as cases with the
  parameters used and the conditions imposed.
- AC9 The Q&A page answers "what applies to this lot" for a Recife zone given by the user, citing provisions,
  and asks for the zone when it is missing. Every answer shows "unverified".
- AC10 Unit tests for validators, loader idempotence and as-of queries; integration test against the container.

## 7b. Additions after the builder check (my calls, to be checked by the owner)

1. **Feasibility gate first.** The LPUOS text and Annex IV are confirmed reachable (section 2), so no spike
   is needed for them. Annex II maps are images and stay out of scope. If Annex IV extraction fails dual
   extraction for some rows, those rows stay candidates and answers say "parameter not extracted".
2. **The source text wins over the acceptance criteria.** AC3 and AC4 state what the research and press say.
   If the law text says otherwise, load what the text says and list every difference in the run report.
3. **The four city opinions** are public PDFs on the licensing portal (links in the research report, S1 to S4):
   Mood Pina (`.../2025-04/Processo 8050624024 - Parecer Relator Antonio Carrilho - Mood Pina.pdf`), Aurora
   AJAM (`.../2026-08/PARECER RELATOR VEI 20 AURORA AJAM.pdf`), Cruz Cabugá (`.../2023-12/CDU_Cruz Cabugá_PARECER
   RELATOR-dez23.pdf`) and Morada Beberibe (`.../2025-05/Processo_nA__8051961024___Parecer_do_Conselheiro_Relator.pdf`).
   The connector for the licensing portal fetches them. They are opinions (text PDFs), not tables.
4. **"The zone given by the user" (AC9).** Valid zone and sector names are those that appear in Annex IV of the
   LPUOS. If a zone has no extracted parameter, the answer still cites the provisions and says the parameter
   was not extracted; it does not refuse.
5. **Dual extraction (V6).** "Agree" means every cell is equal after normalization (numbers parsed, units and
   case normalized); no tolerance. The second extraction uses a different prompt, and a different model when a
   second key exists (only a Gemini key is confirmed today, so two prompts on one model is the minimum). A
   candidate can be promoted by re-running, by a different model agreeing, or later by a human; the path is
   recorded.
6. **Legacy catalog import (AC2).** Law nodes only, with the dates the catalog has; no Provisions from it.
   Legacy amend/repeal links become `candidate` edges and **never set `effective_to`**. Only relations that
   pass the quote check against the real text set effective dates.
7. **Olinda** in the first slice: Laws from the legacy catalog, plus one end-to-end ingest of a real Olinda
   document (LC 54/2020, available as an AMUPE act page and a SAPL PDF) through the same pipeline, as the
   generalization test.
8. **Code reuse.** `kg/` does not import the scraper project. It copies `catalog/qa/llm.py` (small, stdlib) and
   reads `catalog/norms.jsonl.gz` as data. The connectors use `requests` and re-implement the small bits of
   `pe_recife` they need. Base the work on the branch that holds `catalog/` (`feature/legislation-catalog`);
   the design branch `feature/knowledge-graph` was cut from it.

## 8. Decisions

Agreed with the owner: ETL into a graph database with Docker; for RAG and LLMs; direction approved
2026-11-28; Recife current regime first; nobody reviews yet, so everything stays unverified.

My calls (the owner did not decide these): Neo4j Community; the node and relationship set above; the
verification states; the six validators including dual extraction; a separate `kg/` package; the first-slice
document list; keeping the legacy catalog untouched; reusing `llm.py`.

## 9. Left to the builder

Neo4j driver and any graph-RAG library; embedding model and chunk size; how to represent annex tables
inside the graph; exact property names and Cypher; how raw documents are stored on disk; scheduling host;
logging; whether the ETL steps run as a plain CLI or inside a small workflow tool.

## 10. Risks

- LPUOS annexes may be images or poorly extracted tables; the dual-extraction check may reject many rows.
  Fallback: keep them as candidates and say so in answers.
- Official portals change layout or add challenges. Connectors must fail loudly and never bypass.
- LLM cost and rate limits (a 503 from Gemini has already been seen). Retry with back-off; cache outputs by
  content hash.
- Neo4j Community has one database and no online backup; use scheduled dumps.
- The research report is mostly snippets: treat its legal claims as leads and confirm against primary text
  during ingestion.
