"""Livello 2: schede Paese della CAI.

Due fonti, entrambe pagine pubbliche della CAI:
  - scheda informativa del Paese (elenco per continente + pagina del Paese): requisiti degli
    aspiranti genitori, requisiti dei minori, procedura, post-adozione. Il testo viene riportato
    com'e', per sezione, senza interpretazioni;
  - scheda statistica del Paese: per ogni ente, pendenti, concluse, ETA' MEDIA del bambino e
    TEMPI MEDI di attesa (le colonne che i PDF statistici non hanno).

Le funzioni di parsing sono pure (HTML -> dati) e testate; il download e' iniettabile.
"""
from __future__ import annotations

import hashlib
import re
import time
import unicodedata
from dataclasses import dataclass
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

BASE = "https://www.commissioneadozioni.it/"
LISTA = BASE + "per-una-famiglia-adottiva/paesi/schede-paesi/{slug}/"
STAT_INDEX = BASE + "per-una-famiglia-adottiva/paesi/continente/?continente={cont}"
CONTINENTI = (("AFRICA", "africa"), ("AMERICA", "america"), ("ASIA", "asia"), ("EUROPA", "europa"))
MAX_CELLA = 45000   # limite di Google Sheets: 50.000 caratteri per cella

_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_BLOCKS = {"p", "div", "section", "article", "ul", "ol", "table", "thead", "tbody", "tr", "td", "th",
           "blockquote", "header", "footer", "main", "aside", "figure", "form", "dl", "dt", "dd", "nav"}
_SKIP = {"script", "style", "noscript", "template", "head", "iframe"}


# ------------------------------------------------------------------ testo
def _ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower().replace("’", "'").replace("`", "'"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


_NOTA = re.compile(r"^[\*\u2020\u2021\(\)\[\]\d\s]+$")


@dataclass
class Block:
    kind: str      # "h" titolo HTML, "p" paragrafo, "li" voce di elenco
    text: str
    bold: bool     # tutto il testo del blocco e' in grassetto
    depth: int     # profondita' di elenco
    tag: str | None = None


def linearize(root) -> list[Block]:
    """Trasforma l'HTML in una sequenza piatta di blocchi, indipendente da come e' annidato."""
    blocks: list[Block] = []
    buf: list[tuple[str, bool]] = []
    li = [0]

    def flush(kind=None, tag=None):
        text = _ws("".join(t for t, _ in buf))
        if text:
            # i segni di nota (*, (1), [2]...) non contano per stabilire se un blocco e' tutto in grassetto
            bold = all(b for t, b in buf if t.strip() and not _NOTA.match(t.strip()))
            blocks.append(Block(kind or ("li" if li[0] else "p"), text, bold, li[0], tag))
        buf.clear()

    def walk(node, bold):
        if isinstance(node, Comment):
            return
        if isinstance(node, NavigableString):
            buf.append((str(node), bold))
            return
        if not isinstance(node, Tag) or node.name in _SKIP:
            return
        n = node.name
        if n == "br":
            buf.append((" ", bold))
            return
        b = bold or n in ("b", "strong")
        if n in _HEADINGS:
            flush()
            for c in node.children:
                walk(c, True)
            flush("h", n)
        elif n == "li":
            flush()
            li[0] += 1
            for c in node.children:
                walk(c, b)
            flush()
            li[0] -= 1
        elif n in _BLOCKS:
            flush()
            for c in node.children:
                walk(c, b)
            flush()
        else:
            for c in node.children:
                walk(c, b)

    walk(root, False)
    flush()
    return blocks


def _contenuto(soup):
    for cand in (soup.find(id="contenuto"), soup.find("main"), soup.body, soup):
        if cand is not None and cand.find("h1"):
            return cand
    return soup


def _render(blocks: list[Block]) -> str:
    lines = []
    for b in blocks:
        if b.kind == "li":
            lines.append("  " * max(b.depth - 1, 0) + "• " + b.text)
        else:
            lines.append(b.text)
    return "\n".join(lines).strip()


# ------------------------------------------------------------------ elenco Paesi
def parse_lista(html: str, slug: str) -> list[dict]:
    """Elenco dei Paesi di un continente: [{nome, url}]."""
    soup = BeautifulSoup(html, "html.parser")
    out, seen = [], set()
    for a in soup.select("h2 a[href], h3 a[href]"):
        href = urljoin(BASE, a["href"])
        if re.search(rf"/schede-paesi/{re.escape(slug)}/[^/]+/?$", href) and href not in seen:
            seen.add(href)
            out.append(dict(nome=_ws(a.get_text(" ")), url=href))
    return out


# ------------------------------------------------------------------ scheda informativa
_MAP = [
    ("req", ("requisiti degli aspiranti genitori adottivi", "requisiti degli aspiranti genitori",
             "requisiti dei genitori adottivi", "requisiti delle coppie adottanti",
             "requisiti per gli aspiranti genitori adottivi", "requisiti per gli aspiranti genitori")),
    ("minori", ("requisiti dei minori adottandi", "requisiti dei minori", "requisiti del minore")),
    ("procedura", ("passaggi della procedura",)),
    ("post_ad", ("post adozione", "postadozione", "post adozione e")),
    ("autorita", ("autorita centrale", "autorita competente", "autorita centrali", "autorita competenti")),
    ("sn", ("minori con bisogni speciali",)),
]
_IGNORA = ("referenti", "procedura adottiva", "compiti e funzioni", "normativa di riferimento",
           "ricerca enti autorizzati", "ambasciata", "consolato", "ufficio", "link ed allegati", "vedi box")


def _campo(titolo_norm: str):
    if titolo_norm.startswith("referenti") and "autorita" in titolo_norm:
        return "autorita"
    for key, pref in _MAP:
        if any(titolo_norm == p or titolo_norm.startswith(p) for p in pref):
            return key
    return None


def aja_da_testo(intro: str) -> str:
    n = _norm(intro)
    if re.search(r"\bnon (ha|e) (ratificato|aderito|parte)\b", n) or "non ha ratificato" in n:
        return "NO"
    if re.search(r"\b(ha ratificato|ha aderito|ratificato la convenzione|e parte della convenzione)\b", n):
        return "SI"
    return "ND"


def parse_info(html: str) -> dict:
    """Scheda informativa di un Paese -> campi di testo (verbatim) e diagnostica."""
    soup = BeautifulSoup(html, "html.parser")
    root = _contenuto(soup)
    blocks = linearize(root)
    i1 = next((i for i, b in enumerate(blocks) if b.kind == "h" and b.tag == "h1"), None)
    if i1 is None:
        raise ValueError("scheda informativa: titolo del Paese (h1) non trovato")
    nome = blocks[i1].text
    corpo = []
    for b in blocks[i1 + 1:]:
        if b.kind == "h":            # il primo titolo successivo (es. "Link ed allegati") chiude il corpo
            break
        corpo.append(b)

    sezioni, intro, cur = [], [], None
    for b in corpo:
        if not re.search(r"[A-Za-z0-9À-ÿ]", b.text):
            continue                      # blocchi fatti solo di simboli (es. un "*" isolato)
        titolo = b.kind == "p" and b.bold and len(b.text) <= 160 and re.search(r"[A-Za-zÀ-ÿ]", b.text) is not None
        if titolo:
            tn = _norm(b.text)
            noto = bool(_campo(tn)) or any(tn.startswith(x) for x in _IGNORA)
            # nella sezione "Autorità" i nomi in grassetto (ente, ministero...) sono contenuto, non nuovi titoli
            if cur is not None and cur["campo"] == "autorita" and not noto:
                titolo = False
        if titolo:
            cur = dict(titolo=b.text.rstrip(": ").strip(), blocchi=[], campo=_campo(_norm(b.text)))
            sezioni.append(cur)
        elif cur is None:
            intro.append(b)
        else:
            cur["blocchi"].append(b)

    campi = {k: "" for k in ("req", "minori", "procedura", "post_ad", "autorita", "sn")}
    altro, non_mappate = [], []
    for s in sezioni:
        testo = _render(s["blocchi"])
        tn = _norm(s["titolo"])
        k = s["campo"]
        if k:
            campi[k] = (campi[k] + "\n\n" + testo).strip() if campi[k] else testo
        elif not any(tn.startswith(x) for x in _IGNORA):
            if testo:
                altro.append(f"{s['titolo']}\n{testo}")
                non_mappate.append(s["titolo"])
            elif len(s["titolo"]) > 40:       # avvisi in grassetto senza testo sotto (es. "adozioni non riprese")
                altro.append(s["titolo"])
                non_mappate.append(s["titolo"])
    intro_t = _render(intro)
    pdf = next((urljoin(BASE, a["href"]) for a in soup.find_all("a", href=True)
                if "pdf" in _norm(a.get_text(" ")).split() and "scheda" in _norm(a.get_text(" "))), "")
    stats_url = next((urljoin(BASE, a["href"]) for a in soup.find_all("a", href=True)
                      if "scheda-paese" in a["href"]), "")
    out = dict(
        nome=nome, stato_cai=intro_t, aja=aja_da_testo(intro_t), altro="\n\n".join(altro),
        pdf=pdf, stats_url=stats_url, titoli=[s["titolo"] for s in sezioni], non_mappate=non_mappate,
        **campi,
    )
    for k in ("stato_cai", "req", "minori", "procedura", "post_ad", "autorita", "sn", "altro"):
        if len(out[k]) > MAX_CELLA:
            out[k] = out[k][:MAX_CELLA] + "\n[testo troncato: vedi la scheda CAI]"
    out["hash"] = hashlib.sha256("\x1f".join(out[k] for k in (
        "stato_cai", "req", "minori", "procedura", "post_ad", "autorita", "sn", "altro")).encode()).hexdigest()
    return out


# ------------------------------------------------------------------ scheda statistica
def _num(s: str):
    s = (s or "").strip()
    if not s or set(s) <= {"-"}:
        return None
    s = s.replace(",", ".")
    f = float(s)
    return int(f) if f == int(f) and "." not in s else f


def parse_stats(html: str) -> dict:
    """Scheda statistica di un Paese -> {paese, aggiornato, enti:[...]}."""
    soup = BeautifulSoup(html, "html.parser")
    blocks = linearize(_contenuto(soup))
    paese = next((b.text for b in blocks if b.kind == "h" and b.tag == "h1"), "")
    pagina = " ".join(b.text for b in blocks)
    m = re.search(r"Ultimo aggiornamento dei dati:\s*(\d{2})/(\d{2})/(\d{4})", pagina)
    aggiornato = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else ""
    enti, cur = [], None
    for b in blocks:
        if b.kind == "h" and b.tag == "h2":
            cur = dict(nome=b.text, testo=[])
            enti.append(cur)
        elif b.kind == "h":
            cur = None
        elif cur is not None:
            cur["testo"].append(b.text)
    out = []
    for e in enti:
        t = " ".join(e["testo"])
        if "Procedure pendenti" not in t:
            continue          # altri titoli della pagina (Linea CAI, Paesi, Albo, Notizie...)
        pend = re.search(r"Procedure pendenti\s+(\d+)", t)
        conc = re.search(r"Procedure concluse nel (\d{4})\s+(\d+)", t)
        eta = re.search(r"Età media del bambino per le procedure nel (\d{4})\s+(---|[\d.,]+)", t)
        att = re.search(r"Tempi medi di attesa per le procedure nel (\d{4})\s+(---|\d+)", t)
        if not (pend and eta and att):
            raise ValueError(f"scheda statistica: campi mancanti per l'ente {e['nome']!r}")
        out.append(dict(
            nome=e["nome"], pend=_num(pend.group(1)),
            conc=_num(conc.group(2)) if conc else None, conc_anno=int(conc.group(1)) if conc else None,
            eta=_num(eta.group(2)), eta_anno=int(eta.group(1)),
            attesa=_num(att.group(2)), attesa_anno=int(att.group(1)),
        ))
    info_url = next((urljoin(BASE, a["href"]) for a in soup.find_all("a", href=True)
                     if "scheda informativa" in _norm(a.get_text(" "))), "")
    return dict(paese=paese, aggiornato=aggiornato, enti=out, info_url=info_url)


def parse_stats_index(html: str) -> list[str]:
    """Indirizzi delle schede statistiche trovati nella pagina del continente (se presenti)."""
    soup = BeautifulSoup(html, "html.parser")
    urls, seen = [], set()
    for a in soup.find_all(True):
        for attr in ("href", "xlink:href"):
            h = a.get(attr)
            if h and "scheda-paese" in h and "p=" in h:
                u = urljoin(BASE, h)
                if u not in seen:
                    seen.add(u)
                    urls.append(u)
    return urls


# ------------------------------------------------------------------ riconoscimento dei nomi
_ALIAS = {
    "repubblica portoghese": "PT", "repubblica slovacca": "SK", "repubblica ceca": "CZ",
    "repubblica del congo": "CG", "congo brazzaville": "CG", "congo repubblica": "CG",
    "repubblica democratica del congo": "CD", "congo kinshasa": "CD",
    "repubblica del kosovo": "XK", "kosovo": "XK",
    "bosnia e erzegovina": "BA", "bosnia ed erzegovina": "BA",
    "repubblica di moldova moldavia": "MD", "moldova": "MD", "moldavia": "MD",
    "federazione russa": "RU", "repubblica di bielorussia": "BY",
    "repubblica tunisina": "TN", "repubblica unita di tanzania": "TZ", "sud africa rsa": "ZA",
    "stato plurinazionale della bolivia": "BO", "stati uniti messicani": "MX",
    "repubblica bolivariana del venezuela": "VE", "repubblica federale democratica del nepal": "NP",
    "regno hascemita di giordania": "JO",
}
_PREFISSI = re.compile(
    r"^(repubblica|regno|stato|federazione|unione)(\s+(democratica|popolare|socialista|islamica|federale))?"
    r"(\s+(di|del|della|dello|dell|d))?\s+")


def risolvi_paese(nome: str, lex: dict) -> str | None:
    """Nome usato dalla CAI -> country_id (es. 'CAI-P-RO'), oppure None (mai indovinare)."""
    from pipeline.cai_country_lexicon import resolve_country_name
    cand = [nome] + [p for p in re.split(r"\s*/\s*", nome) if p and p != nome]
    for c in cand:
        n = _norm(c)
        code = _ALIAS.get(n)
        if code is None:
            for variante in (c, _PREFISSI.sub("", n)):
                r = resolve_country_name(variante, lex)
                if r:
                    code = r["country_code"]
                    break
        if code is None:
            for part in (_PREFISSI.sub("", n),):
                code = _ALIAS.get(part)
        if code:
            return "CAI-P-" + code
    return None


def norm_ente(nome: str) -> str:
    return _norm(nome)


# ------------------------------------------------------------------ download
def url_sicuro(url: str) -> str:
    """Codifica spazi e lettere accentate (es. '...&paese=COSTA D'AVORIO', 'PERÙ') senza ricodificare i %XX."""
    return quote(url, safe=":/?&=%#+,'()@;$*!~")


def fetch_html(url: str, pausa: float = 0.4, tentativi: int = 3):
    """Scarica una pagina CAI. Restituisce il testo HTML, oppure None se la pagina non esiste (404)."""
    from urllib.error import HTTPError
    from pipeline.cai_statistics_fetch import fetch_bytes
    ultimo = None
    for i in range(tentativi):
        try:
            time.sleep(pausa)
            status, data, _ = fetch_bytes(url_sicuro(url))
            return data.decode("utf-8", errors="replace")
        except HTTPError as exc:
            if exc.code == 404:
                return None
            ultimo = exc
        except Exception as exc:  # rete
            ultimo = exc
        time.sleep(5 * (i + 1))
    raise RuntimeError(f"download non riuscito: {url}: {ultimo}")
