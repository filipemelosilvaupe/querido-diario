"""Index the acts of a downloaded AMUPE gazette PDF by town.

Usage (from querido_diario_raspadores/):
    uv run --group analysis python tools/amupe_act_index.py GAZETTE.pdf OUT.jsonl

Writes one JSON line per act: act id, town (IBGE code), confidence, pages, the
official act URL and the act text. Only ``high`` confidence acts should be taken
as belonging to the town; ``medium`` / ``ambiguous`` / ``none`` go to human review.
"""

import json
import sys

from pypdf import PdfReader

from gazette.utils.sigpub_acts import ActSplitter

ACT_URL = "https://www.diariomunicipal.com.br/amupe/materia/{act_id}"


def main(pdf_path, out_path):
    pages = [page.extract_text() or "" for page in PdfReader(pdf_path).pages]
    with open(out_path, "w", encoding="utf-8") as out:
        for act in ActSplitter().split(pages):
            record = {
                "act_id": act.act_id,
                "territory_id": act.territory_id,
                "confidence": act.confidence,
                "first_page": act.first_page,
                "last_page": act.last_page,
                "source_url": ACT_URL.format(act_id=act.act_id),
                "text": act.text,
            }
            out.write(json.dumps(record, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:3])
