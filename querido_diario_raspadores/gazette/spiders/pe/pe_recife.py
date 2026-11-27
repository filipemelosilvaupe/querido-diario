from datetime import date, datetime

import scrapy

from gazette.items import Gazette
from gazette.spiders.base import BaseGazetteSpider


class PeRecifeSpider(BaseGazetteSpider):
    """Raspador do Diário Oficial do Recife (PE)

    Usa a API pública do `Diário Oficial do Recife
    <https://diariooficial.recife.pe.gov.br/>`_, a mesma consumida pelo site.
    Ela substitui os sistemas anteriores (``dome.recife.pe.gov.br/dome`` e
    ``ws.cepe.com.br``), que hoje redirecionam para o site novo ou não respondem.

    Detalhes de implementação:
        - ``GET /edicoes?ano=AAAA`` lista todas as edições do ano, ordinárias e
          extras, e ``GET /edicoes/{id}/pdf`` devolve o PDF da edição.
        - As edições de ``formato=TEXTO`` (47 edições no início de 2015) não têm
          PDF. Elas são ignoradas e registradas no log.
    """

    name = "pe_recife"
    TERRITORY_ID = "2611606"
    allowed_domains = ["dome-backend.app.emprel.gov.br"]
    start_date = date(2015, 1, 3)

    API_URL = "https://dome-backend.app.emprel.gov.br/api/publico"

    async def start(self):
        for year in range(self.start_date.year, self.end_date.year + 1):
            yield scrapy.Request(
                f"{self.API_URL}/edicoes?ano={year}", callback=self.parse
            )

    def parse(self, response):
        for edition in response.json():
            gazette_date = datetime.strptime(edition["data"], "%Y-%m-%d").date()
            if not self.start_date <= gazette_date <= self.end_date:
                continue

            if edition.get("formato") != "PDF":
                self.logger.info(
                    f"Skipping {edition['nome']}: format "
                    f"{edition.get('formato')} has no PDF."
                )
                continue

            yield Gazette(
                date=gazette_date,
                edition_number=str(edition["numero"]),
                is_extra_edition=edition["tipo"] == "EXTRA",
                file_urls=[f"{self.API_URL}/edicoes/{edition['id']}/pdf"],
                power="executive_legislative",
            )
