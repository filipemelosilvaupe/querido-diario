"""Split a multi-town SIGPUB gazette (e.g. AMUPE) into acts and assign each to a town.

AMUPE publishes one PDF per day with acts from many Pernambuco towns. Every act ends
with ``Código Identificador:XXXXXXXX``. The town is read from the act's header block
(confidence ``high``). When the header names no town but exactly one town is named in
the body, the act is marked ``medium``: a pointer for a human reviewer, not a verdict.
Anything else is ``none`` (no town found) or ``ambiguous`` (header names several towns).
Nothing is ever guessed beyond that.

The module works on the text of each PDF page, so it does not depend on a PDF library.
"""

import csv
import re
import unicodedata
from dataclasses import dataclass
from importlib.resources import files

HIGH = "high"
MEDIUM = "medium"
AMBIGUOUS = "ambiguous"
NONE = "none"

# Running page header printed on every page of the PDF
_PAGE_HEADER = re.compile(
    r"Pernambuco ,[^\n]*ANO[^\n]*\n\s*\n?\s*www\.diariomunicipal\.com\.br/amupe\s+\d+\s*\n"
)
_ACT_END = re.compile(r"C[óo]digo Identificador:\s*([0-9A-Fa-f]{8})")
_HEADER_CHARS = 350


@dataclass(frozen=True)
class Act:
    act_id: str
    territory_id: str
    confidence: str
    first_page: int
    last_page: int
    text: str


def _upper(text):
    return unicodedata.normalize("NFC", text).upper()


def load_territories():
    """Returns ``{IBGE id: name}`` for all territories packaged with the project."""
    path = files("gazette").joinpath("resources/territories.csv")
    with path.open(encoding="utf-8") as csvfile:
        return {row["id"]: row["name"] for row in csv.DictReader(csvfile)}


class ActSplitter:
    def __init__(self, territories=None):
        territories = territories or load_territories()
        self._ids = {_upper(name): tid for tid, name in territories.items()}
        # Longest names first, so "SANTA CRUZ DA BAIXA VERDE" wins over "SANTA CRUZ"
        names = "|".join(
            re.escape(name) for name in sorted(self._ids, key=len, reverse=True)
        )
        end = r"(?![A-ZÀ-Ú])"
        article = r"(?:DE|DO|DA|DOS|DAS)"
        self._header = re.compile(
            r"(?:MUNIC[ÍI]PIO|PREFEITURA(?: MUNICIPAL)?|C[ÂA]MARA(?: MUNICIPAL)?"
            r"|FUNDO[A-ZÀ-Ú ]*?|SECRETARIA[A-ZÀ-Ú ,]*?|ESTADO DE PERNAMBUCO\s+)"
            rf"\s*{article}?\s*({names}){end}"
        )
        self._place = re.compile(
            rf"(?<![A-ZÀ-Ú])({names})\s*(?:/|-|–|,)?\s*(?:PE|PERNAMBUCO)\b"
        )
        self._body = re.compile(
            r"(?:MUNIC[ÍI]PIO|PREFEITURA(?: MUNICIPAL)?|PREFEITO"
            rf"|C[ÂA]MARA(?: MUNICIPAL)?)\s+{article}\s+({names}){end}"
        )

    def split(self, pages):
        """Yields an ``Act`` for each act found in ``pages`` (list of page texts)."""
        text = ""
        page_starts = []
        for number, page in enumerate(pages, start=1):
            page_starts.append((len(text), number))
            text += _PAGE_HEADER.sub("", page) + "\n"

        def page_at(position):
            return max(n for start, n in page_starts if start <= position)

        position = 0
        for match in _ACT_END.finditer(text):
            act_text = text[position : match.end()]
            first = position + len(act_text) - len(act_text.lstrip())
            territory_id, confidence = self._classify(act_text)
            yield Act(
                act_id=match.group(1).upper(),
                territory_id=territory_id,
                confidence=confidence,
                first_page=page_at(first),
                last_page=page_at(match.end() - 1),
                text=act_text.strip(),
            )
            position = match.end()

    def _classify(self, act_text):
        flat = _upper(re.sub(r"\s+", " ", act_text.strip()))
        in_header = set(self._header.findall(flat[:_HEADER_CHARS]))
        if len(in_header) == 1:
            return self._ids[in_header.pop()], HIGH
        if len(in_header) > 1:
            return "", AMBIGUOUS
        in_body = set(self._place.findall(flat)) | set(self._body.findall(flat))
        if len(in_body) == 1:
            return self._ids[in_body.pop()], MEDIUM
        return "", NONE
