import hashlib
import re
import unicodedata
from datetime import date
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_STATISTICS_FETCH_VERSION = "1.0"

CAI_STATISTICS_INDEX_URL = (
    "https://www.commissioneadozioni.it/"
    "it/per-una-famiglia-adottiva/"
    "dati-e-statistiche/"
)

CAI_USER_AGENT = (
    "Mozilla/5.0 "
    "(ADOZIONI_AI CAI institutional statistics fetch)"
)

CAI_HTTP_TIMEOUT = 30

DIMENSION_PAESE = "PAESE"
DIMENSION_ENTE = "ENTE"

PERIOD_H1 = "H1"
PERIOD_ANNUAL = "ANNUAL"


# ============================================================
# NORMALIZZAZIONE
# ============================================================

def normalize_text(
    value: str,
) -> str:
    text = unicodedata.normalize(
        "NFKC",
        str(
            value
            or ""
        ),
    )

    text = (
        text
        .replace("\xa0", " ")
        .replace("\u200b", "")
        .replace("’", "'")
        .replace("‘", "'")
    )

    return re.sub(
        r"\s+",
        " ",
        text,
    ).strip()


def normalized_match_text(
    value: str,
) -> str:
    text = normalize_text(
        value
    ).casefold()

    text = unicodedata.normalize(
        "NFKD",
        text,
    )

    text = "".join(
        char
        for char in text
        if not unicodedata.combining(
            char
        )
    )

    return re.sub(
        r"\s+",
        " ",
        text,
    ).strip()


# ============================================================
# HTTP
# ============================================================

def fetch_bytes(
    url: str,
) -> tuple[
    int,
    bytes,
    str,
]:
    request = Request(
        url,
        headers={
            "User-Agent":
                CAI_USER_AGENT,
        },
    )

    with urlopen(
        request,
        timeout=CAI_HTTP_TIMEOUT,
    ) as response:
        status = int(
            response.status
        )

        content_type = str(
            response.headers.get(
                "Content-Type",
                "",
            )
        )

        data = response.read()

    return (
        status,
        data,
        content_type,
    )


def fetch_html(
    url: str,
) -> str:
    (
        status,
        data,
        _content_type,
    ) = fetch_bytes(
        url
    )

    if status != 200:
        raise RuntimeError(
            "HTTP inatteso per pagina "
            f"statistiche CAI: {status}"
        )

    if not data:
        raise RuntimeError(
            "Pagina statistiche CAI vuota."
        )

    return data.decode(
        "utf-8",
        errors="replace",
    )


# ============================================================
# CLASSIFICAZIONE LINK
# ============================================================

def classify_dimension(
    label: str,
) -> str | None:
    text = (
        normalized_match_text(
            label
        )
    )

    if (
        "statistiche adozioni per paese"
        in text
    ):
        return (
            DIMENSION_PAESE
        )

    if (
        "statistiche adozioni per ente"
        in text
    ):
        return (
            DIMENSION_ENTE
        )

    return None


def parse_statistics_period(
    label: str,
) -> dict | None:
    text = (
        normalized_match_text(
            label
        )
    )

    year_match = re.search(
        r"\b(20\d{2})\b",
        text,
    )

    if year_match is None:
        return None

    year = int(
        year_match.group(
            1
        )
    )

    is_errata_corrige = (
        "errata corrige"
        in text
    )

    if re.search(
        r"\b1\s*[°º*]?\s*semestre\b",
        text,
    ):
        period_kind = (
            PERIOD_H1
        )

        period_start = (
            date(
                year,
                1,
                1,
            )
        )

        period_end = (
            date(
                year,
                6,
                30,
            )
        )

    elif (
        "anno"
        in text
    ):
        period_kind = (
            PERIOD_ANNUAL
        )

        period_start = (
            date(
                year,
                1,
                1,
            )
        )

        period_end = (
            date(
                year,
                12,
                31,
            )
        )

    else:
        return None

    return {
        "year":
            year,

        "period_kind":
            period_kind,

        "period_start":
            period_start.isoformat(),

        "period_end":
            period_end.isoformat(),

        "is_errata_corrige":
            is_errata_corrige,
    }


# ============================================================
# DISCOVERY
# ============================================================

def discover_statistics_links(
    html: str,
    *,
    base_url: str = (
        CAI_STATISTICS_INDEX_URL
    ),
) -> list[dict]:
    soup = BeautifulSoup(
        html,
        "html.parser",
    )

    result = []

    for anchor in soup.find_all(
        "a"
    ):
        label = normalize_text(
            anchor.get_text(
                " ",
                strip=True,
            )
        )

        if not label:
            continue

        dimension = (
            classify_dimension(
                label
            )
        )

        if dimension is None:
            continue

        period = (
            parse_statistics_period(
                label
            )
        )

        if period is None:
            continue

        href = normalize_text(
            anchor.get(
                "href"
            )
            or ""
        )

        if not href:
            continue

        url = urljoin(
            base_url,
            href,
        )

        record = {
            "label":
                label,

            "dimension":
                dimension,

            "url":
                url,

            **period,
        }

        result.append(
            record
        )

    result.sort(
        key=lambda item: (
            item[
                "period_end"
            ],
            item[
                "dimension"
            ],
            item[
                "is_errata_corrige"
            ],
            item[
                "label"
            ],
        )
    )

    if not result:
        raise RuntimeError(
            "Nessun link statistico CAI "
            "riconosciuto."
        )

    return result


# ============================================================
# SCELTA PER PERIODO
# ============================================================

def choose_preferred_record(
    records: list[dict],
) -> dict:
    if not records:
        raise RuntimeError(
            "Nessun record statistico "
            "candidato."
        )

    # A parità di dimensione e periodo:
    # errata corrige prevale sulla versione
    # pubblicata precedentemente.
    ordered = sorted(
        records,
        key=lambda item: (
            bool(
                item[
                    "is_errata_corrige"
                ]
            ),
            item[
                "label"
            ],
        ),
    )

    return ordered[
        -1
    ]


def select_latest_statistics_pair(
    records: list[dict],
) -> dict:
    grouped = {}

    for record in records:
        key = (
            record[
                "dimension"
            ],
            record[
                "period_end"
            ],
        )

        grouped.setdefault(
            key,
            [],
        ).append(
            record
        )

    available_periods = set()

    for (
        dimension,
        period_end,
    ) in grouped:
        if (
            dimension
            == DIMENSION_PAESE
            and (
                DIMENSION_ENTE,
                period_end,
            )
            in grouped
        ):
            available_periods.add(
                period_end
            )

    if not available_periods:
        raise RuntimeError(
            "Nessun periodo statistico CAI "
            "con coppia Paese/Ente completa."
        )

    latest_period_end = max(
        available_periods
    )

    paese = (
        choose_preferred_record(
            grouped[
                (
                    DIMENSION_PAESE,
                    latest_period_end,
                )
            ]
        )
    )

    ente = (
        choose_preferred_record(
            grouped[
                (
                    DIMENSION_ENTE,
                    latest_period_end,
                )
            ]
        )
    )

    if (
        paese[
            "year"
        ]
        != ente[
            "year"
        ]
        or paese[
            "period_kind"
        ]
        != ente[
            "period_kind"
        ]
        or paese[
            "period_start"
        ]
        != ente[
            "period_start"
        ]
    ):
        raise RuntimeError(
            "Coppia statistiche CAI "
            "temporalmente incoerente."
        )

    return {
        "period_kind":
            paese[
                "period_kind"
            ],

        "year":
            paese[
                "year"
            ],

        "period_start":
            paese[
                "period_start"
            ],

        "period_end":
            paese[
                "period_end"
            ],

        "sources": {
            DIMENSION_PAESE:
                paese,

            DIMENSION_ENTE:
                ente,
        },
    }


# ============================================================
# FETCH PDF
# ============================================================

def fetch_statistics_pdf(
    record: dict,
) -> dict:
    url = normalize_text(
        record.get(
            "url"
        )
        or ""
    )

    if not url:
        raise RuntimeError(
            "URL PDF statistico mancante."
        )

    (
        status,
        data,
        content_type,
    ) = fetch_bytes(
        url
    )

    if status != 200:
        raise RuntimeError(
            "HTTP inatteso PDF statistico: "
            f"{status} | {url}"
        )

    if not data:
        raise RuntimeError(
            "PDF statistico vuoto: "
            f"{url}"
        )

    if not data.startswith(
        b"%PDF"
    ):
        raise RuntimeError(
            "Risorsa statistica non PDF: "
            f"{url}"
        )

    digest = hashlib.sha256(
        data
    ).hexdigest().upper()

    result = dict(
        record
    )

    result.update({
        "http_status":
            status,

        "content_type":
            content_type,

        "pdf_sha256":
            digest,

        "pdf_size_bytes":
            len(
                data
            ),

        "pdf_bytes":
            data,
    })

    return result


# ============================================================
# FETCH COMPLETO ULTIMA COPPIA
# ============================================================

def fetch_latest_cai_statistics() -> dict:
    html = fetch_html(
        CAI_STATISTICS_INDEX_URL
    )

    records = (
        discover_statistics_links(
            html
        )
    )

    selected = (
        select_latest_statistics_pair(
            records
        )
    )

    fetched_sources = {}

    for dimension in (
        DIMENSION_PAESE,
        DIMENSION_ENTE,
    ):
        fetched_sources[
            dimension
        ] = (
            fetch_statistics_pdf(
                selected[
                    "sources"
                ][
                    dimension
                ]
            )
        )

    result = {
        "fetch_version":
            CAI_STATISTICS_FETCH_VERSION,

        "index_url":
            CAI_STATISTICS_INDEX_URL,

        "period_kind":
            selected[
                "period_kind"
            ],

        "year":
            selected[
                "year"
            ],

        "period_start":
            selected[
                "period_start"
            ],

        "period_end":
            selected[
                "period_end"
            ],

        "sources":
            fetched_sources,
    }

    validate_fetched_statistics(
        result
    )

    return result


# ============================================================
# VALIDAZIONE
# ============================================================

def validate_fetched_statistics(
    data: dict,
) -> list[str]:
    if not isinstance(
        data,
        dict,
    ):
        raise RuntimeError(
            "Fetch statistiche CAI "
            "non-oggetto."
        )

    if (
        data.get(
            "fetch_version"
        )
        != CAI_STATISTICS_FETCH_VERSION
    ):
        raise RuntimeError(
            "Versione fetch statistiche "
            "CAI non valida."
        )

    period_kind = data.get(
        "period_kind"
    )

    if period_kind not in {
        PERIOD_H1,
        PERIOD_ANNUAL,
    }:
        raise RuntimeError(
            "period_kind statistiche "
            "non valido."
        )

    year = data.get(
        "year"
    )

    if (
        not isinstance(
            year,
            int,
        )
        or isinstance(
            year,
            bool,
        )
        or year < 2000
        or year > 2100
    ):
        raise RuntimeError(
            "Anno statistiche CAI "
            "non valido."
        )

    period_start = normalize_text(
        data.get(
            "period_start"
        )
        or ""
    )

    period_end = normalize_text(
        data.get(
            "period_end"
        )
        or ""
    )

    if (
        not period_start
        or not period_end
    ):
        raise RuntimeError(
            "Periodo statistiche CAI "
            "mancante."
        )

    sources = data.get(
        "sources"
    )

    if not isinstance(
        sources,
        dict,
    ):
        raise RuntimeError(
            "sources statistiche CAI "
            "non valido."
        )

    if set(
        sources
    ) != {
        DIMENSION_PAESE,
        DIMENSION_ENTE,
    }:
        raise RuntimeError(
            "Coppia fonti statistiche "
            "CAI incompleta."
        )

    seen_urls = set()
    seen_hashes = set()

    for dimension in (
        DIMENSION_PAESE,
        DIMENSION_ENTE,
    ):
        source = sources[
            dimension
        ]

        if not isinstance(
            source,
            dict,
        ):
            raise RuntimeError(
                "Fonte statistica "
                f"{dimension} non valida."
            )

        if (
            source.get(
                "dimension"
            )
            != dimension
        ):
            raise RuntimeError(
                "Dimensione statistica "
                f"incoerente: {dimension}."
            )

        if (
            source.get(
                "year"
            )
            != year
            or source.get(
                "period_kind"
            )
            != period_kind
            or source.get(
                "period_start"
            )
            != period_start
            or source.get(
                "period_end"
            )
            != period_end
        ):
            raise RuntimeError(
                "Periodo della fonte "
                f"{dimension} incoerente."
            )

        url = normalize_text(
            source.get(
                "url"
            )
            or ""
        )

        if not url:
            raise RuntimeError(
                "URL fonte statistica "
                f"{dimension} mancante."
            )

        if url in seen_urls:
            raise RuntimeError(
                "URL statistiche CAI "
                "duplicato."
            )

        seen_urls.add(
            url
        )

        pdf_bytes = source.get(
            "pdf_bytes"
        )

        if (
            not isinstance(
                pdf_bytes,
                bytes,
            )
            or not pdf_bytes.startswith(
                b"%PDF"
            )
        ):
            raise RuntimeError(
                "PDF bytes non validi "
                f"per {dimension}."
            )

        expected_hash = hashlib.sha256(
            pdf_bytes
        ).hexdigest().upper()

        if (
            source.get(
                "pdf_sha256"
            )
            != expected_hash
        ):
            raise RuntimeError(
                "Hash PDF incoerente "
                f"per {dimension}."
            )

        if expected_hash in seen_hashes:
            raise RuntimeError(
                "I due PDF statistici "
                "risultano identici."
            )

        seen_hashes.add(
            expected_hash
        )

        if (
            source.get(
                "pdf_size_bytes"
            )
            != len(
                pdf_bytes
            )
        ):
            raise RuntimeError(
                "Dimensione PDF incoerente "
                f"per {dimension}."
            )

    return []