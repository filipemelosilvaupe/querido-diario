from datetime import date

from gazette.spiders.base.sigpub import BaseSigpubSpider


class PeAmupeSpider(BaseSigpubSpider):
    """Raspador do Diário Oficial dos Municípios do Estado de Pernambuco (AMUPE)

    O https://www.diariomunicipal.com.br/amupe/ publica um único PDF por dia com
    os atos de mais de uma centena de municípios e consórcios. Por isso o
    raspador usa o código do estado (2600000) em vez do de um município. A
    atribuição de cada ato ao município é feita depois, por
    ``gazette.utils.sigpub_acts`` (veja ``tools/amupe_act_index.py``).

    A edição mais antiga encontrada é a nº 1, de 12/11/2009.
    """

    TERRITORY_ID = "2600000"
    name = "pe_amupe"
    CALENDAR_URL = "https://www.diariomunicipal.com.br/amupe/"
    start_date = date(2009, 11, 12)
