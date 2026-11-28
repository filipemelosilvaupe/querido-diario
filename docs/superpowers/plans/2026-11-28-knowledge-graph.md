# Knowledge Graph Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Neo4j knowledge graph of Pernambuco municipal planning rules, fed by a repeatable, idempotent ETL, so RAG and LLMs can ask "what applied on this date, in this zone, with which source".

**Architecture:** A new top-level `kg/` Python package. Connectors fetch raw documents into a content-addressed store; transform steps extract text, structure it by rules and (through one provider-agnostic function) an LLM, and validate every fact against its quote; the loader writes the validated facts to Neo4j with `MERGE`, versions and repeal effects; a query layer returns context packs with provenance and warnings. Facts that fail validation become `Candidate` nodes and are never used in answers.

**Tech Stack:** Python 3.13 with `uv`, Neo4j 5 Community in Docker (graph and vector index), PyMuPDF, `requests`, `pyyaml`, the official `neo4j` driver, `pytest`. LLM only through `kg/src/kg/llm.py` (a copy of `catalog/qa/llm.py`).

**Spec:** `docs/superpowers/specs/2026-11-28-knowledge-graph-design.md` (read it first; section numbers below refer to it). Research: `docs/research/2026-11-28-moura-dubeux-questions-report.md`.

## Global Constraints

- Python 3.13 and the repo's `uv` setup. `kg/` has its own `pyproject.toml`. Do not change `querido_diario_raspadores/pyproject.toml` or its lock file.
- Neo4j Community Edition (GPLv3) in Docker, with the vector index. One database; backups by dump.
- LLM access only through `kg.llm.complete` (provider-agnostic: Anthropic, OpenAI, Gemini); keys from environment or an ignored `.env`; model names configurable. Only a Gemini key is confirmed.
- Content is Brazilian Portuguese. Dates are ISO `YYYY-MM-DD` in the graph.
- Public sources only; polite request rates; **never bypass Cloudflare or a captcha**; portals behind a challenge are out. Fail loudly.
- No human reviewer: every derived node and relationship defaults to `unverified` or `machine_checked` (all validators V1 to V6 passed). `human_verified` is never set by code in this plan.
- Never delete or overwrite history: a changed text is a new `Provision` that `SUPERSEDES` the old one.
- The legacy catalog (`catalog/`) stays untouched; `catalog/norms.jsonl.gz` is read as data.
- Source text wins over expectations: if a law's text disagrees with the spec's acceptance checks, load what the text says and list the difference in the run report.
- Nothing is legal advice; answers show "unverified" until a review exists.

## Review Focus

1. A PDF that is image-only, or Tesseract not installed: the document is recorded as an `unreadable` Candidate, the run continues, the report lists it (Task 3, Task 12).
2. Law numbers written in different ways (`19.426/25`, `19426`, `nº 19.426, de 2025`) must resolve to the same id (Task 2).
3. A repeal clause naming a law that is not in the graph: store an `unresolved_reference`; set no `effective_to` anywhere (Task 6).
4. A missing publication date: `effective_from` stays null and status `unknown`; it is never guessed (Task 6).
5. LLM outage (HTTP 503), quota error or invalid JSON in the middle of a run: retry, then record a Candidate with the reason; other documents continue and a re-run resumes (Task 5, Task 12).

## File Structure

```
kg/
  docker-compose.yml            Neo4j service + volume (Task 1)
  pyproject.toml  .env.example  README.md
  manifests/recife_current_regime.yaml  manifests/recife_cases.yaml  manifests/olinda_lc54.yaml
  src/kg/
    config.py   models.py   ids.py   llm.py          settings; dataclasses; stable ids; provider-agnostic LLM + embeddings
    store/raw.py                                      content-addressed raw documents
    extract/{http.py,licensing.py,dom_recife.py,legacy_catalog.py}   connectors (Tasks 7, 8)
    transform/{text.py,structure.py,validators.py,llm_extract.py,tables.py,cases.py}
    load/{schema.py,loader.py,candidates.py}          Neo4j constraints, MERGE logic, candidates
    serve/{query.py,web.py}                           as-of queries, context packs, Q&A page
    report.py   cli.py                                run report; `python -m kg.cli ...`
  tests/ (+ tests/fixtures/)
```

---

### Task 1: Scaffold, Docker and graph schema

**Files:** Create `kg/docker-compose.yml`, `kg/pyproject.toml`, `kg/.env.example`, `kg/src/kg/{__init__,config}.py`, `kg/src/kg/load/schema.py`, `kg/tests/conftest.py`, `kg/tests/test_schema.py`.

**Interfaces:**
- Produces: `config.Settings` (frozen dataclass: `neo4j_uri: str = "bolt://localhost:7687"`, `neo4j_user`, `neo4j_password`, `data_dir: Path = kg/data`), `config.load_settings() -> Settings` (reads env, then `kg/.env`); `schema.CONSTRAINTS: list[str]` and `schema.apply_schema(session, embedding_dim: int) -> None` (idempotent); pytest marker `integration` and fixture `neo4j_session` (skips when the bolt port is unreachable).

- [ ] **Step 1:** Write `docker-compose.yml`: service `neo4j` image `neo4j:5-community`, ports `7474` and `7687`, volume `kg_neo4j_data`, `NEO4J_AUTH=neo4j/${NEO4J_PASSWORD}`, a healthcheck on bolt. `kg/.env.example` lists `NEO4J_PASSWORD`, optional `QA_PROVIDER`, the three API key names.
- [ ] **Step 2: Failing test** `test_apply_schema_is_idempotent` (marked `integration`): call `apply_schema(session, 8)` twice; assert `SHOW CONSTRAINTS` contains uniqueness on `Law.id`, `Provision.id`, `Source.content_hash`, `Zone.id`, `Case.id`, `Candidate.id`, and `SHOW INDEXES` contains `provision_embedding` of type VECTOR with 8 dimensions.
- [ ] **Step 3:** Implement `apply_schema` with `CREATE CONSTRAINT ... IF NOT EXISTS` and `CREATE VECTOR INDEX provision_embedding IF NOT EXISTS ... cosine`.
- [ ] **Step 4:** `cd kg && uv sync && docker compose up -d && uv run pytest -m integration tests/test_schema.py -v` → PASS (AC1).
- [ ] **Step 5:** Commit `feat(kg): scaffold, docker compose and schema`.

### Task 2: Models, stable ids and the raw-document store

**Files:** Create `kg/src/kg/{models,ids}.py`, `kg/src/kg/store/raw.py`, `kg/tests/test_ids.py`, `kg/tests/test_raw_store.py`.

**Interfaces:**
- Produces (`models.py`, frozen dataclasses): `DocRef(source_id: str, url: str, title: str, published_hint: str | None = None)`; `RawDoc(ref: DocRef, content: bytes, content_hash: str, retrieved_at: str, content_type: str)`; `Evidence(source_hash: str, page: int | None, quote: str)`; `LawRef(municipality: str, kind: str, number: int, year: int)`; `LawFact(id, municipality, kind, number, year, title, enacted_on, published_on, effective_from, effective_to, evidence: list[Evidence], verification: str = "machine_checked")` (dates `str | None`); `ProvisionFact(law_id, path, text, valid_from, valid_to)`; `RelationFact(kind: str, source_law_id: str, target: LawRef, scope: str, provisions: list[str], evidence: Evidence)` with `kind` in `AMENDS, REPEALS, REVISES, REGULATES, REPLACES`, `scope` in `total, partial`; `ParameterFact(zone, sector, kind, value, unit, comparator, evidence: Evidence)`.
- Produces (`ids.py`): `law_id(ref: LawRef) -> str` giving `pe:recife:lei:2025:19426` (kinds: `lei`, `lc`, `decreto`, `portaria`, `in`, `dl`); `parse_law_ref(text: str, municipality: str) -> LawRef | None`; `provision_id(law_id: str, path: str) -> str` giving `<law_id>#art-78-par-1-inc-III`.
- Produces (`store/raw.py`): `RawStore(root: Path)` with `put(doc: RawDoc) -> Path` (path `<root>/<hash[:2]>/<hash>`, writes once) and `get(content_hash: str) -> bytes | None`.

- [ ] **Step 1: Failing tests.** `test_ids.py`: `parse_law_ref("Lei nº 19.426/25", "recife")`, `parse_law_ref("LEI Nº 19.426, de 2025", "recife")` and `parse_law_ref("Lei 19426/2025", "recife")` each give `LawRef("recife","lei",19426,2025)`; `law_id(LawRef("recife","lc",2,2021)) == "pe:recife:lc:2021:2"`; `parse_law_ref("Lei Complementar nº 02, de 23 de abril de 2021", "recife")` gives kind `lc`, number 2, year 2021; `parse_law_ref("a lei do bairro", "recife") is None`. `test_raw_store.py`: putting the same bytes twice leaves one file; `get` returns the bytes; an unknown hash returns `None`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. Two-digit years `>= 40` mean 19xx, otherwise 20xx. **Step 4:** Run → PASS. **Step 5:** Commit.

### Task 3: Text extraction and structure parsing

**Files:** Create `kg/src/kg/transform/{text,structure}.py`, `kg/tests/test_text.py`, `kg/tests/test_structure.py`, `kg/tests/fixtures/lpuos_art201_204.txt`.

**Interfaces:**
- Produces (`text.py`): `Page(number: int, text: str, ocr: bool)`; `extract_pages(pdf_bytes: bytes, ocr_fallback: bool = True) -> list[Page]` (text layer through PyMuPDF; a page with under 100 characters is OCR'd with the `tesseract` CLI, `-l por`, when available; raises `UnreadableDocument` if the document has no usable text at all).
- Produces (`structure.py`): `Article(path: str, text: str, page: int | None)`; `split_articles(pages: list[Page]) -> list[Article]` (paths like `art-201`; `ANEXO IV` headings become `anexo-iv`); `parse_vacatio(text: str) -> int | None` (days from "entrará em vigor N (…) dias após a sua publicação"); `find_relation_sentences(text: str) -> list[str]` (sentences containing `revog`, `altera`, `acrescenta`, `dá nova redação`, `regulamenta`).
- Fixture content, verbatim from the LPUOS: `Art. 201. Ficam revogadas as Leis Municipais nº 16.176, de 1996; nº 16.286, de 1997; nº 16.719, de 2001, e nº 18.112, de 2015.` and `Art. 204. Esta Lei entrará em vigor 60 (sessenta) dias após a sua publicação.`

- [ ] **Step 1: Failing tests.** `parse_vacatio` on the fixture returns `60`; `parse_vacatio("Esta Lei entra em vigor na data de sua publicação.")` returns `0`; `parse_vacatio("sem prazo")` returns `None`. `split_articles` on the fixture returns two articles with paths `art-201` and `art-204`. `find_relation_sentences` on the fixture returns exactly the art. 201 sentence. A one-page PDF built in the test with PyMuPDF text `"Art. 1º Teste."` gives one `Page(ocr=False)`; a PDF made of only a drawn rectangle raises `UnreadableDocument` when `ocr_fallback=False`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. Normalize soft hyphens and line-break hyphenation before splitting. **Step 4:** Run → PASS. **Step 5:** Commit.

### Task 4: Validators V1 to V5 and the Candidate store

**Files:** Create `kg/src/kg/transform/validators.py`, `kg/src/kg/load/candidates.py`, `kg/tests/test_validators.py`, `kg/tests/test_candidates.py`.

**Interfaces:**
- Consumes: Task 2 models.
- Produces: `normalize(text: str) -> str` (NFC, collapse whitespace, remove soft hyphens, join `-\n` hyphenation); `quote_in_source(quote: str, source_text: str) -> bool` (V1, word for word after `normalize`, case-sensitive); `numbers_in_quote(value: str, quote: str) -> bool` (V2: every number in `value` appears in `quote`, comparing digits with `,` and `.` normalized); `dates_consistent(enacted_on, published_on, effective_from) -> bool` (V4: each present date is on or after the previous one); `ValidationResult(ok: bool, failures: list[str], unresolved: bool = False)` with codes `V1`, `V2`, `V3`, `V4`, `V5`; `validate_relation(rel: RelationFact, source_text: str, known_ids: set[str]) -> ValidationResult` (V1 on `rel.evidence.quote`; V3 schema fields present; V5 target resolves; an unresolved target is **not fatal**: the result stays `ok=True` with `unresolved=True`); `validate_parameter(p: ParameterFact, source_text: str) -> ValidationResult` (V1, V2).
- Produces (`candidates.py`): `Candidate(id: str, kind: str, payload: dict, reasons: list[str], source_hash: str)`; `store_candidate(session, c: Candidate) -> None` (`MERGE` on `id`, label `Candidate`, payload as JSON string).

- [ ] **Step 1: Failing tests.** `quote_in_source("Ficam revogadas as Leis", "…Ficam  revogadas\nas Leis…")` is true; the same quote with `revogadas` changed to `revogados` is false; a quote split by `revoga-\ndas` in the source matches. `numbers_in_quote("1,5", "afastamento de 1,5m")` true; `numbers_in_quote("2,5", "afastamento de 1,5m")` false. `dates_consistent("2025-10-03","2025-10-04","2025-12-03")` true; `("2025-10-04","2025-10-03",None)` false. `validate_relation` with a fabricated quote returns `ok=False, failures=["V1"]` (AC6); with a target not in `known_ids` returns `ok=True, unresolved=True`. Integration test: `store_candidate` twice with the same id leaves one node.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS. **Step 5:** Commit.

### Task 5: LLM layer and structured extraction

**Files:** Create `kg/src/kg/llm.py` (copy of `catalog/qa/llm.py` plus `embed`), `kg/src/kg/transform/llm_extract.py`, `kg/tests/test_llm.py` (copy of `catalog/qa/test_llm.py`), `kg/tests/test_llm_extract.py`.

**Interfaces:**
- Produces (`llm.py`): everything the copied module exposes (`complete(system, user, provider=None, model=None, max_tokens=1200, opener=..., sleep=...) -> tuple[str, str, str]`, `available()`, retry on 429 and 5xx) and `embed(texts: list[str], provider: str | None = None) -> list[list[float]]` (Gemini and OpenAI embedding endpoints; model from `QA_EMBED_MODEL_<PROVIDER>` with defaults to be checked against the provider's current list; raises `ValueError` for a provider without an embedding endpoint).
- Produces (`llm_extract.py`): `extract_relations(sentence: str, source_law_id: str, source_hash: str, page: int | None, *, complete=llm.complete) -> list[RelationFact]` (asks for JSON `{"relations":[{"kind","target":{"kind","number","year"},"scope","provisions","quote"}]}`; any invalid JSON or schema error raises `ExtractionError(reason: str)`); `extract_law_metadata(first_pages_text: str, municipality: str, *, complete=llm.complete) -> dict` (keys `kind, number, year, title, enacted_on, published_on`; unknown values are `None`).
- Cache: results are cached on disk by `sha256(prompt)` under `data_dir/llm_cache/`.

- [ ] **Step 1: Failing tests** with a fake `complete`. For the art. 201 sentence, a fake returning the four targets (16176/1996, 16286/1997, 16719/2001, 18112/2015, scope `total`, kind `REPEALS`) gives four `RelationFact`s whose `evidence.quote` is the sentence; a fake returning `"not json"` raises `ExtractionError`; the same prompt twice calls the fake once (cache hit); a fake raising `RuntimeError("503 from provider (after retries)")` propagates as `ExtractionError` with that reason.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement; relations come from the sentences found by `find_relation_sentences`, not from the whole document. **Step 4:** `cd kg && uv run pytest tests/test_llm.py tests/test_llm_extract.py -v` → PASS. **Step 5:** Commit.

### Task 6: Loader, versions, repeal effects and as-of queries

**Files:** Create `kg/src/kg/load/loader.py`, `kg/src/kg/serve/query.py` (as-of part), `kg/tests/test_loader.py`, `kg/tests/test_asof.py`.

**Interfaces:**
- Consumes: Tasks 1, 2, 4.
- Produces (`loader.py`): `load_source(session, doc: RawDoc) -> None` (`MERGE` `Source` by `content_hash`); `load_law(session, law: LawFact, provisions: list[ProvisionFact], source_hash: str) -> str` (`MERGE` `Law` by `id`; a provision whose `text_hash` changed creates a new `Provision` and `SUPERSEDES` the old one; returns the run action `created | unchanged | updated`); `load_relation(session, rel: RelationFact, result: ValidationResult) -> None` (writes the edge with `evidence` properties; if `result.unresolved` stores an `UnresolvedReference` node linked to the source law and sets **nothing** else); `apply_repeal_effects(session) -> list[str]` (for each resolved `REPEALS` edge whose repealing law has a non-null `effective_from`, set the target's `effective_to` to that date and its `status` to `repealed`; returns the affected law ids); `compute_effective_from(published_on: str | None, vacatio_days: int | None) -> str | None` (null when either is missing). Every written node carries `verification` and `ingested_at`.
- Produces (`query.py`): `law_status_as_of(session, law_id: str, d: str) -> str` returning `in_force | not_yet | repealed | unknown`; `provisions_as_of(session, municipality: str, d: str) -> list[dict]`.

- [ ] **Step 1: Failing integration tests.** `test_load_law_is_idempotent`: loading the same law twice returns `created` then `unchanged` and leaves the node counts equal (AC5). `test_changed_text_supersedes`: a second load with different provision text creates a second `Provision` and one `SUPERSEDES` edge; the old node still exists. `test_repeal_sets_effective_to`: load laws `pe:recife:lei:1996:16176` and `pe:recife:lei:2025:19426` (effective_from `2025-12-03`) and a `REPEALS` edge; after `apply_repeal_effects`, the 1996 law has `effective_to == "2025-12-03"` and `status == "repealed"`. `test_unresolved_repeal_sets_nothing`: a repeal whose target is absent creates one `UnresolvedReference` and `apply_repeal_effects` returns `[]`. `test_missing_publication_date`: `compute_effective_from(None, 60) is None` and `compute_effective_from("2025-10-04", 60) == "2025-12-03"`; the law's status in `law_status_as_of` is `unknown`. `test_asof`: `law_status_as_of(..., "2025-06-01")` for the 1996 law is `in_force`, for `2026-01-01` is `repealed`; for the 2025 law on `2025-11-01` is `not_yet` (AC4).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement with parameterized Cypher only. **Step 4:** Run → PASS. **Step 5:** Commit.

### Task 7: HTTP, licensing-portal and DOM Recife connectors

**Files:** Create `kg/src/kg/extract/{http.py,licensing.py,dom_recife.py}`, `kg/tests/test_connectors.py`.

**Interfaces:**
- Produces (`http.py`): `PoliteClient(min_interval: float = 1.0, user_agent: str = "kg-etl/0.1 (research; public documents)")` with `get(url: str, **kw) -> requests.Response`; it sleeps between calls, retries 429 and 5xx up to 3 times, and raises `Blocked(url)` when the response is a Cloudflare challenge (HTTP 403 or 503 with the text `Just a moment` or `cf-chl`), **never retrying around it**.
- Produces (`licensing.py`): `fetch_document(client: PoliteClient, ref: DocRef) -> RawDoc` (downloads a PDF and checks `Content-Type`); `list_documents(client, landing_url: str) -> list[DocRef]` (PDF links on a portal page).
- Produces (`dom_recife.py`): `list_editions(client, year: int) -> list[DocRef]` (`GET https://dome-backend.app.emprel.gov.br/api/publico/edicoes?ano=YYYY`; `source_id` is `dom-recife-<id>`; `published_hint` is the edition date; editions with `formato != "PDF"` are skipped with a log line); `fetch_edition(client, ref) -> RawDoc` (`.../edicoes/{id}/pdf`).

- [ ] **Step 1: Failing tests** with a fake HTTP layer (monkeypatched `requests.Session.get`). A 403 page containing `Just a moment...` raises `Blocked` after one call; a 503 then 200 sequence returns the 200; `list_editions` on a payload with one PDF edition and one `TEXTO` edition returns one `DocRef`; `list_documents` on an HTML page with two `.pdf` links returns two refs with absolute URLs.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS. **Step 5:** Commit.

### Task 8: Legacy catalog import (Recife and Olinda)

**Files:** Create `kg/src/kg/extract/legacy_catalog.py`, `kg/tests/test_legacy_catalog.py`.

**Interfaces:**
- Produces: `iter_legacy_laws(path: Path, ibge_codes: set[str]) -> Iterator[LawFact]` (reads `catalog/norms.jsonl.gz`; `municipality` slug from the IBGE code, Recife `2611606`, Olinda `2609600`; `published_on` from the catalog's `published` field when present, else null; `verification="unverified"`; one `Evidence` pointing at the catalog source URL with `quote=""`); `iter_legacy_candidate_relations(path, ibge_codes) -> Iterator[Candidate]` (each catalog `relations` entry becomes a `Candidate(kind="legacy_relation")`; **no edge is created and no `effective_to` is ever set from the catalog**).

- [ ] **Step 1: Failing tests** on a three-line gz fixture: the Recife law `Lei Ordinária nº 16.176/1996` yields `LawFact(id="pe:recife:lei:1996:16176")`; a norm of another town is skipped; a catalog relation yields a Candidate and the imported laws have `effective_to is None` (AC2).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS. **Step 5:** Commit.

### Task 9: Document ingest pipeline and the Recife regime manifest

**Files:** Create `kg/src/kg/pipeline.py`, `kg/manifests/recife_current_regime.yaml`, `kg/tests/test_pipeline.py`.

**Interfaces:**
- Consumes: Tasks 3 to 8.
- Produces: `ManifestEntry(source_id: str, url: str, municipality: str, kind: str, number: int, year: int, published_on: str | None, published_basis: str | None)`; `load_manifest(path: Path) -> list[ManifestEntry]`; `ingest_entry(session, client, entry: ManifestEntry, store: RawStore, *, complete=llm.complete) -> IngestResult` where `IngestResult(source_id: str, action: str, law_id: str | None, facts: int, candidates: int, notes: list[str])`. Steps inside: fetch, store, `extract_pages`, `split_articles`, `parse_vacatio`, `compute_effective_from`, relations through `extract_relations` + `validate_relation`, load. Any `UnreadableDocument`, `Blocked` or `ExtractionError` becomes a Candidate and an `IngestResult(action="candidate")`; the loop over entries continues.

- [ ] **Step 1: Manifest.** Create `recife_current_regime.yaml` with these entries: Lei 19.426/2025 (the law-only PDF URL from spec section 2, `published_on: 2025-10-04`, `published_basis: "DOM file name and press; confirm in the DOM edition"`); Portaria SEDUL 054/2026 and 060/2026; Decreto 34.852/2021, 27.529/2013, 39.034/2025, 24.540/2009 (links in `docs/research/...-report.md`, S10 to S16). Locate official URLs for **LC 02/2021, Lei 19.177/2023 and Decreto 38.069/2024** on `conselhodacidade.recife.pe.gov.br/legislacao` and `licenciamentounificado.recife.pe.gov.br`; if one cannot be found write it in the manifest as `url: null` with `note: "not found"` and the run report lists it. Do not use aggregator sites.
- [ ] **Step 2: Failing tests** (fake client and fake `complete`): ingesting the LPUOS fixture text yields a law with `effective_from == "2025-12-03"` and four resolved or unresolved repeal relations, each with `quote` found in the text; an entry whose PDF is image-only returns `action == "candidate"` and the next entry still runs (Review Focus 1); a fake `complete` raising `RuntimeError("503 ...")` yields a Candidate with the reason and no crash (Review Focus 5).
- [ ] **Step 3:** Implement. **Step 4:** Run → PASS. **Step 5:** Commit.
- [ ] **Step 6: Live run (AC3).** `uv run python -m kg.cli ingest manifests/recife_current_regime.yaml` with a Gemini key; then check in the Neo4j browser (`http://localhost:7474`): `pe:recife:lei:2025:19426` has four `REPEALS` edges, `pe:recife:lei:1996:16176`, `pe:recife:lei:1997:16286`, `pe:recife:lei:2001:16719` and `pe:recife:lei:2015:18112` have `effective_to` equal to the law's own `effective_from`. Record any difference from the spec in `kg/README.md` under "Run notes".

### Task 10: Annex IV parameters with dual extraction

**Files:** Create `kg/src/kg/transform/tables.py`, `kg/tests/test_tables.py`, `kg/tests/fixtures/lpuos_annex_iv_page.pdf` (page 94 of the LPUOS, saved from the official PDF).

**Interfaces:**
- Consumes: Tasks 3, 4, 5.
- Produces: `ParamRow(zone: str, sector: str, cells: dict[str, str])` with `cells` keys `ca_min, ca_bas, ca_max, cota_parte, indice_areas_comuns, gab_ate_26m, gab_acima_26m, afast_frontal_ate_8pav, afast_frontal_acima_8pav, afast_lateral_ate_4pav, afast_lateral_acima_4pav, taxa_ocupacao_max`; `extract_rows_geometry(pdf_bytes: bytes, pages: range) -> list[ParamRow]` (PyMuPDF `find_tables`, falling back to word-coordinate clustering); `extract_rows_llm(page_text: str, *, complete=llm.complete) -> list[ParamRow]` (JSON schema); `reconcile(a: list[ParamRow], b: list[ParamRow]) -> tuple[list[ParamRow], list[tuple[ParamRow | None, ParamRow | None]]]` (accepted rows equal on every cell after normalization, no tolerance; the rest as disagreements); `rows_to_parameters(rows, source_hash, page) -> list[ParameterFact]`.

- [ ] **Step 1: Failing tests.** On the fixture page, `extract_rows_geometry` returns a row `ParamRow(zone="ZAN", sector="CAPIBARIBE", ...)` with `ca_min == "N/A"`, `ca_bas == "1"`, `ca_max == "1"`, `taxa_ocupacao_max == "40"` (the values printed on the page for the first three ZAN rows). `reconcile` on identical lists accepts all; with one differing cell the row is returned as a disagreement and not accepted; with a `None` on one side it is a disagreement.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. Deterministic geometry is one of the two independent extractions and the LLM is the other (my call; the spec says "two prompts or two models", and an independent deterministic method is stronger). **Step 4:** Run → PASS.
- [ ] **Step 5: Load (AC7).** Add `load_parameters(session, params: list[ParameterFact], zone_ids) -> int` in `loader.py` creating `Zone`, `Parameter` and `(:Zone)-[:HAS_PARAMETER]->(:Parameter)-[:DEFINED_IN]->(:Provision)`; disagreements become Candidates with the two versions. Live run on pages 94 to 98 and record accepted and rejected counts in the run report.
- [ ] **Step 6:** Commit.

### Task 11: City opinions as Cases

**Files:** Create `kg/src/kg/transform/cases.py`, `kg/manifests/recife_cases.yaml`, `kg/tests/test_cases.py`.

**Interfaces:**
- Produces: `CaseFact(id: str, project: str, date: str | None, zone: str | None, parameters: list[ParameterFact], conditions: list[str], outcome: str | None, evidence: list[Evidence])`; `extract_case(pages: list[Page], source_hash: str, *, complete=llm.complete) -> CaseFact` (every parameter and condition carries a quote validated with V1 and V2; invalid ones are dropped to Candidates); `load_case(session, case: CaseFact) -> None` creating `Case`, `APPLIED`, `IMPOSED`, `IN_ZONE`.
- Manifest: the four public opinion PDFs (spec section 7b item 3; full URLs in the research report S1 to S4): Mood Pina (2025-03-31), Aurora AJAM (2026-05-15), Cruz Cabugá (2023-12-05), Morada Beberibe (2025-05-05).

- [ ] **Step 1: Failing tests** with a fake `complete`. For the Mood Pina fixture text (an excerpt with `Coeficiente 2.46`, `gabarito 65,42`), a fake returning a parameter whose quote is in the text is loaded; one whose quote is not in the text becomes a Candidate (AC6); `conditions` with a missing quote are dropped.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS. **Step 5:** Live run on the four PDFs (AC8). **Step 6:** Commit.

### Task 12: Report, `kg update` and idempotent re-runs

**Files:** Create `kg/src/kg/report.py`, `kg/src/kg/cli.py`, `kg/tests/test_report.py`, `kg/tests/test_cli.py`.

**Interfaces:**
- Produces: `RunReport` (dataclass: `run_id`, `started_at`, `results: list[IngestResult]`, `repealed: list[str]`, `candidates_by_reason: dict[str, int]`, `unresolved: list[str]`, `differences_from_expectations: list[str]`); `write_report(report: RunReport, out_dir: Path) -> tuple[Path, Path]` (Markdown and JSON); CLI `python -m kg.cli init | import-legacy | ingest <manifest> | update | ask "<question>" --town recife [--as-of YYYY-MM-DD] [--zone Z]`; `update` runs every manifest in `manifests/` and the DOM Recife listing since the last `IngestRun`, using `PoliteClient`; an `IngestRun` node records the last successful run.

- [ ] **Step 1: Failing tests.** `write_report` writes both files and the Markdown lists the repealed laws and the candidate reasons. A second `ingest` of the same fake manifest returns all `unchanged` and the report says "no changes"; adding one new entry reports exactly that entry as `created` (AC5). A killed run (an exception on the second entry) leaves the first entry loaded; the re-run loads the second and reports the first as `unchanged` (Review Focus 5).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS. **Step 5:** Commit.

### Task 13: Serving: context pack and Q&A page

**Files:** Create `kg/src/kg/serve/web.py`, extend `kg/src/kg/serve/query.py`, `kg/tests/test_query.py`.

**Interfaces:**
- Consumes: Tasks 5, 6, 10.
- Produces: `Warning` codes `repealed`, `superseded`, `transitional`, `unverified`, `ocr`, `zone_missing`, `parameter_not_extracted`; `ContextItem(text: str, source_url: str, page: int | None, quote: str, valid_from: str | None, valid_to: str | None, verification: str, warnings: list[str])`; `ContextPack(items: list[ContextItem], warnings: list[str])`; `build_context_pack(session, question: str, municipality: str, zone: str | None, as_of: str, k: int = 12, *, embed=llm.embed) -> ContextPack` (vector search over `provision_embedding`, then graph expansion: amendments and repeals, the zone's `Parameter`s, overlays, similar `Case`s; excludes `Candidate` nodes; items from laws repealed on `as_of` are dropped and a `repealed` warning is added to the pack).
- `web.py`: a stdlib HTTP page like `catalog/qa/serve.py` (question box, optional zone, as-of date, provider dropdown, "Copiar prompt" button, always shows "unverified"); when `zone` is missing the prompt tells the model to ask for it.

- [ ] **Step 1: Failing tests** with a fake embedder and a tiny graph (two laws, one repealed before `as_of`, one `Candidate`): the pack contains the in-force provision, not the repealed one; the pack warnings include `repealed`; no item comes from a `Candidate`; with `zone=None` the pack warnings include `zone_missing`; a zone with no `Parameter` yields `parameter_not_extracted` and still returns the provisions (spec 7b item 4).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement; embeddings are generated at load time for each `Provision` (add `embed_provisions(session, embed=llm.embed, batch=64) -> int` to the loader and call it at the end of `ingest`). **Step 4:** Run → PASS. **Step 5: Live check (AC9, AC4).** `uv run python -m kg.cli ask "qual a taxa de ocupação máxima?" --town recife --zone "ZAN CAPIBARIBE" --as-of 2026-01-01` cites the LPUOS Annex IV row; with `--as-of 2025-06-01` the pack contains no LPUOS provision and includes the 1996 law. **Step 6:** Commit.

### Task 14: Olinda generalization test and README

**Files:** Create `kg/manifests/olinda_lc54.yaml`, `kg/tests/test_olinda_e2e.py`, `kg/README.md`.

**Interfaces:** Consumes Tasks 8 and 9.

- [ ] **Step 1:** Manifest entry for Olinda LC 54/2020 (the AMUPE act page `https://www.diariomunicipal.com.br/amupe/materia/5906EAFC`, published 2021-01-15, the SAPL PDF as a second source in `note`). The AMUPE act is an HTML page: add `fetch_html_text(client, ref) -> RawDoc` to `extract/licensing.py` and let `extract_pages` accept `text/html` by stripping tags.
- [ ] **Step 2: Failing integration test** (fake client serving a saved excerpt, fake `complete`): the pipeline loads `pe:olinda:lc:2020:54` with `published_on == "2021-01-15"`, `effective_from == "2021-01-15"` (Art. 281, `vacatio_days == 0`), and the provisions `art-281`; the same code path as Recife, no Olinda-specific branch (AC: generalization).
- [ ] **Step 3:** Implement. **Step 4:** Run → PASS. **Step 5:** Write `kg/README.md`: `docker compose up -d`, `uv sync`, `init`, `import-legacy`, `ingest`, `ask`, the verification states, the "Run notes" section, and the limits (maps are images; nothing is human-verified). **Step 6:** Commit and push.

---

## Self-Review

- **Spec coverage:** goals 1 to 7 map to Tasks 1 to 13; AC1 Task 1; AC2 Task 8; AC3 Task 9; AC4 Tasks 6 and 13; AC5 Tasks 6 and 12; AC6 Tasks 4, 5 and 11; AC7 Task 10; AC8 Task 11; AC9 Task 13; AC10 unit and integration tests in every task. Spec 7b items 1 to 8 appear in Tasks 9 (source wins, differences in README), 11 (opinions), 13 (zone input), 10 (dual extraction), 8 (legacy edges are Candidates), 14 (Olinda), and the copied `llm.py` in Task 5.
- **Deviation to flag:** Task 10 uses a deterministic extraction plus an LLM extraction as the two independent extractions, where the spec words it as two prompts or two models. Reconciliation is stricter than the spec's minimum.
- **Types:** `LawFact`, `RelationFact`, `ParameterFact`, `Evidence`, `RawDoc`, `DocRef`, `IngestResult`, `ContextPack` are defined once (Tasks 2, 9, 13) and used with the same names later.
- **Known unknowns for the builder:** official URLs for LC 02/2021, Lei 19.177/2023 and Decreto 38.069/2024; the exact embedding model names; whether the DOM edition header confirms `2025-10-04`.
