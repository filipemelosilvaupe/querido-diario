import asyncio
from datetime import date

from scrapy.http import HtmlResponse

from gazette.spiders.pe.pe_jaboatao_dos_guararapes import (
    PeJaboataoDosGuararapesSpider,
)

BASE = PeJaboataoDosGuararapesSpider.BASE_URL


async def collect_start_requests(spider):
    return [request async for request in spider.start()]


def make_response(links, page=1, year=2026):
    anchors = "".join(f'<a href="{href}"><h2>{title}</h2></a>' for href, title in links)
    return HtmlResponse(
        url=f"{BASE}/category/diario-oficial-{year}?page={page}",
        body=f"<html><body>{anchors}</body></html>".encode("utf-8"),
        encoding="utf-8",
    )


def test_start_requests_one_listing_per_year_newest_first():
    spider = PeJaboataoDosGuararapesSpider(start="2024-06-01", end="2026-02-01")

    urls = [r.url for r in asyncio.run(collect_start_requests(spider))]

    assert urls == [
        f"{BASE}/category/diario-oficial-2026?page=1",
        f"{BASE}/category/diario-oficial-2025?page=1",
        f"{BASE}/category/diario-oficial-2024?page=1",
    ]


def test_parse_emits_day_pages_in_period_and_requests_next_page():
    spider = PeJaboataoDosGuararapesSpider(start="2026-11-10", end="2026-11-30")
    response = make_response(
        [
            (
                "/2026/11/27/27-de-novembro-de-2026-xxxiv-no-223-jaboatao",
                "27 DE NOVEMBRO DE 2026 – XXXV – Nº 223 – JABOATÃO",
            ),
            (
                "/2026/11/12/12-de-novembro-extra-edicao-extraordinaria",
                "12 DE NOVEMBRO – EDIÇÃO EXTRAORDINÁRIA – Nº 213",
            ),
            ("/category/diario-oficial-2026", "Diário Oficial | 2026"),
        ]
    )

    results = list(spider.parse(response, year=2026, page=1))

    gazettes = [r for r in results if not hasattr(r, "callback")]
    requests = [r for r in results if hasattr(r, "callback")]
    assert [g["date"] for g in gazettes] == [date(2026, 11, 27), date(2026, 11, 12)]
    assert [g["edition_number"] for g in gazettes] == ["223", "213"]
    assert [g["is_extra_edition"] for g in gazettes] == [False, True]
    assert gazettes[0]["file_urls"] == [
        f"{BASE}/2026/11/27/27-de-novembro-de-2026-xxxiv-no-223-jaboatao"
    ]
    assert [r.url for r in requests] == [f"{BASE}/category/diario-oficial-2026?page=2"]


def test_parse_stops_paging_once_before_the_period_start():
    spider = PeJaboataoDosGuararapesSpider(start="2026-11-20", end="2026-11-30")
    response = make_response(
        [
            ("/2026/11/27/27-de-novembro-de-2026-no-223", "Nº 223"),
            ("/2026/11/11/11-de-novembro-de-2026-no-212", "Nº 212"),
        ]
    )

    results = list(spider.parse(response, year=2026, page=1))

    assert len([r for r in results if not hasattr(r, "callback")]) == 1
    assert not [r for r in results if hasattr(r, "callback")]
