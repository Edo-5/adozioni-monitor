import copy, datetime as dt
import pytest
from conftest import NOW, run, table
from monitor.backends import XlsxBackend
from monitor.sync import SyncAbort, sync
from monitor.schema import SHEETS


def rows(path, sheet, **flt):
    return [r for r in table(path, sheet) if all(r.get(k) == v for k, v in flt.items())]


def test_prima_carica(loaded):
    assert len(rows(loaded, "ENTI")) == 43
    assert len(rows(loaded, "PAESI")) == 86
    assert len(rows(loaded, "ENTE_PAESE")) == 413
    assert len(rows(loaded, "STATISTICHE")) == 212
    assert len(rows(loaded, "ENTE_PAESE", stato="DA VERIFICARE")) == 9
    assert len(rows(loaded, "STATISTICHE", stato="DA VERIFICARE")) == 4
    ids = [r["id"] for r in rows(loaded, "ENTI")]
    assert len(set(ids)) == 43 and ids[0] == "ENT-001" and ids[-1] == "ENT-043"


def test_telefono_mantiene_zero_iniziale(loaded):
    aaa = [r for r in rows(loaded, "ENTI") if r["nome"].startswith("AAA")][0]
    assert aaa["tel"] == "072153796" and isinstance(aaa["tel"], str)


def test_idempotente(loaded, artifacts):
    rep = run(loaded, copy.deepcopy(artifacts))
    assert rep.celle == 0 and rep.totale_modifiche() == 0 and rep.log == []


def test_stato_aggiornato(loaded, artifacts):
    wb = XlsxBackend(loaded).wb["STATO"]
    assert wb["B2"].value == "2026-12-22 04:00"
    assert wb["B3"].value.startswith("OK")
    assert wb["B4"].value == 43 and wb["B5"].value == 86 and wb["B6"].value == 413
    assert wb["B8"].value == 13


def test_formule_intatte(loaded):
    ws = XlsxBackend(loaded).wb
    for sheet, cell in (("CONFRONTO", "A2"), ("ENTE_PAESE", "B2"), ("ENTI", "S2"), ("COSTI", "X2")):
        assert str(ws[sheet][cell].value).startswith("="), (sheet, cell)


def test_cambio_stato_coppia(loaded, artifacts):
    a = copy.deepcopy(artifacts)
    r = next(x for x in a["ente_paese"]["relations"] if x["marker"] == "A")
    key = (r["entity_id"], r["country_id"])
    r["marker"], r["stato"] = "S", "SOSPESO"
    before = rows(loaded, "ENTE_PAESE")
    rep = run(loaded, a)
    after = rows(loaded, "ENTE_PAESE")
    assert rep.modificate["ENTE_PAESE"] == 1 and rep.totale_modifiche() == 1
    changed = [(b, c) for b, c in zip(before, after) if b != c]
    assert len(changed) == 1
    b, c = changed[0]
    assert b["oper"] == "OPERATIVO" and c["oper"] == "SOSPESO" and c["stato_cai"] == "SOSPESO"
    log = [r for r in rows(loaded, "MODIFICHE", foglio="ENTE_PAESE") if r["campo"] != "(nuove righe)"]
    assert len(log) == 1 and "SOSPESO" in log[0]["new"] and log[0]["orig"] == "PARSER CAI"


def test_revisione_manuale_preservata(loaded, artifacts):
    """Se riconfermi a mano una riga DA VERIFICARE, l'aggiornamento successivo non la rimette in dubbio."""
    be = XlsxBackend(loaded)
    ws = be.wb["ENTE_PAESE"]
    ci = {c["k"]: i + 1 for i, c in enumerate(SHEETS["ENTE_PAESE"]["cols"])}
    target = next(r for r in range(2, 500) if ws.cell(r, ci["stato"]).value == "DA VERIFICARE")
    ws.cell(target, ci["stato"]).value = "UFFICIALE CAI"
    ws.cell(target, ci["note"]).value = "Verificato con l'ente il 2026-12-01"
    be.save(loaded)
    rep = run(loaded, copy.deepcopy(artifacts))
    assert rep.celle == 0
    ws = XlsxBackend(loaded).wb["ENTE_PAESE"]
    assert ws.cell(target, ci["stato"]).value == "UFFICIALE CAI"
    assert ws.cell(target, ci["note"]).value == "Verificato con l'ente il 2026-12-01"


def test_coppia_sparita_diventa_storica(loaded, artifacts):
    a = copy.deepcopy(artifacts)
    from collections import Counter
    rel = a["ente_paese"]["relations"]
    cnt = Counter((r["entity_id"], r["country_id"]) for r in rel)
    rel.remove(next(r for r in rel if cnt[(r["entity_id"], r["country_id"])] == 1))
    rep = run(loaded, a)
    assert rep.sparite["ENTE_PAESE"] == 1
    assert len(rows(loaded, "ENTE_PAESE")) == 413          # nessuna riga cancellata
    st = rows(loaded, "ENTE_PAESE", rapp="STORICO")
    assert len(st) == 1 and st[0]["stato"] == "DA VERIFICARE" and "non più presente" in st[0]["note"].lower()
    # e se ricompare, torna normale
    run(loaded, copy.deepcopy(artifacts))
    assert rows(loaded, "ENTE_PAESE", rapp="STORICO") == []


def test_nuovo_ente_con_nuovo_paese(loaded, artifacts):
    a = copy.deepcopy(artifacts)
    e = copy.deepcopy(a["enti"]["entities"][0]); e["entity_id"] = "CAI-E-NUOVO"; e["nome_canonico"] = "NUOVO ENTE DI PROVA ETS"
    c = copy.deepcopy(a["paesi"]["countries"][0]); c["country_id"] = "CAI-P-ZZ"; c["nome_canonico"] = "Paese Nuovo"
    r = copy.deepcopy(a["ente_paese"]["relations"][0]); r.update(entity_id="CAI-E-NUOVO", country_id="CAI-P-ZZ", relation_id="CAI-R-NUOVA")
    a["enti"]["entities"].append(e); a["paesi"]["countries"].append(c); a["ente_paese"]["relations"].append(r)
    rep = run(loaded, a)
    assert rep.nuove["ENTI"] == 1 and rep.nuove["PAESI"] == 1 and rep.nuove["ENTE_PAESE"] == 1
    assert rows(loaded, "ENTI")[-1]["id"] == "ENT-044" and rows(loaded, "PAESI")[-1]["id"] == "PAE-087"
    nuova = rows(loaded, "ENTE_PAESE")[-1]
    assert nuova["e"] == "ENT-044" and nuova["p"] == "PAE-087"


def test_ente_sparito_non_cancellato(loaded, artifacts):
    a = copy.deepcopy(artifacts)
    gone = a["enti"]["entities"].pop(0)["entity_id"]
    a["ente_paese"]["relations"] = [x for x in a["ente_paese"]["relations"] if x["entity_id"] != gone]
    a["statistiche"]["records"] = [x for x in a["statistiche"]["records"] if x["entity_id"] != gone]
    rep = run(loaded, a)
    assert rep.sparite["ENTI"] == 1
    assert len(rows(loaded, "ENTI")) == 43
    assert len(rows(loaded, "ENTI", stato_albo="CANCELLATO")) == 1
    assert rep.sparite["ENTE_PAESE"] >= 1


def test_statistica_modificata(loaded, artifacts):
    a = copy.deepcopy(artifacts)
    rec = next(r for r in a["statistiche"]["records"] if r["country_id"] and (r["consensus"]["values"] or {}))
    pend_id = next(m["metric_id"] for m in a["statistiche"]["metric_columns"] if m["kind"] == "PROCEDURE_PENDENTI")
    rec["consensus"]["values"][pend_id] += 7
    rep = run(loaded, a)
    assert rep.modificate["STATISTICHE"] == 1 and rep.totale_modifiche() == 1


def test_intestazioni_nuovo_periodo(loaded, artifacts):
    a = copy.deepcopy(artifacts)
    for m in a["statistiche"]["metric_columns"]:
        if m["kind"] == "ADOZIONI" and m["period_end"] == "2026-06-30":
            m["period_end"] = "2026-09-30"
    run(loaded, a)
    hdr = XlsxBackend(loaded).wb["STATISTICHE"]
    ci = {c["k"]: i + 1 for i, c in enumerate(SHEETS["STATISTICHE"]["cols"])}
    assert "30/09/2026" in hdr.cell(1, ci["a_corr"]).value
    assert hdr.cell(1, ci["a_ult"]).value == "Adozioni 2025"


def test_coppia_assente_dalle_statistiche_non_lascia_valori_vecchi(loaded, artifacts):
    a = copy.deepcopy(artifacts)
    victim = next(r for r in a["statistiche"]["records"] if r["country_id"])
    a["statistiche"]["records"].remove(victim)
    rep = run(loaded, a)
    assert rep.sparite["STATISTICHE"] == 1
    assert len(rows(loaded, "STATISTICHE")) == 212
    cleared = [r for r in rows(loaded, "STATISTICHE") if "Nessun dato" in str(r["note"])]
    assert len(cleared) == 1 and all(cleared[0][k] in ("", None) for k in ("pend", "a_corr", "a_ult", "a_prec"))


def test_fonte_modificata_registrata(loaded, artifacts):
    a = copy.deepcopy(artifacts)
    a["fonti"]["sources"][0]["raw_content"] += "\n### NUOVO"
    rep = run(loaded, a)
    assert rep.modificate["FONTI"] == 1
    f = [r for r in rows(loaded, "FONTI") if r["tipo"] == "CAI ALBO"][0]
    assert f["mod"] not in ("", None)


def test_stop_se_dati_troncati(loaded, artifacts):
    a = copy.deepcopy(artifacts)
    a["enti"]["entities"] = a["enti"]["entities"][:20]
    with pytest.raises(SyncAbort):
        run(loaded, a)
    a = copy.deepcopy(artifacts)
    a["ente_paese"]["relations"] = a["ente_paese"]["relations"][:100]
    with pytest.raises(SyncAbort):
        run(loaded, a)


def test_stop_se_validazione_non_ok(loaded, artifacts):
    a = copy.deepcopy(artifacts)
    a["validazione"]["status"] = "ERRORE"
    with pytest.raises(SyncAbort):
        run(loaded, a)


def test_dry_run_non_scrive(loaded, artifacts):
    a = copy.deepcopy(artifacts)
    a["ente_paese"]["relations"].pop(3)
    be = XlsxBackend(loaded)
    rep = sync(a, be, NOW, dry_run=True)
    assert rep.sparite["ENTE_PAESE"] == 1
    assert rows(loaded, "ENTE_PAESE", rapp="STORICO") == []


def test_non_svuota_celle_piene(loaded, artifacts):
    """Se l'Albo non riporta più un contatto, il valore già nel foglio resta."""
    a = copy.deepcopy(artifacts)
    for s in a["enti"]["entities"][0]["source_records"]:
        s["sede_raw"] = ""
    before = rows(loaded, "ENTI")[0]
    run(loaded, a)
    after = rows(loaded, "ENTI")[0]
    assert after["email"] == before["email"] and after["sede_legale"] == before["sede_legale"]
