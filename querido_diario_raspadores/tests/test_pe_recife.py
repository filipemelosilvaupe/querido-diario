import asyncio
import json
from datetime import date

from scrapy.http import TextResponse

from gazette.spiders.pe.pe_recife import PeRecifeSpider


async def collect_start_requests(spider):
    return [request async for request in spider.start()]


def make_response(payload):
    return TextResponse(
        url=f"{PeRecifeSpider.API_URL}/edicoes?ano=2022",
        body=json.dumps(payload).encode("utf-8"),
        encoding="utf-8",
    )


def edition(id_, day, number, kind="ORDINARIA", fmt="PDF"):
    return {
        "id": id_,
        "ano": int(day[:4]),
        "numero": number,
        "tipo": kind,
        "data": day,
        "nome": f"DO Recife {number} Edição",
        "paginas": 10,
        "versao": "abc",
        "formato": fmt,
    }


def test_start_requests_one_listing_per_year():
    spider = PeRecifeSpider(start="2021-06-01", end="2023-02-01")

    urls = [r.url for r in asyncio.run(collect_start_requests(spider))]

    assert urls == [
        f"{PeRecifeSpider.API_URL}/edicoes?ano=2021",
        f"{PeRecifeSpider.API_URL}/edicoes?ano=2022",
        f"{PeRecifeSpider.API_URL}/edicoes?ano=2023",
    ]


def test_parse_emits_pdf_editions_in_period_with_extra_flag():
    spider = PeRecifeSpider(start="2022-01-05", end="2022-01-31")
    payload = [
        edition(747, "2022-01-04", 1),  # before the period
        edition(748, "2022-01-06", 2),
        edition(900, "2022-01-07", 3, kind="EXTRA"),
        edition(901, "2022-02-01", 4),  # after the period
    ]

    gazettes = list(spider.parse(make_response(payload)))

    assert [g["date"] for g in gazettes] == [date(2022, 1, 6), date(2022, 1, 7)]
    assert [g["edition_number"] for g in gazettes] == ["2", "3"]
    assert [g["is_extra_edition"] for g in gazettes] == [False, True]
    assert gazettes[0]["file_urls"] == [f"{PeRecifeSpider.API_URL}/edicoes/748/pdf"]


def test_parse_skips_text_only_editions():
    spider = PeRecifeSpider(start="2015-01-01", end="2015-01-31")
    payload = [edition(3964, "2015-01-03", 1, fmt="TEXTO")]

    assert list(spider.parse(make_response(payload))) == []
