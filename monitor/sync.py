"""Confronta i dati CAI "live" con il foglio e scrive solo le differenze.

Principi (pensati per non fare danni):
  1. FAIL-CLOSED: se i dati CAI non sono validi o sembrano troncati, non si scrive nulla.
  2. Si scrivono solo le colonne di competenza della CAI. Formule e colonne manuali non si toccano.
  3. Mai cancellare: una riga sparita dall'Albo viene marcata (STORICO / CANCELLATO), non rimossa.
  4. Non si svuota una cella piena con un valore vuoto (tranne i casi esplicitati sotto).
  5. Se il dato CAI di una coppia non cambia, la tua revisione manuale (stato, note) resta com'è.
  6. Ogni modifica finisce nel foglio MODIFICHE.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
from dataclasses import dataclass, field

from .backends import to_serial
from .schema import SHEETS, STATO_LABELS, STATO_SHEET, col_index, col_type
from .transform import build_desired

ORIGINE = "PARSER CAI"
SHRINK_LIMIT = 0.7          # se i dati live sono < 70% di quelli nel foglio: stop
MAX_LOG_LINES = 300


class SyncAbort(Exception):
    pass


def _norm(kind, v):
    if v is None or v == "":
        return None if kind != "text" else ""
    if kind == "date":
        if isinstance(v, str):
            try:
                return to_serial(dt.date.fromisoformat(v[:10]))
            except ValueError:
                return v
        return to_serial(v)
    if kind == "number":
        try:
            f = float(v)
            return int(f) if f == int(f) else f
        except (TypeError, ValueError):
            return v
    if isinstance(v, float) and v == int(v):
        v = int(v)
    return str(v).strip()


def _append_note(old: str, text: str) -> str:
    if not text or text in (old or ""):
        return old or ""
    return f"{old} | {text}" if old else text


class View:
    """Una scheda in memoria, con coda di aggiornamenti."""

    def __init__(self, sheet, grid):
        self.sheet = sheet
        self.ncols = len(SHEETS[sheet]["cols"])
        self.maxrow = SHEETS[sheet]["maxrow"]
        self.header = (list(grid[0]) if grid else [])
        self.rows = [list(r) + [""] * (self.ncols - len(r)) for r in grid[1:]]
        self.updates: dict[tuple[int, int], object] = {}

    def get(self, row, key):
        i = row - 2
        c = col_index(self.sheet, key) - 1
        if i < 0 or i >= len(self.rows):
            return ""
        return self.rows[i][c] if c < len(self.rows[i]) else ""

    def set(self, row, key, value) -> bool:
        kind = col_type(self.sheet, key)
        new = _norm(kind, value)
        old = _norm(kind, self.get(row, key))
        if new == old or (new in (None, "") and old in (None, "")):
            return False
        i, c = row - 2, col_index(self.sheet, key) - 1
        while len(self.rows) <= i:
            self.rows.append([""] * self.ncols)
        stored = "" if new is None else new
        self.rows[i][c] = stored
        self.updates[(row, c + 1)] = stored
        return True

    def set_header(self, key, text) -> bool:
        c = col_index(self.sheet, key)
        old = self.header[c - 1] if c - 1 < len(self.header) else ""
        if str(old) == text:
            return False
        while len(self.header) < c:
            self.header.append("")
        self.header[c - 1] = text
        self.updates[(1, c)] = text
        return True

    def data_rows(self, key):
        """Indici di riga (1-based) con `key` valorizzato."""
        c = col_index(self.sheet, key) - 1
        return [i + 2 for i, r in enumerate(self.rows) if c < len(r) and r[c] not in ("", None)]

    def free_row(self, key):
        c = col_index(self.sheet, key) - 1
        i = 0
        while i < len(self.rows) and self.rows[i][c] not in ("", None):
            i += 1
        row = i + 2
        if row > self.maxrow:
            raise SyncAbort(f"Foglio {self.sheet} pieno (max {self.maxrow - 1} righe): estendere formule e intervalli.")
        return row

    def count(self, key, value):
        c = col_index(self.sheet, key) - 1
        return sum(1 for r in self.rows if c < len(r) and r[c] == value)


@dataclass
class Report:
    nuove: dict = field(default_factory=lambda: {"ENTI": 0, "PAESI": 0, "ENTE_PAESE": 0, "STATISTICHE": 0, "FONTI": 0})
    modificate: dict = field(default_factory=lambda: {"ENTI": 0, "PAESI": 0, "ENTE_PAESE": 0, "STATISTICHE": 0, "FONTI": 0})
    sparite: dict = field(default_factory=lambda: {"ENTI": 0, "PAESI": 0, "ENTE_PAESE": 0, "STATISTICHE": 0})
    rinominati: int = 0
    celle: int = 0
    log: list = field(default_factory=list)
    da_verificare: int = 0
    aborted: str = ""

    def totale_modifiche(self):
        return sum(self.nuove.values()) + sum(self.modificate.values()) + sum(self.sparite.values()) + self.rinominati

    def as_dict(self):
        return dict(nuove=self.nuove, modificate=self.modificate, sparite=self.sparite, rinominati=self.rinominati,
                    celle_scritte=self.celle, righe_da_verificare=self.da_verificare,
                    righe_log=len(self.log), abort=self.aborted)


def _compact_log(entries, now, soglia=10):
    """Se un foglio ha molte 'nuove righe' (es. prima carica) le riassume in una sola riga."""
    from collections import Counter
    n = Counter(e[4] for e in entries if e[5] == "(nuova riga)")
    out, done = [], set()
    for e in entries:
        if e[5] == "(nuova riga)" and n[e[4]] > soglia:
            if e[4] not in done:
                done.add(e[4])
                out.append((now, "", "", "", e[4], "(nuove righe)", "", str(n[e[4]]), ORIGINE, "",
                            f"{n[e[4]]} nuove righe aggiunte."))
            continue
        out.append(e)
    return out


_STOP = {"associazione", "onlus", "odv", "ets", "aps", "ente", "ong", "ngo", "fondazione", "di", "della", "del",
         "dei", "delle", "e", "il", "la", "le", "lo", "per", "a", "ai", "in", "con", "sostegno"}


def _name_tokens(name: str) -> frozenset:
    s = unicodedata.normalize("NFKD", (name or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return frozenset(w for w in re.findall(r"[a-z0-9]+", s) if w not in _STOP)


def _detect_renames(missing: dict, new: dict, old_countries: dict, new_countries: dict) -> dict:
    """Riconosce gli enti rinominati (tipico: cambio di forma giuridica Onlus -> ETS/APS/ODV).

    L'ID CAI deriva dal nome, quindi un ente rinominato apparirebbe come "uno sparito + uno nuovo".
    Si considera lo stesso ente solo se: nome quasi identico (parole significative) E
    almeno meta' dei Paesi in comune E la corrispondenza e' univoca nei due sensi.
    `missing`/`new` = {id_cai: nome}; i due dizionari *_countries = {id_cai: set(id Paese CAI)}.
    """
    cand = {}
    for o, oname in missing.items():
        to = _name_tokens(oname)
        for n, nname in new.items():
            tn = _name_tokens(nname)
            if not to or not tn:
                continue
            sim = len(to & tn) / len(to | tn)
            if sim < 0.75:
                continue
            a, b = old_countries.get(o, set()), new_countries.get(n, set())
            if a and b:
                if len(a & b) / min(len(a), len(b)) < 0.5:
                    continue
            elif sim < 1.0:
                continue
            cand.setdefault(o, []).append(n)
    out = {}
    for o, ns in cand.items():
        if len(ns) != 1:
            continue
        n = ns[0]
        if sum(1 for x in cand.values() if n in x) == 1:
            out[o] = n
    return out


def _next_id(prefix, ids, width):
    n = 0
    for i in ids:
        s = str(i)
        if s.startswith(prefix):
            try:
                n = max(n, int(s[len(prefix):]))
            except ValueError:
                pass
    return f"{prefix}{n + 1:0{width}d}"


def sync(artifacts: dict, backend, now: dt.datetime, dry_run: bool = False) -> Report:
    rep = Report()
    today = now.date()
    today_s = to_serial(today)

    # ---------- 0. controlli di sicurezza sui dati live
    val = artifacts.get("validazione") or {}
    if val.get("status") != "OK":
        raise SyncAbort(f"Validazione CAI non OK (status={val.get('status')!r}): nessuna scrittura.")
    D = build_desired(artifacts)
    if not D["enti"] or not D["ente_paese"]:
        raise SyncAbort("Dati CAI vuoti: nessuna scrittura.")

    V = {n: View(n, backend.read(n)) for n in ("ENTI", "PAESI", "ENTE_PAESE", "STATISTICHE", "FONTI", "MODIFICHE")}
    enti, paesi, ep, st, fonti, mod = (V[n] for n in ("ENTI", "PAESI", "ENTE_PAESE", "STATISTICHE", "FONTI", "MODIFICHE"))

    ex_enti = len([r for r in enti.data_rows("id_cai")])
    ex_ep = len([r for r in ep.data_rows("e") if ep.get(r, "rapp") != "STORICO"])
    if ex_enti >= 10 and len(D["enti"]) < SHRINK_LIMIT * ex_enti:
        raise SyncAbort(f"Enti live ({len(D['enti'])}) molto meno di quelli nel foglio ({ex_enti}): sospetto errore di lettura.")
    if ex_ep >= 50 and len(D["ente_paese"]) < SHRINK_LIMIT * ex_ep:
        raise SyncAbort(f"Coppie live ({len(D['ente_paese'])}) molto meno di quelle nel foglio ({ex_ep}): sospetto errore di lettura.")

    def log(sheet, e_id, p_id, campo, old, new, nota=""):
        rep.log.append((now, "", e_id, p_id, sheet, campo, "" if old is None else str(old),
                        "" if new is None else str(new), ORIGINE, "", nota))

    # ---------- 1. ENTI
    by_cai = {enti.get(r, "id_cai"): r for r in enti.data_rows("id_cai")}
    ente_id = {c: enti.get(r, "id") for c, r in by_cai.items()}
    # enti rinominati nell'Albo: stesso ente, nuovo ID CAI -> si aggiorna la riga esistente
    pid_cai = {paesi.get(r, "id"): paesi.get(r, "id_cai") for r in paesi.data_rows("id")}
    eid_cai = {v: k for k, v in ente_id.items()}
    old_countries = {}
    for r in ep.data_rows("e"):
        c = eid_cai.get(ep.get(r, "e"))
        if c:
            old_countries.setdefault(c, set()).add(pid_cai.get(ep.get(r, "p")))
    new_countries = {}
    for (e, p) in D["ente_paese"]:
        new_countries.setdefault(e, set()).add(p)
    missing = {c: enti.get(r, "nome") for c, r in by_cai.items()
               if c not in D["enti"] and enti.get(r, "stato_albo") != "CANCELLATO"}
    newly = {c: d["nome"] for c, d in D["enti"].items() if c not in by_cai}
    for old, newc in _detect_renames(missing, newly, old_countries, new_countries).items():
        row = by_cai.pop(old)
        by_cai[newc] = row
        ente_id[newc] = ente_id.pop(old)
        old_name = enti.get(row, "nome")
        enti.set(row, "id_cai", newc)
        enti.set(row, "note", _append_note(enti.get(row, "note"),
                                           f"Rinominato nell'Albo CAI il {today} (prima: {old_name})."))
        rep.rinominati += 1
        log("ENTI", ente_id[newc], "", "(ridenominato)", old_name, D["enti"][newc]["nome"],
            "Stesso ente con nome diverso nell'Albo (es. cambio di forma giuridica)")
    OWNED = ("nome", "sito", "sede_legale", "aree", "email", "tel", "fonte_cai")
    for cid, d in D["enti"].items():
        row = by_cai.get(cid)
        if row is None:
            row = enti.free_row("id")
            eid = _next_id("ENT-", [enti.get(r, "id") for r in enti.data_rows("id")], 3)
            enti.set(row, "id", eid); enti.set(row, "id_cai", cid)
            for k in OWNED:
                enti.set(row, k, d[k])
            enti.set(row, "stato_albo", "ATTIVO"); enti.set(row, "stato", "UFFICIALE CAI")
            note = "" if (d["sede_legale"] and d["email"] and d["sito"]) else \
                "Contatti incompleti o non leggibili nell'Albo CAI: da integrare dal sito dell'ente."
            enti.set(row, "note", note)
            enti.set(row, "ultimo", today)
            by_cai[cid] = row; ente_id[cid] = eid
            rep.nuove["ENTI"] += 1
            log("ENTI", eid, "", "(nuova riga)", "", d["nome"])
            continue
        eid = ente_id[cid]; changed = False
        for k in OWNED:
            if d[k] == "":
                continue
            old = enti.get(row, k)
            if enti.set(row, k, d[k]):
                changed = True
                log("ENTI", eid, "", k, old, d[k])
        if enti.get(row, "stato_albo") == "CANCELLATO":
            enti.set(row, "stato_albo", "ATTIVO"); changed = True
            log("ENTI", eid, "", "stato_albo", "CANCELLATO", "ATTIVO", "Ente tornato nell'Albo")
        enti.set(row, "ultimo", today)
        rep.modificate["ENTI"] += changed
    for cid, row in by_cai.items():
        if cid not in D["enti"] and enti.get(row, "stato_albo") != "CANCELLATO":
            eid = enti.get(row, "id")
            enti.set(row, "stato_albo", "CANCELLATO")
            enti.set(row, "note", _append_note(enti.get(row, "note"), f"Non più presente nell'Albo CAI al {today}."))
            rep.sparite["ENTI"] += 1
            log("ENTI", eid, "", "stato_albo", "ATTIVO", "CANCELLATO", "Ente non più nell'Albo")

    # ---------- 2. PAESI
    p_by_cai = {paesi.get(r, "id_cai"): r for r in paesi.data_rows("id_cai")}
    paese_id = {c: paesi.get(r, "id") for c, r in p_by_cai.items()}
    for cid, d in D["paesi"].items():
        row = p_by_cai.get(cid)
        if row is None:
            row = paesi.free_row("id")
            pid = _next_id("PAE-", [paesi.get(r, "id") for r in paesi.data_rows("id")], 3)
            paesi.set(row, "id", pid); paesi.set(row, "id_cai", cid)
            paesi.set(row, "paese", d["paese"]); paesi.set(row, "cont", d["cont"])
            note = ("Presente solo nelle statistiche CAI (non nel registro Albo). " if d["extra"] else "") + \
                   "Scheda Paese CAI da acquisire (requisiti, età, minori)."
            paesi.set(row, "note", note); paesi.set(row, "stato", "UFFICIALE CAI"); paesi.set(row, "ultimo", today)
            p_by_cai[cid] = row; paese_id[cid] = pid
            rep.nuove["PAESI"] += 1
            log("PAESI", "", pid, "(nuova riga)", "", d["paese"])
            continue
        pid = paese_id[cid]; changed = False
        for k in ("paese", "cont"):
            if d[k] == "":
                continue
            old = paesi.get(row, k)
            if paesi.set(row, k, d[k]):
                changed = True; log("PAESI", "", pid, k, old, d[k])
        paesi.set(row, "ultimo", today)
        rep.modificate["PAESI"] += changed
    for cid, row in p_by_cai.items():
        if cid not in D["paesi"]:
            msg = f"Non più presente nell'Albo CAI al {today}."
            if msg not in paesi.get(row, "note"):
                paesi.set(row, "note", _append_note(paesi.get(row, "note"), msg))
                rep.sparite["PAESI"] += 1
                log("PAESI", "", paese_id[cid], "note", "", msg)

    # ---------- 3. ENTE_PAESE
    id_to_e = {v: k for k, v in ente_id.items()}
    id_to_p = {v: k for k, v in paese_id.items()}
    ep_by = {}
    for r in ep.data_rows("e"):
        k = (id_to_e.get(ep.get(r, "e")), id_to_p.get(ep.get(r, "p")))
        if None not in k:
            ep_by[k] = r
    for key, d in D["ente_paese"].items():
        e_id, p_id = ente_id[key[0]], paese_id[key[1]]
        row = ep_by.get(key)
        if row is None:
            row = ep.free_row("e")
            ep.set(row, "e", e_id); ep.set(row, "p", p_id)
            for k in ("rapp", "oper", "stato_cai", "f_cai", "stato", "note", "id_cai"):
                ep.set(row, k, d[k])
            ep.set(row, "ultimo", today)
            ep_by[key] = row
            rep.nuove["ENTE_PAESE"] += 1
            log("ENTE_PAESE", e_id, p_id, "(nuova riga)", "", f"{d['oper'] or 'ND'} [{d['stato_cai']}]")
            continue
        changed_sig = (ep.get(row, "stato_cai") != d["stato_cai"]) or ep.get(row, "rapp") == "STORICO"
        if changed_sig:
            old = (ep.get(row, "oper"), ep.get(row, "stato_cai"))
            for k in ("rapp", "oper", "stato_cai", "stato"):
                ep.set(row, k, d[k])
            if d["note"]:
                ep.set(row, "note", _append_note(ep.get(row, "note"), d["note"]))
            for k in ("f_cai", "id_cai"):
                if d[k]:
                    ep.set(row, k, d[k])
            rep.modificate["ENTE_PAESE"] += 1
            log("ENTE_PAESE", e_id, p_id, "oper / stato CAI", f"{old[0]} [{old[1]}]", f"{d['oper'] or 'ND'} [{d['stato_cai']}]",
                "Cambio di stato nell'Albo CAI")
        else:
            for k in ("f_cai", "id_cai"):
                if d[k]:
                    ep.set(row, k, d[k])
        ep.set(row, "ultimo", today)
    for key, row in ep_by.items():
        if key not in D["ente_paese"] and ep.get(row, "rapp") != "STORICO":
            e_id, p_id = ente_id[key[0]], paese_id[key[1]]
            old = ep.get(row, "oper")
            ep.set(row, "rapp", "STORICO"); ep.set(row, "oper", "NON OPERATIVO"); ep.set(row, "stato", "DA VERIFICARE")
            ep.set(row, "note", _append_note(ep.get(row, "note"), f"Coppia non più presente nell'Albo CAI al {today}."))
            rep.sparite["ENTE_PAESE"] += 1
            log("ENTE_PAESE", e_id, p_id, "rapporto", "ATTUALE", "STORICO", f"Operatività precedente: {old or 'ND'}")

    # ---------- 4. STATISTICHE
    VALS = ("pend", "a_corr", "a_ult", "a_prec")
    for k, text in D["stat_headers"].items():
        if st.set_header(k, text):
            log("STATISTICHE", "", "", f"intestazione {k}", "", text, "Nuovo periodo statistico")
    for k in VALS:
        if k not in D["stat_headers"]:
            st.set_header(k, {"pend": "Procedure pendenti", "a_corr": "Adozioni (periodo in corso)",
                              "a_ult": "Adozioni (ultimo anno completo)", "a_prec": "Adozioni (anno completo precedente)"}[k])
    st_by = {}
    for r in st.data_rows("e"):
        k = (id_to_e.get(st.get(r, "e")), id_to_p.get(st.get(r, "p")))
        if None not in k:
            st_by[k] = r
    for key, d in D["statistiche"].items():
        if key[0] not in ente_id or key[1] not in paese_id:
            continue
        e_id, p_id = ente_id[key[0]], paese_id[key[1]]
        row = st_by.get(key)
        if row is None:
            row = st.free_row("e")
            st.set(row, "e", e_id); st.set(row, "p", p_id)
            st.set(row, "data_r", d["data_r"])
            for k in VALS:
                st.set(row, k, d[k])
            for k in ("fonte", "stato", "note"):
                st.set(row, k, d[k])
            st.set(row, "ultimo", today)
            st_by[key] = row
            rep.nuove["STATISTICHE"] += 1
            log("STATISTICHE", e_id, p_id, "(nuova riga)", "", "/".join(str(d[k]) for k in VALS))
            continue
        before = {k: st.get(row, k) for k in VALS + ("data_r",)}
        diff = False
        for k in VALS + ("data_r",):
            if st.set(row, k, d[k] if d[k] is not None else ""):
                diff = True
        if diff:
            st.set(row, "fonte", d["fonte"]); st.set(row, "stato", d["stato"])
            if d["note"]:
                st.set(row, "note", _append_note(st.get(row, "note"), d["note"]))
            rep.modificate["STATISTICHE"] += 1
            log("STATISTICHE", e_id, p_id, "valori", "/".join(str(before[k]) for k in VALS),
                "/".join(str(d[k]) for k in VALS))
        st.set(row, "ultimo", today)
    for key, row in st_by.items():     # coppie senza dati nel periodo corrente: non lasciare valori vecchi sotto intestazioni nuove
        if key in D["statistiche"]:
            continue
        if any(st.get(row, k) not in ("", None) for k in VALS):
            e_id, p_id = ente_id[key[0]], paese_id[key[1]]
            for k in VALS + ("data_r",):
                st.set(row, k, "")
            st.set(row, "note", _append_note(st.get(row, "note"), f"Nessun dato nelle statistiche CAI più recenti (controllo del {today})."))
            rep.sparite["STATISTICHE"] += 1
            log("STATISTICHE", e_id, p_id, "valori", "(precedenti)", "(vuoto)", "Coppia assente dal PDF CAI più recente")

    # ---------- 5. FONTI
    f_by = {fonti.get(r, "url"): r for r in fonti.data_rows("url")}
    live_urls = {f["url"] for f in D["fonti"]}
    for f in D["fonti"]:
        row = f_by.get(f["url"])
        if row is None:
            row = fonti.free_row("id")
            fid = _next_id("FNT-", [fonti.get(r, "id") for r in fonti.data_rows("id")], 4)
            for k, v in (("id", fid), ("tipo", f["tipo"]), ("url", f["url"]), ("fmt", f["fmt"]), ("met", "PARSER CAI"),
                         ("freq", "SETTIMANALE"), ("att", "SI"), ("hash", f["hash"]), ("ultimo", today), ("stato", "OK")):
                fonti.set(row, k, v)
            f_by[f["url"]] = row
            rep.nuove["FONTI"] += 1
            log("FONTI", "", "", "(nuova fonte)", "", f["url"])
            continue
        old = fonti.get(row, "hash")
        if old and old != f["hash"]:
            fonti.set(row, "hash", f["hash"]); fonti.set(row, "mod", today)
            rep.modificate["FONTI"] += 1
            log("FONTI", "", "", "hash", str(old)[:12], f["hash"][:12], f"Contenuto cambiato: {f['url']}")
        elif not old:
            fonti.set(row, "hash", f["hash"])
        fonti.set(row, "att", "SI"); fonti.set(row, "stato", "OK"); fonti.set(row, "ultimo", today)
    for url, row in f_by.items():
        if (url not in live_urls and fonti.get(row, "met") == "PARSER CAI" and fonti.get(row, "att") == "SI"
                and fonti.get(row, "tipo") in ("CAI ALBO", "CAI STATISTICHE")):      # le "CAI SCHEDA PAESE" sono del livello 2
            fonti.set(row, "att", "NO")
            fonti.set(row, "note", _append_note(fonti.get(row, "note"), f"Non più rilevata dal {today} (sostituita?)."))
            log("FONTI", "", "", "attiva", "SI", "NO", url)

    # ---------- 6. MODIFICHE (registro)
    lines = _compact_log(rep.log, now)
    if len(lines) > MAX_LOG_LINES:
        extra = len(lines) - MAX_LOG_LINES
        lines = lines[:MAX_LOG_LINES] + [(now, "", "", "", "(riepilogo)", "", "", "", ORIGINE, "",
                                          f"Altre {extra} modifiche non elencate (es. nuovo periodo statistico).")]
    keys = ["ts", "f", "e", "p", "foglio", "campo", "old", "new", "orig", "vrf", "note"]
    for ln in lines:
        row = mod.free_row("ts")
        for k, v in zip(keys, ln):
            if k == "ts":
                mod.set(row, "ts", v)
            elif v != "":
                mod.set(row, k, v)

    # ---------- 7. STATO (indicatori per chi consulta il foglio)
    rep.da_verificare = ep.count("stato", "DA VERIFICARE") + st.count("stato", "DA VERIFICARE")
    stato_vals = [
        now.strftime("%Y-%m-%d %H:%M"),
        "OK" if rep.totale_modifiche() == 0 else f"OK - {rep.totale_modifiche()} righe aggiornate",
        len(D["enti"]), len(D["paesi"]), len(D["ente_paese"]), D["periodo_label"], rep.da_verificare,
        rep.totale_modifiche(),
    ]
    stato_updates = [(STATO_SHEET, i + 2, 2, v) for i, v in enumerate(stato_vals)]
    stato_updates += [(STATO_SHEET, i + 2, 1, l) for i, l in enumerate(STATO_LABELS)]

    # ---------- 8. scrittura (un'unica operazione)
    updates = []
    for name, v in V.items():
        updates += [(name, r, c, val) for (r, c), val in v.updates.items()]
    rep.celle = len(updates)
    if not dry_run:
        backend.write(updates + stato_updates)
    return rep
