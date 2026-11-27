import re
from datetime import date

import scrapy

from gazette.items import Gazette
from gazette.spiders.base import BaseGazetteSpider

DAY_LINK = re.compile(r"^/(\d{4})/(\d{2})/(\d{2})/[^/?#]+")
EDITION_NUMBER = re.compile(r"\bN[ºo°]?\s*(\d+)\b", re.IGNORECASE)


class PeJaboataoDosGuararapesSpider(BaseGazetteSpider):
    """Raspador do Diário Oficial de Jaboatão dos Guararapes (PE)

    O site (https://diariooficial.jaboatao.pe.gov.br/) foi refeito e não publica
    mais um PDF por edição: cada dia tem uma página HTML com o texto das
    publicações e anexos em PDF. O raspador guarda a própria página do dia como
    arquivo da edição, e o texto fica disponível sem OCR.

    Detalhes de implementação:
        - ``/category/diario-oficial-AAAA?page=N`` lista 12 edições por página,
          da mais nova para a mais antiga.
        - Páginas de dias de 2015 em diante foram vistas no site novo.
    """

    TERRITORY_ID = "2607901"
    name = "pe_jaboatao_dos_guararapes"
    allowed_domains = ["diariooficial.jaboatao.pe.gov.br"]
    start_date = date(2015, 10, 3)

    BASE_URL = "https://diariooficial.jaboatao.pe.gov.br"

    async def start(self):
        for year in range(self.end_date.year, self.start_date.year - 1, -1):
            yield self._listing_request(year, 1)

    def _listing_request(self, year, page):
        return scrapy.Request(
            f"{self.BASE_URL}/category/diario-oficial-{year}?page={page}",
            callback=self.parse,
            cb_kwargs={"year": year, "page": page},
        )

    def parse(self, response, year, page):
        seen = set()
        oldest = None
        for link in response.css("a"):
            href = link.attrib.get("href", "")
            match = DAY_LINK.match(href)
            if not match or href in seen:
                continue
            seen.add(href)

            gazette_date = date(*map(int, match.groups()))
            oldest = min(gazette_date, oldest) if oldest else gazette_date
            if not self.start_date <= gazette_date <= self.end_date:
                continue

            title = " ".join(link.css("::text").getall())
            number = EDITION_NUMBER.search(title)
            yield Gazette(
                date=gazette_date,
                edition_number=number.group(1) if number else "",
                is_extra_edition="extra" in href.lower(),
                file_urls=[response.urljoin(href)],
                power="executive",
            )

        # Pages are newest first: keep paging until the year is exhausted or the
        # edge of the requested period is reached.
        if seen and oldest and oldest >= self.start_date:
            yield self._listing_request(year, page + 1)
