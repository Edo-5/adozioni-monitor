import copy
from monitor.transform import build_desired, parse_ente, stat_slots, OPER


def test_conteggi(artifacts):
    d = build_desired(artifacts)
    assert (len(d["enti"]), len(d["paesi"]), len(d["ente_paese"]), len(d["statistiche"])) == (43, 86, 413, 212)
    assert d["stat_unassigned"] == 14
    assert len(d["fonti"]) == 4


def test_mapping_marker(artifacts):
    d = build_desired(artifacts)
    from collections import Counter
    assert Counter(v["oper"] for v in d["ente_paese"].values()) == {
        "OPERATIVO": 277, "NON OPERATIVO": 94, "ACCREDITAMENTO IN RINNOVO": 30, "": 8, "SOSPESO": 4}
    assert OPER["A"] == OPER["O"] == "OPERATIVO"


def test_casi_ambigui_sempre_da_verificare(artifacts):
    d = build_desired(artifacts)
    for v in d["ente_paese"].values():
        if v["oper"] == "":
            assert v["stato"] == "DA VERIFICARE"


def test_slot_statistiche(artifacts):
    s = stat_slots(artifacts["statistiche"]["metric_columns"])
    assert s["pend"]["as_of"].startswith("2026-06-30")
    assert (s["a_corr"]["period_start"][:10], s["a_corr"]["period_end"][:10]) == ("2026-01-01", "2026-06-30")
    assert s["a_ult"]["period_end"][:10] == "2025-12-31" and s["a_prec"]["period_end"][:10] == "2024-12-31"


def test_contatti_senza_dati_personali(artifacts):
    for e in artifacts["enti"]["entities"]:
        p = parse_ente(e)
        blob = " ".join(str(v) for v in p.values())
        assert "Legale rappresentante" not in blob and "Atto costitutivo" not in blob
        if p["web"]:
            assert p["web"].startswith("http")


def test_regioni_ente_noto(artifacts):
    e = next(x for x in artifacts["enti"]["entities"] if x["nome_canonico"].startswith("AAA"))
    r = parse_ente(e)["regioni"].split(", ")
    assert "Lombardia" in r and "Piemonte" not in r and "Valle d'Aosta" not in r


def test_indirizzo_senza_coda_telefonica(artifacts):
    for e in artifacts["enti"]["entities"]:
        a = parse_ente(e)["addr"]
        assert "Telefon" not in a and "Mail" not in a and "Fax" not in a


def test_pendenti_discordanti_vanno_in_verifica(artifacts):
    d = build_desired(artifacts)
    conf = [v for v in d["statistiche"].values() if v["stato"] == "DA VERIFICARE"]
    assert len(conf) == 4 and all("non concordano" in v["note"] for v in conf)
