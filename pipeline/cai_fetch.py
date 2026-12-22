import hashlib
import unicodedata
from urllib.request import (
    Request,
    urlopen,
)

from bs4 import (
    BeautifulSoup,
    NavigableString,
    Tag,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_FETCH_VERSION = "1.1"

CAI_USER_AGENT = (
    "Mozilla/5.0 (compatible; adozioni-monitor/1.0; "
    "strumento informativo non commerciale)"
)

CAI_FETCH_TIMEOUT = 30


CAI_GLOBAL_SOURCE_URLS = [
    (
        "ALBO_ENTI_AUTORIZZATI",
        "https://www.commissioneadozioni.it/"
        "attori-istituzionali/enti-autorizzati/"
        "albo-degli-enti-autorizzati/",
    ),
    (
        "ALTRI_PAESI_AUTORIZZATI",
        "https://www.commissioneadozioni.it/"
        "attori-istituzionali/enti-autorizzati/"
        "per-gli-enti-autorizzati-e-le-associazioni/"
        "albo-elenco-altri-paesi-autorizzati",
    ),
]


CAI_CONTINENTS = (
    "AFRICA",
    "AMERICA",
    "ASIA",
    "EUROPA",
    "OCEANIA",
)


# ============================================================
# TESTO
# ============================================================

def normalize_text(
    value: str,
) -> str:
    value = unicodedata.normalize(
        "NFKC",
        str(
            value
            or ""
        ),
    )

    value = value.replace(
        "\xa0",
        " ",
    )

    value = value.replace(
        "\u200b",
        "",
    )

    return " ".join(
        value.split()
    )


def node_text(
    node,
) -> str:
    if node is None:
        return ""

    return normalize_text(
        node.get_text(
            " ",
            strip=True,
        )
    )


def normalize_continent_heading(
    value: str,
) -> str | None:
    value = normalize_text(
        value
    ).upper()

    for continent in CAI_CONTINENTS:
        if value == continent:
            return continent

        if value.startswith(
            continent + " "
        ):
            return continent

    return None


def render_structured_node(
    node,
) -> str:
    if isinstance(
        node,
        NavigableString,
    ):
        return str(
            node
        )

    if not isinstance(
        node,
        Tag,
    ):
        return ""

    if node.name == "br":
        return " "

    if node.name in {
        "strong",
        "b",
    }:
        strong_text = node_text(
            node
        )

        continent = (
            normalize_continent_heading(
                strong_text
            )
        )

        if continent is not None:
            return (
                " **"
                + continent
                + "** "
            )

    return " ".join(
        render_structured_node(
            child
        )
        for child
        in node.children
    )


def structured_cell_text(
    cell,
) -> str:
    if cell is None:
        return ""

    return normalize_text(
        render_structured_node(
            cell
        )
    )


def markdown_cell(
    value: str,
) -> str:
    value = normalize_text(
        value
    )

    return value.replace(
        "|",
        "\\|",
    )


# ============================================================
# HTTP
# ============================================================

def fetch_html(
    url: str,
) -> bytes:
    request = Request(
        url,
        headers={
            "User-Agent":
                CAI_USER_AGENT,
        },
    )

    with urlopen(
        request,
        timeout=CAI_FETCH_TIMEOUT,
    ) as response:
        status = getattr(
            response,
            "status",
            None,
        )

        if status != 200:
            raise RuntimeError(
                "Download CAI fallito: "
                f"HTTP {status} - {url}"
            )

        content = response.read()

    if not content:
        raise RuntimeError(
            "Pagina CAI vuota: "
            f"{url}"
        )

    return content


# ============================================================
# IDENTIFICAZIONE TABELLE ENTI
# ============================================================

def table_headers(
    table,
) -> list[str]:
    first_row = table.find(
        "tr"
    )

    if first_row is None:
        return []

    return [
        node_text(
            cell
        )
        for cell
        in first_row.find_all(
            [
                "th",
                "td",
            ]
        )
    ]


def normalized_header(
    value: str,
) -> str:
    return normalize_text(
        value
    ).upper()


def classify_entity_table(
    headers: list[str],
) -> str | None:
    normalized = [
        normalized_header(
            header
        )
        for header
        in headers
    ]

    joined = " | ".join(
        normalized
    )

    has_sede = (
        "SEDE LEGALE"
        in joined
    )

    if not has_sede:
        return None

    if (
        "PAESI NEI QUALI"
        in joined
        and (
            "ACCREDITATO"
            in joined
            or "OPERATIVO"
            in joined
        )
    ):
        return (
            "ALBO_ACCREDITATI_OPERATIVI"
        )

    if (
        "PAESI ESTERI AUTORIZZATI"
        in joined
    ):
        return (
            "AUTORIZZAZIONI_NON_ACCREDITATE_O_NON_OPERATIVE"
        )

    return None


def nearest_entity_heading(
    table,
) -> str:
    heading = table.find_previous(
        "h3"
    )

    if heading is None:
        return ""

    return node_text(
        heading
    )


# ============================================================
# CONVERSIONE TABELLA -> MARKDOWN NORMALIZZATO
# ============================================================

def table_rows(
    table,
) -> list[list[str]]:
    rows = []

    for row_index, tr in enumerate(
        table.find_all(
            "tr"
        )
    ):
        cells = tr.find_all(
            [
                "th",
                "td",
            ]
        )

        if not cells:
            continue

        if row_index == 0:
            row = [
                node_text(
                    cell
                )
                for cell
                in cells
            ]

        else:
            row = [
                structured_cell_text(
                    cell
                )
                for cell
                in cells
            ]

        rows.append(
            row
        )

    return rows


def entity_table_to_markdown(
    entity_name: str,
    table,
) -> str:
    rows = table_rows(
        table
    )

    if len(rows) < 2:
        raise RuntimeError(
            "Tabella CAI senza riga dati: "
            f"{entity_name}"
        )

    headers = rows[0]

    if not headers:
        raise RuntimeError(
            "Tabella CAI senza intestazioni: "
            f"{entity_name}"
        )

    expected_width = len(
        headers
    )

    if expected_width < 2:
        raise RuntimeError(
            "Tabella CAI con numero "
            "colonne insufficiente: "
            f"{entity_name}"
        )

    output = [
        "### "
        + normalize_text(
            entity_name
        ),
        "",
        "| "
        + " | ".join(
            markdown_cell(
                header
            )
            for header
            in headers
        )
        + " |",
        "| "
        + " | ".join(
            "---"
            for _ in headers
        )
        + " |",
    ]

    for row_index, row in enumerate(
        rows[1:],
        start=2,
    ):
        if len(row) != expected_width:
            raise RuntimeError(
                "Tabella CAI con numero "
                "colonne incoerente: "
                f"{entity_name}, "
                f"riga {row_index}, "
                f"attese {expected_width}, "
                f"trovate {len(row)}."
            )

        output.append(
            "| "
            + " | ".join(
                markdown_cell(
                    value
                )
                for value
                in row
            )
            + " |"
        )

    return "\n".join(
        output
    )


# ============================================================
# PAGINA HTML -> CONTENUTO NORMALIZZATO
# ============================================================

def extract_page_title(
    soup: BeautifulSoup,
) -> str:
    h1 = soup.find(
        "h1"
    )

    title = node_text(
        h1
    )

    if title:
        return title

    html_title = soup.find(
        "title"
    )

    title = node_text(
        html_title
    )

    if title:
        return title

    raise RuntimeError(
        "Titolo pagina CAI non trovato."
    )


def html_to_cai_markdown(
    html: bytes,
    source_url: str,
) -> dict:
    soup = BeautifulSoup(
        html,
        "html.parser",
    )

    title = extract_page_title(
        soup
    )

    sections = []
    roles = set()
    entity_names = []
    seen_entities = set()

    for table in soup.find_all(
        "table"
    ):
        headers = table_headers(
            table
        )

        role = classify_entity_table(
            headers
        )

        if role is None:
            continue

        entity_name = (
            nearest_entity_heading(
                table
            )
        )

        if not entity_name:
            raise RuntimeError(
                "Tabella CAI senza heading "
                f"ente: {source_url}"
            )

        entity_key = normalize_text(
            entity_name
        ).casefold()

        if entity_key in seen_entities:
            raise RuntimeError(
                "Ente duplicato nella stessa "
                "pagina CAI: "
                f"{entity_name}"
            )

        seen_entities.add(
            entity_key
        )

        roles.add(
            role
        )

        entity_names.append(
            entity_name
        )

        sections.append(
            entity_table_to_markdown(
                entity_name,
                table,
            )
        )

    if not sections:
        raise RuntimeError(
            "Nessuna tabella ente CAI "
            "riconosciuta: "
            f"{source_url}"
        )

    if len(roles) != 1:
        raise RuntimeError(
            "Pagina CAI con ruoli tabella "
            "eterogenei: "
            f"{sorted(roles)}"
        )

    raw_content = (
        "# "
        + title
        + "\n\n"
        + "\n\n".join(
            sections
        )
        + "\n"
    )

    return {
        "title":
            title,

        "url":
            source_url,

        "raw_content":
            raw_content,

        "source_role":
            next(
                iter(
                    roles
                )
            ),

        "entity_count":
            len(
                entity_names
            ),

        "entity_names":
            entity_names,
    }


# ============================================================
# FETCH SINGOLA FONTE
# ============================================================

def fetch_cai_source(
    source_name: str,
    url: str,
) -> dict:
    html = fetch_html(
        url
    )

    parsed = html_to_cai_markdown(
        html,
        url,
    )

    html_sha256 = hashlib.sha256(
        html
    ).hexdigest()

    return {
        "source_name":
            source_name,

        "url":
            parsed[
                "url"
            ],

        "title":
            parsed[
                "title"
            ],

        "raw_content":
            parsed[
                "raw_content"
            ],

        "source_role":
            parsed[
                "source_role"
            ],

        "entity_count":
            parsed[
                "entity_count"
            ],

        "entity_names":
            parsed[
                "entity_names"
            ],

        "html_sha256":
            html_sha256,
    }


# ============================================================
# FETCH GLOBALE
# ============================================================

def fetch_cai_global_sources() -> list[dict]:
    results = []

    for (
        source_name,
        url,
    ) in CAI_GLOBAL_SOURCE_URLS:
        source = fetch_cai_source(
            source_name,
            url,
        )

        results.append(
            source
        )

    validate_cai_fetched_sources(
        results
    )

    return results


# ============================================================
# VALIDAZIONE
# ============================================================

def validate_cai_fetched_sources(
    sources: list[dict],
) -> list[str]:
    if not isinstance(
        sources,
        list,
    ):
        raise RuntimeError(
            "Fonti CAI scaricate "
            "non sono una lista."
        )

    if not sources:
        raise RuntimeError(
            "Nessuna fonte CAI scaricata."
        )

    seen_urls = set()
    seen_names = set()

    for index, source in enumerate(
        sources,
        start=1,
    ):
        if not isinstance(
            source,
            dict,
        ):
            raise RuntimeError(
                f"Fonte CAI {index} "
                "non-oggetto."
            )

        source_name = str(
            source.get(
                "source_name"
            )
            or ""
        ).strip()

        url = str(
            source.get(
                "url"
            )
            or ""
        ).strip()

        title = str(
            source.get(
                "title"
            )
            or ""
        ).strip()

        raw_content = str(
            source.get(
                "raw_content"
            )
            or ""
        ).strip()

        source_role = str(
            source.get(
                "source_role"
            )
            or ""
        ).strip()

        entity_count = source.get(
            "entity_count"
        )

        entity_names = source.get(
            "entity_names"
        )

        html_sha256 = str(
            source.get(
                "html_sha256"
            )
            or ""
        ).strip()

        if not source_name:
            raise RuntimeError(
                f"Fonte CAI {index}: "
                "source_name mancante."
            )

        if not url.startswith(
            (
                "http://",
                "https://",
            )
        ):
            raise RuntimeError(
                f"Fonte CAI {index}: "
                "URL non valido."
            )

        if not title:
            raise RuntimeError(
                f"Fonte CAI {index}: "
                "titolo mancante."
            )

        if not raw_content:
            raise RuntimeError(
                f"Fonte CAI {index}: "
                "raw_content mancante."
            )

        if source_role not in {
            "ALBO_ACCREDITATI_OPERATIVI",
            "AUTORIZZAZIONI_NON_ACCREDITATE_O_NON_OPERATIVE",
        }:
            raise RuntimeError(
                f"Fonte CAI {index}: "
                "source_role non valido."
            )

        if (
            not isinstance(
                entity_count,
                int,
            )
            or entity_count <= 0
        ):
            raise RuntimeError(
                f"Fonte CAI {index}: "
                "entity_count non valido."
            )

        if (
            not isinstance(
                entity_names,
                list,
            )
            or len(
                entity_names
            )
            != entity_count
        ):
            raise RuntimeError(
                f"Fonte CAI {index}: "
                "entity_names incoerente."
            )

        if (
            len(html_sha256) != 64
            or any(
                char
                not in "0123456789abcdef"
                for char
                in html_sha256
            )
        ):
            raise RuntimeError(
                f"Fonte CAI {index}: "
                "html_sha256 non valido."
            )

        if url in seen_urls:
            raise RuntimeError(
                "URL CAI duplicato: "
                f"{url}"
            )

        if source_name in seen_names:
            raise RuntimeError(
                "source_name CAI duplicato: "
                f"{source_name}"
            )

        seen_urls.add(
            url
        )

        seen_names.add(
            source_name
        )

    return []