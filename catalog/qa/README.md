# Prototype Q&A (local, cheap)

1. `python3 build_index.py`   builds `../data/index.db` (SQLite FTS5, no embeddings, no cost). About 93k chunks, a minute.
   It reads `../data/norms.jsonl`, or the committed `../norms.jsonl.gz` on a fresh clone.
2. `python3 serve.py`         opens http://localhost:8765 (question box, sources, prompt).
   or `python3 ask.py "pergunta"` in the terminal.
3. LLM answer, with any ONE of these keys. Put it in `catalog/.env` (copy `catalog/.env.example`; git ignores `.env`) or export it in your shell. Nothing to install:
   - `ANTHROPIC_API_KEY` (default model claude-haiku-5-5)
   - `OPENAI_API_KEY` (default gpt-4o-mini)
   - `GEMINI_API_KEY` or `GOOGLE_API_KEY` (default gemini-2.0-flash)

   Then `python3 serve.py` (the page has a model dropdown for the keys it finds) or
   `python3 ask.py "pergunta" --provider=openai`. Force a provider with `QA_PROVIDER=...`.
   Set `QA_MODEL_ANTHROPIC`, `QA_MODEL_OPENAI` or `QA_MODEL_GEMINI` to use another model: model names change,
   so check your provider's list if a default stops working. Without a key, copy the prompt into any chat.
   The question and the retrieved law excerpts are sent to the provider you choose.
4. Tests: `python3 test_llm.py` (fake network, no keys needed).

How it answers: finds the town in the question, keyword-searches only that town's chunks (BM25),
sends the top 10 chunks to the LLM with strict rules (cite, say "not found", warn about amended/OCR/unverified).
Limits: keyword search (no semantic matching), no zoning map, only 3,032 norms have text.
Nothing here is verified by a person: an answer is a lead to check, not legal advice.
