"""Traduce i documenti prodotti dal motore CAI in righe pronte per il foglio.

Funzione pura: nessun accesso a rete o foglio. Input = `artifacts` (enti, paesi,
ente_paese, statistiche, fonti, validazione), output = righe desiderate indicizzate
per chiave CAI. Tutta la logica "come si legge l'Albo" vive qui, ed è testata.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re

ROLE_ALBO = "ALBO_ACCREDITATI_OPERATIVI"
ROLE_ALTRI = "AUTORIZZAZIONI_NON_ACCREDITATE_O_NON_OPERATIVE"

# Marker dell'Albo -> operatività normalizzata. Il valore originale resta in "Stato originale CAI".
OPER = {
    "A": "OPERATIVO",
    "O": "OPERATIVO",
    "R": "ACCREDITAMENTO IN RINNOVO",
    "S": "SOSPESO",
    "": "NON OPERATIVO",
}

REGIONI = [
    ("Abruzzo", r"abruzzo"), ("Basilicata", r"basilicata"), ("Calabria", r"calabria"),
    ("Campania", r"campania"), ("Emilia-Romagna", r"emilia[- ]?romagna"),
    ("Friuli-Venezia Giulia", r"friuli"), ("Lazio", r"lazio"), ("Liguria", r"liguria"),
    ("Lombardia", r"lombardia"), ("Marche", r"marche"), ("Molise", r"molise"),
    ("Piemonte", r"piemonte"), ("Puglia", r"puglia"), ("Sardegna", r"sardegna"),
    ("Sicilia", r"sicilia"), ("Toscana", r"toscana"), ("Trentino-Alto Adige", r"trentino"),
    ("Umbria", r"umbria"), ("Valle d'Aosta", r"(?:valle|val)\s*d['’]?\s*aosta"),
    ("Veneto", r"veneto"),
]
EXTRA_CONTINENTI = {"ERITREA": "AFRICA"}  # Paesi presenti solo nelle statistiche


def sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _alpha(s: str) -> int:
    return len(re.findall(r"[A-Za-zÀ-ÿ]", s or ""))


def parse_ente(entity: dict) -> dict:
    """Estrae contatti e regioni dai blocchi dell'Albo. Ignora legali rappresentanti e notai."""
    recs = sorted(entity["source_records"], key=lambda s: s["source_role"] != ROLE_ALBO)
    addr, mails, tel, web, regioni = "", [], "", "", ""
    for s in recs:
        raw = s.get("sede_raw") or ""
        a = re.split(
            r"\s+(?:E-?mail|Mail|Telefon\w*|Tel\.?|Fax|Web|Sito)\s*:|\s+Atto costitutivo",
            raw, maxsplit=1, flags=re.I)[0].strip(" ,")
        a = re.sub(r",\s*N\.\s*(?=\d)", " ", a)
        if not addr and _alpha(a) >= 8:
            addr = a
        for m in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", raw):
            if m.lower() not in [x.lower() for x in mails]:
                mails.append(m)
        if not tel:
            m = re.search(r"Telefon\w*:\s*([\d /+.-]{6,})", raw, flags=re.I)
            if m:
                tel = m.group(1).strip()
        if not web:
            m = re.search(r"(?:Sito|Web):\s*(\S+)", raw)
            if m:
                web = m.group(1).strip().rstrip(".,;")
    if web and not re.match(r"https?://", web):
        web = "https://" + web
    for s in recs:
        raw = s.get("ambito_nazionale_raw") or ""
        if raw:
            groups = re.findall(r"([^()\d]*?)\s*\((?:Intera\s+)?macroarea\s+[A-E]\)", raw, flags=re.I)
            blob = " ".join(groups)
            regioni = ", ".join(n for n, p in REGIONI if re.search(p, blob, flags=re.I))
            break
    return dict(addr=addr, email="; ".join(mails), tel=tel, web=web, regioni=regioni)


def _date(s: str | None) -> dt.date | None:
    if not s:
        return None
    return dt.date.fromisoformat(s[:10])


def stat_slots(metric_columns: list[dict]) -> dict:
    """Assegna le metriche del PDF CAI a 4 colonne fisse del foglio.

    pend   = procedure pendenti
    a_corr = adozioni del periodo con data di fine più recente (anche parziale)
    a_ult  = ultimo anno solare completo (diverso da a_corr)
    a_prec = anno solare completo precedente
    """
    pend = [m for m in metric_columns if m.get("kind") == "PROCEDURE_PENDENTI"]
    ado = [m for m in metric_columns if m.get("kind") == "ADOZIONI"]

    def full_year(m):
        s, e = m["period_start"], m["period_end"]
        return s[5:10] == "01-01" and e[5:10] == "12-31" and s[:4] == e[:4]

    ado.sort(key=lambda m: (m["period_end"], m["period_start"]), reverse=True)
    slots = {"pend": pend[0] if pend else None, "a_corr": ado[0] if ado else None, "a_ult": None, "a_prec": None}
    fy = [m for m in ado if full_year(m) and m is not slots["a_corr"]]
    slots["a_ult"] = fy[0] if fy else None
    slots["a_prec"] = fy[1] if len(fy) > 1 else None
    return slots


def _fmt(d: str) -> str:
    y, m, g = d[:10].split("-")
    return f"{g}/{m}/{y}"


def stat_header(slot: str, m: dict | None) -> str | None:
    if not m:
        return None
    if slot == "pend":
        return "Procedure pendenti"
    if full_year_label(m):
        return f"Adozioni {m['period_end'][:4]}"
    return f"Adozioni dal {_fmt(m['period_start'])} al {_fmt(m['period_end'])}"


def full_year_label(m: dict) -> bool:
    s, e = m["period_start"], m["period_end"]
    return s[5:10] == "01-01" and e[5:10] == "12-31" and s[:4] == e[:4]


def build_desired(artifacts: dict) -> dict:
    enti_doc, paesi_doc = artifacts["enti"], artifacts["paesi"]
    rel_doc, st_doc, fonti_doc = artifacts["ente_paese"], artifacts["statistiche"], artifacts["fonti"]

    src_url = {s["source_id"]: s["url"] for s in fonti_doc["sources"]}
    ente_role_url = {}
    for e in enti_doc["entities"]:
        recs = sorted(e["source_records"], key=lambda s: s["source_role"] != ROLE_ALBO)
        ente_role_url[e["entity_id"]] = src_url.get(recs[0]["source_id"], "")

    # ---- ENTI
    enti = {}
    for e in enti_doc["entities"]:
        p = parse_ente(e)
        enti[e["entity_id"]] = dict(
            nome=e["nome_canonico"], stato_albo="ATTIVO", sito=p["web"], sede_legale=p["addr"],
            aree=p["regioni"], email=p["email"], tel=p["tel"], fonte_cai=ente_role_url[e["entity_id"]],
        )

    # ---- PAESI (registro + Paesi presenti solo nelle statistiche)
    paesi = {}
    for c in paesi_doc["countries"]:
        paesi[c["country_id"]] = dict(paese=c["nome_canonico"], cont=(c.get("continenti") or [""])[0], extra=False)
    for rec in st_doc["records"]:
        cid = rec.get("country_id")
        if cid and cid not in paesi:
            raw = rec["attestations"][0]["source_rows"][0].get("country_raw") or cid
            paesi[cid] = dict(paese=raw.title(), cont=EXTRA_CONTINENTI.get(raw.upper(), ""), extra=True)

    # ---- ENTE_PAESE
    groups: dict[tuple, list] = {}
    for r in rel_doc["relations"]:
        groups.setdefault((r["entity_id"], r["country_id"]), []).append(r)
    ente_paese = {}
    for key, g in groups.items():
        x = g[0]
        markers = sorted({y["marker"] for y in g})
        mk, stato, note = x["marker"], "UFFICIALE CAI", ""
        if len(markers) > 1:
            mk, stato = "R", "DA VERIFICARE"
            note = ("Nell'Albo risultano marker diversi per la stessa coppia ("
                    + ", ".join(markers) + "): impostato il più prudente.")
        oper = OPER.get(mk, "")
        if mk == "X":
            oper, stato, note = "", "DA VERIFICARE", "Marker X: stato non documentato nell'Albo."
        non_acc = x["source_role"] == ROLE_ALTRI and mk == ""
        ente_paese[key] = dict(
            rapp="AUTORIZZATO MA NON OPERATIVO" if non_acc else "ATTUALE",
            oper=oper,
            stato_cai=" | ".join(sorted({y["stato"] for y in g})),
            f_cai=src_url.get(x["source_id"], ""),
            stato=stato, note=note, id_cai=x["relation_id"],
        )

    # ---- STATISTICHE
    slots = stat_slots(st_doc["metric_columns"])
    ids = {k: (m["metric_id"] if m else None) for k, m in slots.items()}
    headers = {k: stat_header(k, m) for k, m in slots.items() if m}
    as_of = _date(slots["pend"]["as_of"]) if slots["pend"] else None
    pdf_url = st_doc["sources"]["PAESE"]["url"]
    statistiche, non_assegnati = {}, 0
    for rec in st_doc["records"]:
        if not rec.get("country_id"):
            non_assegnati += 1
            continue
        vals = (rec["consensus"] or {}).get("values")
        stato, note = "UFFICIALE CAI", ""
        if not vals:
            att = next(a for a in rec["attestations"] if a["dimension"] == "ENTE")
            vals = att["source_rows"][0]["values"]
            stato = "DA VERIFICARE"
            note = ("I due PDF CAI non concordano: " + "; ".join(
                f"{m}: per ente={c['ente_pdf']}, per Paese={c['paese_pdf']}"
                for m, c in rec["consensus"]["conflicts"].items())
                + ". Riportato il valore del PDF per ente.")
        row = dict(data_r=as_of, fonte=pdf_url, stato=stato, note=note)
        for k in ("pend", "a_corr", "a_ult", "a_prec"):
            row[k] = vals.get(ids[k]) if ids[k] else None
        statistiche[(rec["entity_id"], rec["country_id"])] = row

    # ---- FONTI
    fonti = []
    for s in fonti_doc["sources"]:
        fonti.append(dict(tipo="CAI ALBO", url=s["url"], fmt="HTML", hash=sha256_text(s["raw_content"])))
    for dim in ("ENTE", "PAESE"):
        s = st_doc["sources"][dim]
        fonti.append(dict(tipo="CAI STATISTICHE", url=s["url"], fmt="PDF", hash=s["pdf_sha256"].lower()))

    return dict(
        enti=enti, paesi=paesi, ente_paese=ente_paese, statistiche=statistiche, fonti=fonti,
        stat_headers=headers, stat_as_of=as_of, stat_unassigned=non_assegnati,
        periodo_label=" | ".join(h for k, h in headers.items() if k != "pend") + (
            f" | pendenti al {_fmt(str(as_of))}" if as_of else ""),
    )
