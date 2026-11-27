import asyncio
from datetime import date

from gazette.spiders.pe.pe_amupe import PeAmupeSpider


async def collect_start_requests(spider):
    return [request async for request in spider.start()]


def test_amupe_spider_is_configured_for_the_amupe_calendar():
    spider = PeAmupeSpider()

    assert spider.TERRITORY_ID == "2600000"
    assert spider.start_date == date(2009, 11, 12)
    start_requests = asyncio.run(collect_start_requests(spider))
    assert [r.url for r in start_requests] == [
        "https://www.diariomunicipal.com.br/amupe/"
    ]
