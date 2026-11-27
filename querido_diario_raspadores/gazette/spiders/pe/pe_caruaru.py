import re
from datetime import date, datetime
from urllib.parse import quote

import scrapy

from gazette.items import Gazette
from gazette.spiders.base import BaseGazetteSpider


class PeCaruaruSpider(BaseGazetteSpider):
    """Raspador do Diário Oficial de Caruaru (PE)

    O portal https://diariooficial.caruaru.pe.gov.br/ tem um endpoint JSON usado
    pela própria página: ``/consultar?tipo=2&dataInicio=AAAA-MM-DD&dataFim=AAAA-MM-DD``
    devolve todas as edições do período, com o caminho do PDF em ``arquivo.url``.

    Detalhes de implementação:
        - A edição mais antiga é de 07/12/2011.
        - Há 3 arquivos ``.rar`` (edição 208, 25/11/2015, em partes). Eles são
          ignorados e registrados no log.
    """

    name = "pe_caruaru"
    TERRITORY_ID = "2604106"
    allowed_domains = ["diariooficial.caruaru.pe.gov.br"]
    start_date = date(2011, 12, 7)

    BASE_URL = "https://diariooficial.caruaru.pe.gov.br"

    async def start(self):
        yield scrapy.Request(
            f"{self.BASE_URL}/consultar?tipo=2"
            f"&dataInicio={self.start_date.isoformat()}"
            f"&dataFim={self.end_date.isoformat()}",
            callback=self.parse,
        )

    def parse(self, response):
        for edition in response.json():
            gazette_date = datetime.strptime(edition["dataEntrada"], "%Y-%m-%d").date()
            if not self.start_date <= gazette_date <= self.end_date:
                continue

            file_info = edition["arquivo"]
            if not file_info["url"].lower().endswith(".pdf"):
                self.logger.info(f"Skipping non-PDF file {file_info['url']}.")
                continue

            number = re.search(r"\d+", file_info["nome"])
            yield Gazette(
                date=gazette_date,
                edition_number=number.group() if number else "",
                is_extra_edition="extra" in (edition.get("resumo") or "").lower(),
                file_urls=[f"{self.BASE_URL}{quote(file_info['url'])}"],
                power="executive",
            )
