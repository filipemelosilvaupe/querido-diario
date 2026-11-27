import asyncio
import json
from datetime import date

from scrapy.http import TextResponse

from gazette.spiders.pe.pe_caruaru import PeCaruaruSpider


async def collect_start_requests(spider):
    return [request async for request in spider.start()]


def make_response(payload):
    return TextResponse(
        url=f"{PeCaruaruSpider.BASE_URL}/consultar",
        body=json.dumps(payload).encode("utf-8"),
        encoding="utf-8",
    )


def edition(day, name, url, resumo="."):
    return {
        "dataEntrada": day,
        "resumo": resumo,
        "arquivo": {"nome": name, "url": url},
    }


def test_start_requests_the_period_in_one_query():
    spider = PeCaruaruSpider(start="2026-11-01", end="2026-11-26")

    (request,) = asyncio.run(collect_start_requests(spider))

    assert request.url == (
        "https://diariooficial.caruaru.pe.gov.br/consultar?tipo=2"
        "&dataInicio=2026-11-01&dataFim=2026-11-26"
    )


def test_parse_emits_pdf_editions_with_number_extra_flag_and_quoted_url():
    spider = PeCaruaruSpider(start="2020-04-01", end="2020-12-31")
    payload = [
        edition(
            "2020-04-26",
            "Diario Oficial 1032",
            "/diario/Diario Oficial 1032.pdf",
            "Edição Extraordinária.",
        ),
        edition("2020-04-30", "Diario Oficial 1034", "/diario/Diario Oficial 1034.pdf"),
        edition("2019-12-31", "Diario Oficial 900", "/diario/Diario Oficial 900.pdf"),
    ]

    gazettes = list(spider.parse(make_response(payload)))

    assert [g["date"] for g in gazettes] == [date(2020, 4, 26), date(2020, 4, 30)]
    assert [g["edition_number"] for g in gazettes] == ["1032", "1034"]
    assert [g["is_extra_edition"] for g in gazettes] == [True, False]
    assert gazettes[0]["file_urls"] == [
        "https://diariooficial.caruaru.pe.gov.br/diario/Diario%20Oficial%201032.pdf"
    ]


def test_parse_skips_rar_files():
    spider = PeCaruaruSpider(start="2015-11-01", end="2015-11-30")
    payload = [edition("2015-11-25", "diario_oficial_208", "/diario/d208.part1.rar")]

    assert list(spider.parse(make_response(payload))) == []
