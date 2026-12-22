import hashlib
import re
from urllib.parse import (
    parse_qsl,
    urlencode,
    urlsplit,
    urlunsplit,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_SOURCE_REGISTRY_VERSION = "1.0"
CAI_SOURCE_ID_VERSION = "1.0"

SOURCE_ID_PREFIX = "CAI-S-"

TRACKING_QUERY_KEYS = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
}


# ============================================================
# URL CANONICO
# ============================================================

def canonicalize_url(
    url: str,
) -> str:
    if not isinstance(
        url,
        str,
    ):
        raise ValueError(
            "URL CAI non stringa."
        )

    value = url.strip()

    if not value:
        raise ValueError(
            "URL CAI vuoto."
        )

    if not value.startswith(
        (
            "http://",
            "https://",
        )
    ):
        value = (
            "https://"
            + value
        )

    parsed = urlsplit(
        value
    )

    scheme = (
        parsed.scheme.lower()
        or "https"
    )

    if scheme not in {
        "http",
        "https",
    }:
        raise ValueError(
            f"Schema URL non supportato: "
            f"{scheme!r}"
        )

    host = (
        parsed.hostname
        or ""
    ).lower()

    if not host:
        raise ValueError(
            f"Host mancante nell'URL: "
            f"{url!r}"
        )

    if host.startswith(
        "www."
    ):
        host = host[4:]

    port = parsed.port

    if (
        port is not None
        and not (
            (
                scheme == "http"
                and port == 80
            )
            or (
                scheme == "https"
                and port == 443
            )
        )
    ):
        netloc = (
            f"{host}:{port}"
        )
    else:
        netloc = host

    path = (
        parsed.path
        or "/"
    )

    path = re.sub(
        r"/+",
        "/",
        path,
    )

    if (
        path != "/"
        and path.endswith("/")
    ):
        path = path.rstrip("/")

    query_items = []

    for key, value in parse_qsl(
        parsed.query,
        keep_blank_values=True,
    ):
        key_lower = (
            key.lower()
        )

        if (
            key_lower.startswith(
                "utm_"
            )
            or key_lower
            in TRACKING_QUERY_KEYS
        ):
            continue

        query_items.append(
            (
                key,
                value,
            )
        )

    query_items.sort()

    query = urlencode(
        query_items,
        doseq=True,
    )

    return urlunsplit(
        (
            scheme,
            netloc,
            path,
            query,
            "",
        )
    )


# ============================================================
# SOURCE ID STABILE
# ============================================================

def stable_cai_source_id(
    url: str,
) -> str:
    canonical_url = (
        canonicalize_url(
            url
        )
    )

    digest = hashlib.sha256(
        canonical_url.encode(
            "utf-8"
        )
    ).hexdigest()

    return (
        SOURCE_ID_PREFIX
        + digest[:20].upper()
    )


# ============================================================
# NORMALIZZAZIONE RISULTATO FONTE
# ============================================================

def normalize_cai_source(
    source: dict,
) -> dict:
    if not isinstance(
        source,
        dict,
    ):
        raise ValueError(
            "Fonte CAI non-oggetto."
        )

    url = source.get(
        "url"
    )

    canonical_url = (
        canonicalize_url(
            url
        )
    )

    source_id = (
        stable_cai_source_id(
            canonical_url
        )
    )

    title = (
        source.get(
            "title"
        )
        or source.get(
            "titolo"
        )
    )

    raw_content = (
        source.get(
            "raw_content"
        )
        or source.get(
            "content"
        )
        or ""
    )

    return {
        "source_id":
            source_id,

        "origine":
            "CAI",

        "url":
            url,

        "canonical_url":
            canonical_url,

        "titolo":
            title,

        "raw_content":
            raw_content,
    }


# ============================================================
# REGISTRY DETERMINISTICO
# ============================================================

def build_cai_source_registry(
    results: list[dict],
) -> list[dict]:
    if not isinstance(
        results,
        list,
    ):
        raise ValueError(
            "results CAI non è una lista."
        )

    by_url = {}

    for result in results:
        normalized = (
            normalize_cai_source(
                result
            )
        )

        canonical_url = (
            normalized[
                "canonical_url"
            ]
        )

        previous = (
            by_url.get(
                canonical_url
            )
        )

        if previous is None:
            by_url[
                canonical_url
            ] = normalized

            continue

        # Stessa fonte restituita più volte:
        # manteniamo deterministicamente il contenuto
        # più completo, senza creare un nuovo source_id.
        previous_content = str(
            previous.get(
                "raw_content"
            )
            or ""
        )

        new_content = str(
            normalized.get(
                "raw_content"
            )
            or ""
        )

        if (
            len(
                new_content
            )
            > len(
                previous_content
            )
        ):
            previous[
                "raw_content"
            ] = new_content

        if (
            not previous.get(
                "titolo"
            )
            and normalized.get(
                "titolo"
            )
        ):
            previous[
                "titolo"
            ] = normalized[
                "titolo"
            ]

    registry = list(
        by_url.values()
    )

    registry.sort(
        key=lambda item: (
            item[
                "source_id"
            ],
            item[
                "canonical_url"
            ],
        )
    )

    validate_cai_source_registry(
        registry
    )

    return registry


# ============================================================
# VALIDAZIONE
# ============================================================

def validate_cai_source_registry(
    registry: list[dict],
) -> list[str]:
    errors = []

    if not isinstance(
        registry,
        list,
    ):
        return [
            "Registry CAI non è una lista."
        ]

    seen_ids = {}
    seen_urls = set()

    for index, source in enumerate(
        registry,
        start=1,
    ):
        prefix = (
            f"Fonte {index}"
        )

        if not isinstance(
            source,
            dict,
        ):
            errors.append(
                f"{prefix}: non-oggetto."
            )
            continue

        source_id = source.get(
            "source_id"
        )

        canonical_url = source.get(
            "canonical_url"
        )

        origine = source.get(
            "origine"
        )

        if origine != "CAI":
            errors.append(
                f"{prefix}: origine "
                f"non CAI."
            )

        if not isinstance(
            canonical_url,
            str,
        ):
            errors.append(
                f"{prefix}: "
                "canonical_url mancante."
            )
            continue

        try:
            expected_url = (
                canonicalize_url(
                    canonical_url
                )
            )
        except Exception as exc:
            errors.append(
                f"{prefix}: URL canonico "
                f"non valido: {exc}"
            )
            continue

        if (
            expected_url
            != canonical_url
        ):
            errors.append(
                f"{prefix}: canonical_url "
                "non realmente canonico."
            )

        expected_id = (
            stable_cai_source_id(
                canonical_url
            )
        )

        if (
            source_id
            != expected_id
        ):
            errors.append(
                f"{prefix}: source_id "
                "non coerente con URL."
            )

        if (
            canonical_url
            in seen_urls
        ):
            errors.append(
                f"{prefix}: URL canonico "
                "duplicato."
            )

        seen_urls.add(
            canonical_url
        )

        if source_id in seen_ids:
            if (
                seen_ids[
                    source_id
                ]
                != canonical_url
            ):
                errors.append(
                    f"{prefix}: collisione "
                    f"source_id {source_id!r}."
                )

        else:
            seen_ids[
                source_id
            ] = canonical_url

    if errors:
        raise RuntimeError(
            "Registry fonti CAI non valido:\n- "
            + "\n- ".join(
                errors
            )
        )

    return []


# ============================================================
# IDS
# ============================================================

def cai_source_ids(
    registry: list[dict],
) -> set[str]:
    return {
        source[
            "source_id"
        ]
        for source in registry
        if isinstance(
            source,
            dict,
        )
        and isinstance(
            source.get(
                "source_id"
            ),
            str,
        )
    }