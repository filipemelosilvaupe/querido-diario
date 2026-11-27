import pytest

from gazette.utils.sigpub_acts import (
    AMBIGUOUS,
    HIGH,
    MEDIUM,
    NONE,
    ActSplitter,
    load_territories,
)

TERRITORIES = {
    "2609600": "Olinda",
    "2602902": "Cabo de Santo Agostinho",
    "2612109": "Santa Cruz da Baixa Verde",
    "2612455": "Santa Cruz",
    "2611606": "Recife",
}

FILLER = "Considerando o disposto na legislação vigente, resolve: " * 8

PAGE_HEADER = (
    "Pernambuco , 13 de Maio de 2025   •   Diário Oficial dos Municípios do "
    "Estado de Pernambuco   •    ANO XVI | Nº 3840 \n \n"
    "      www.diariomunicipal.com.br/amupe      {n} \n"
)


def page(n, body):
    return PAGE_HEADER.format(n=n) + body


@pytest.fixture
def splitter():
    return ActSplitter(TERRITORIES)


def test_town_in_header_is_high_confidence(splitter):
    pages = [
        page(
            1,
            "ESTADO DE PERNAMBUCO\nMUNICÍPIO DE OLINDA\nPORTARIA Nº 1/2025\n"
            "Texto.\nPublicado por: Fulano\nCódigo Identificador:039A97C5\n",
        )
    ]
    (act,) = splitter.split(pages)
    assert (act.territory_id, act.confidence) == ("2609600", HIGH)
    assert act.act_id == "039A97C5"
    assert (act.first_page, act.last_page) == (1, 1)


def test_multiple_acts_split_and_page_numbers_follow_the_act(splitter):
    pages = [
        page(
            1,
            "ESTADO DE PERNAMBUCO\nMUNICÍPIO DE OLINDA\nDECRETO 1\n"
            "Código Identificador:AAAAAAAA\n"
            "ESTADO DE PERNAMBUCO\nPREFEITURA MUNICIPAL DO CABO DE SANTO "
            "AGOSTINHO\nLEI 2\nPrimeira parte\n",
        ),
        page(2, "segunda parte\nCódigo Identificador:BBBBBBBB\n"),
    ]
    first, second = splitter.split(pages)
    assert (first.territory_id, first.first_page, first.last_page) == (
        "2609600",
        1,
        1,
    )
    assert (second.territory_id, second.first_page, second.last_page) == (
        "2602902",
        1,
        2,
    )


def test_longest_name_wins(splitter):
    pages = [
        page(
            1,
            "MUNICÍPIO DE SANTA CRUZ DA BAIXA VERDE\nLEI 3\n"
            "Código Identificador:CCCCCCCC\n",
        )
    ]
    (act,) = splitter.split(pages)
    assert (act.territory_id, act.confidence) == ("2612109", HIGH)


def test_header_without_town_uses_single_town_in_body_as_medium(splitter):
    pages = [
        page(
            1,
            "GABINETE DO PREFEITO\nPORTARIA 4\n" + FILLER + "O Prefeito do Município "
            "de Olinda resolve.\nCódigo Identificador:DDDDDDDD\n",
        )
    ]
    (act,) = splitter.split(pages)
    assert (act.territory_id, act.confidence) == ("2609600", MEDIUM)


def test_body_with_several_towns_is_not_assigned(splitter):
    pages = [
        page(
            1,
            "GABINETE DO PREFEITO\nPORTARIA 5\n" + FILLER + "Prefeitura de Olinda e "
            "Prefeitura de Recife.\nCódigo Identificador:EEEEEEEE\n",
        )
    ]
    (act,) = splitter.split(pages)
    assert (act.territory_id, act.confidence) == ("", NONE)


def test_no_town_anywhere_is_none(splitter):
    pages = [page(1, "FUNDO DE SAÚDE\nAVISO\nCódigo Identificador:FFFFFFFF\n")]
    (act,) = splitter.split(pages)
    assert (act.territory_id, act.confidence) == ("", NONE)


def test_header_with_two_towns_is_ambiguous(splitter):
    pages = [
        page(
            1,
            "MUNICÍPIO DE OLINDA / MUNICÍPIO DE RECIFE\nAVISO\n"
            "Código Identificador:11111111\n",
        )
    ]
    (act,) = splitter.split(pages)
    assert (act.territory_id, act.confidence) == ("", AMBIGUOUS)


def test_text_after_last_identifier_is_not_an_act(splitter):
    pages = [
        page(
            1,
            "MUNICÍPIO DE OLINDA\nLEI\nCódigo Identificador:22222222\nresto sem fim\n",
        )
    ]
    assert len(list(splitter.split(pages))) == 1


def test_packaged_territories_cover_pernambuco_and_resolve_names():
    territories = load_territories()
    assert len(territories) == 185
    assert ActSplitter(territories)._ids["SÃO CAITANO"].startswith("26")
