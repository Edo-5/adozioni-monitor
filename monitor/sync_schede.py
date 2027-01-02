"""Livello 2: scrive nel foglio i dati delle schede Paese CAI.

Regole (come nel livello 1):
  - fail-closed: se le pagine non si leggono o sono troppo diverse dal previsto, non si scrive nulla;
  - nessuna interpretazione: i testi sono riportati com'e', per sezione;
  - mai svuotare una cella piena con un valore vuoto (unica eccezione: eta' media e attesa media,
    che la CAI puo' togliere e che non devono restare "vecchie" sotto un'intestazione nuova);
  - nomi non riconosciuti (Paesi, enti) segnalati nel riepilogo, mai indovinati;
  - ogni modifica nel registro MODIFICHE.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter

from .backends import to_serial
from .schede import (CONTINENTI, LISTA, STAT_INDEX, fetch_html, norm_ente, parse_info, parse_lista,
                     parse_stats, parse_stats_index, risolvi_paese)
from .schema import STATO_SHEET
from .schema import SHEETS
from .sync import View, SyncAbort, _append_note, _compact_log, _next_id, MAX_LOG_LINES

ORIGINE = "PARSER CAI"
SOGLIA_ERRORI = 0.30
FRASE_DA_ACQUISIRE = "Scheda Paese CAI da acquisire (requisiti, età, minori)."
NOTA_RIGA_SOLO_SCHEDA = "Dati dalla scheda statistica del Paese CAI (coppia assente nel PDF statistico)."
CAMPI_TESTO = (("aja", "aja"), ("stato_cai", "stato_cai"), ("req", "req"), ("minori", "eta_min"),
               ("procedura", "procedura"), ("post_ad", "post_ad"), ("autorita", "autorita"),
               ("sn", "sn"), ("altro", "altro"), ("pdf", "pdf"))


class SchedeAbort(SyncAbort):
    pass


def _compatta_fonti(entries, now, soglia=10):
    """Se molte schede risultano cambiate insieme (es. lettore aggiornato) le riassume in una riga."""
    hash_ = [e for e in entries if e[4] == "FONTI" and e[5] == "hash"]
    if len(hash_) <= soglia:
        return entries
    out = [e for e in entries if not (e[4] == "FONTI" and e[5] == "hash")]
    out.append((now, "", "", "", "FONTI", "(schede Paese cambiate)", "", str(len(hash_)), ORIGINE, "",
                f"{len(hash_)} schede Paese con testo diverso dal controllo precedente: "
                "di solito un aggiornamento del lettore o una revisione generale del sito CAI."))
    return out


def _tronca(s, n=200):
    s = (s or "").replace("\n", " ")
    return s if len(s) <= n else s[:n] + "…"


def _estratto(vecchio, nuovo, contesto=60, massimo=220):
    """Mostra nel registro la parte che e' davvero cambiata, con un po' di contesto."""
    a, b = (vecchio or "").replace("\n", " "), (nuovo or "").replace("\n", " ")
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    j = 0
    while j < min(len(a), len(b)) - i and a[len(a) - 1 - j] == b[len(b) - 1 - j]:
        j += 1
    def taglia(s):
        x = s[max(0, i - contesto): len(s) - j + contesto]
        x = ("…" if i - contesto > 0 else "") + x + ("…" if j - contesto > 0 else "")
        return x if len(x) <= massimo else x[:massimo] + "…"
    return taglia(a), taglia(b)


# ------------------------------------------------------------------ raccolta
def collect(fetch, lex) -> dict:
    """Scarica e interpreta le schede. `fetch(url) -> html | None`."""
    diag = dict(elencati=0, non_riconosciuti=[], info_ok=0, info_errori=[], stats_trovate=0, stats_ok=0,
                stats_errori=[], stats_non_riconosciute=[], titoli=Counter(), non_mappate=Counter())
    info = {}
    for cont, slug in CONTINENTI:
        html = fetch(LISTA.format(slug=slug))
        if html is None:
            continue
        for e in parse_lista(html, slug):
            diag["elencati"] += 1
            cid = risolvi_paese(e["nome"], lex)
            if cid is None:
                diag["non_riconosciuti"].append(e["nome"])
                continue
            try:
                page = fetch(e["url"])
                if page is None:
                    raise ValueError("pagina non trovata (404)")
                d = parse_info(page)
            except Exception as exc:
                diag["info_errori"].append(f"{e['nome']}: {exc}")
                continue
            d["url"], d["nome_cai"], d["continente"] = e["url"], e["nome"], cont
            info[cid] = d
            diag["info_ok"] += 1
            diag["titoli"].update(d["titoli"])
            diag["non_mappate"].update(d["non_mappate"])
    if diag["elencati"] == 0:
        raise SchedeAbort("Elenco delle schede Paese vuoto: la struttura del sito CAI potrebbe essere cambiata.")
    tentati = diag["info_ok"] + len(diag["info_errori"])
    if tentati and len(diag["info_errori"]) / tentati > SOGLIA_ERRORI:
        raise SchedeAbort(f"Troppe schede Paese illeggibili ({len(diag['info_errori'])} su {tentati}): nessuna scrittura.")

    # schede statistiche: si usano i collegamenti trovati nelle pagine (se ci sono)
    urls = [d["stats_url"] for d in info.values() if d.get("stats_url")]
    for cont, _ in CONTINENTI:
        html = fetch(STAT_INDEX.format(cont=cont))
        if html:
            urls += parse_stats_index(html)
    urls = list(dict.fromkeys(urls))
    diag["stats_trovate"] = len(urls)
    stats = {}
    for u in urls:
        try:
            page = fetch(u)
            if page is None:
                raise ValueError("pagina non trovata (404)")
            s = parse_stats(page)
        except Exception as exc:
            diag["stats_errori"].append(f"{u}: {exc}")
            continue
        cid = risolvi_paese(s["paese"], lex)
        if cid is None:
            diag["stats_non_riconosciute"].append(s["paese"])
            continue
        s["url"] = u
        stats[cid] = s
        diag["stats_ok"] += 1
    return dict(info=info, stats=stats, diag=diag)


# ------------------------------------------------------------------ scrittura
def sync_schede(data: dict, backend, now: dt.datetime, dry_run: bool = False) -> dict:
    today = now.date()
    info, stats, diag = data["info"], data["stats"], data["diag"]
    V = {n: View(n, backend.read(n)) for n in ("PAESI", "ENTI", "STATISTICHE", "FONTI", "MODIFICHE")}
    paesi, enti, st, fonti, mod = (V[n] for n in ("PAESI", "ENTI", "STATISTICHE", "FONTI", "MODIFICHE"))
    log, rep = [], dict(paesi_aggiornati=0, testi_cambiati=0, stat_aggiornate=0, stat_nuove=0, righe_vuote_rimosse=0,
                        paesi_senza_scheda=[],
                        non_nel_foglio=[], enti_non_riconosciuti=[], fonti_nuove=0, fonti_cambiate=0)

    def registra(sheet, e_id, p_id, campo, old, new, nota=""):
        o, n = _estratto(str(old or ""), str(new or ""))
        log.append((now, "", e_id, p_id, sheet, campo, o, n, ORIGINE, "", nota))

    # ---- PAESI
    p_by = {paesi.get(r, "id_cai"): r for r in paesi.data_rows("id_cai")}
    pid = {c: paesi.get(r, "id") for c, r in p_by.items()}
    f_by = {fonti.get(r, "url"): r for r in fonti.data_rows("url")}
    for cid, d in info.items():
        row = p_by.get(cid)
        if row is None:
            rep["non_nel_foglio"].append(d["nome_cai"])
            continue
        cambiato = False
        for src, key in CAMPI_TESTO:
            nuovo = d.get(src, "")
            if nuovo == "":
                continue
            vecchio = paesi.get(row, key)
            if paesi.set(row, key, nuovo):
                cambiato = True
                if vecchio not in ("", None):
                    rep["testi_cambiati"] += 1
                    registra("PAESI", "", pid[cid], key, vecchio, nuovo, "Testo della scheda CAI cambiato")
        paesi.set(row, "fonte_cai", d["url"])
        paesi.set(row, "ultimo", today)
        note = paesi.get(row, "note")
        if FRASE_DA_ACQUISIRE in str(note):
            paesi.set(row, "note", str(note).replace(FRASE_DA_ACQUISIRE, "").strip())
        # fonte monitorata (impronta del testo)
        frow = f_by.get(d["url"])
        if frow is None:
            frow = fonti.free_row("id")
            fid = _next_id("FNT-", [fonti.get(r, "id") for r in fonti.data_rows("id")], 4)
            for k, v in (("id", fid), ("tipo", "CAI SCHEDA PAESE"), ("url", d["url"]), ("fmt", "HTML"),
                         ("met", "PARSER CAI"), ("freq", "SETTIMANALE"), ("att", "SI"), ("hash", d["hash"]),
                         ("ultimo", today), ("stato", "OK"), ("p", pid[cid])):
                fonti.set(frow, k, v)
            f_by[d["url"]] = frow
            rep["fonti_nuove"] += 1
        else:
            old = fonti.get(frow, "hash")
            if old and old != d["hash"]:
                fonti.set(frow, "hash", d["hash"]); fonti.set(frow, "mod", today)
                paesi.set(row, "mod", today)
                rep["fonti_cambiate"] += 1
                registra("FONTI", "", pid[cid], "hash", str(old)[:12], d["hash"][:12],
                         f"Scheda Paese cambiata: {d['url']}")
            elif not old:
                fonti.set(frow, "hash", d["hash"])
            fonti.set(frow, "ultimo", today); fonti.set(frow, "att", "SI"); fonti.set(frow, "stato", "OK")
        rep["paesi_aggiornati"] += cambiato
    rep["paesi_senza_scheda"] = sorted(paesi.get(r, "paese") for c, r in p_by.items() if c not in info)

    paesi.set_header("sn", "Minori con bisogni speciali (testo CAI)")

    # ---- STATISTICHE: età media e attesa media per ente x Paese
    nome_to_ente = {norm_ente(enti.get(r, "nome")): enti.get(r, "id") for r in enti.data_rows("id")}
    st_by = {(st.get(r, "e"), st.get(r, "p")): r for r in st.data_rows("e")}
    anni_eta, anni_att = Counter(), Counter()
    for cid, s in stats.items():
        p_id = pid.get(cid)
        if p_id is None:
            continue
        for e in s["enti"]:
            e_id = nome_to_ente.get(norm_ente(e["nome"]))
            if e_id is None:
                rep["enti_non_riconosciuti"].append(f"{s['paese']}: {e['nome']}")
                continue
            anni_eta[e["eta_anno"]] += 1
            anni_att[e["attesa_anno"]] += 1
            row = st_by.get((e_id, p_id))
            if row is None and e["eta"] is None and e["attesa"] is None:
                continue          # niente da scrivere: non si creano righe vuote
            if row is None:
                row = st.free_row("e")
                st.set(row, "e", e_id); st.set(row, "p", p_id)
                st.set(row, "fonte", s["url"]); st.set(row, "stato", "UFFICIALE CAI")
                st.set(row, "note", "Dati dalla scheda statistica del Paese CAI (coppia assente nel PDF statistico).")
                st.set(row, "ultimo", today)
                st_by[(e_id, p_id)] = row
                rep["stat_nuove"] += 1
                registra("STATISTICHE", e_id, p_id, "(nuova riga)", "", "da scheda Paese")
            cambiato = False
            for k, v in (("eta", e["eta"]), ("attesa", e["attesa"])):
                vecchio = st.get(row, k)
                if st.set(row, k, "" if v is None else v):
                    cambiato = True
                    registra("STATISTICHE", e_id, p_id, k, vecchio, v, "Scheda statistica del Paese CAI")
            rep["stat_aggiornate"] += cambiato
    # righe create da una versione precedente senza alcun dato: si ripuliscono
    chiavi = [c["k"] for c in SHEETS["STATISTICHE"]["cols"] if c["kind"] == "in"]
    valori = ("pend", "a_corr", "a_ult", "a_prec", "eta", "attesa")
    for r in st.data_rows("e"):
        if str(st.get(r, "note")).startswith(NOTA_RIGA_SOLO_SCHEDA) and all(st.get(r, k) in ("", None) for k in valori):
            for k in chiavi:
                st.set(r, k, "")
            rep["righe_vuote_rimosse"] += 1
    if rep["righe_vuote_rimosse"]:
        registra("STATISTICHE", "", "", "(righe vuote rimosse)", "", str(rep["righe_vuote_rimosse"]),
                 "Righe senza alcun dato create da una versione precedente")
    if anni_eta:
        st.set_header("eta", f"Età media minore (anni, procedure {anni_eta.most_common(1)[0][0]})")
    if anni_att:
        st.set_header("attesa", f"Attesa media (mesi, procedure {anni_att.most_common(1)[0][0]})")

    # ---- registro
    lines = _compatta_fonti(_compact_log(log, now), now)
    if len(lines) > MAX_LOG_LINES:
        extra = len(lines) - MAX_LOG_LINES
        lines = lines[:MAX_LOG_LINES] + [(now, "", "", "", "(riepilogo)", "", "", "", ORIGINE, "",
                                          f"Altre {extra} modifiche non elencate.")]
    keys = ["ts", "f", "e", "p", "foglio", "campo", "old", "new", "orig", "vrf", "note"]
    for ln in lines:
        row = mod.free_row("ts")
        for k, v in zip(keys, ln):
            if k == "ts" or v != "":
                mod.set(row, k, v)

    updates = []
    for name, v in V.items():
        updates += [(name, r, c, val) for (r, c), val in v.updates.items()]
    n_celle = len(updates)
    updates.append((STATO_SHEET, 10, 2, now.strftime("%Y-%m-%d %H:%M")))
    if not dry_run:
        backend.write(updates)
    return dict(
        celle_scritte=n_celle, **rep,
        paesi_elencati=diag["elencati"], paesi_letti=diag["info_ok"],
        paesi_non_riconosciuti=diag["non_riconosciuti"], paesi_errori=diag["info_errori"],
        schede_statistiche_trovate=diag["stats_trovate"], schede_statistiche_lette=diag["stats_ok"],
        schede_statistiche_errori=diag["stats_errori"], schede_statistiche_paese_non_riconosciuto=diag["stats_non_riconosciute"],
        sezioni_non_classificate=dict(diag["non_mappate"]), titoli_sezione=dict(diag["titoli"]),
    )


def run_schede(backend, now: dt.datetime, dry_run: bool = False, fetch=None) -> dict:
    from pipeline.cai_country_lexicon import build_country_lexicon
    data = collect(fetch or fetch_html, build_country_lexicon())
    return sync_schede(data, backend, now, dry_run=dry_run)
