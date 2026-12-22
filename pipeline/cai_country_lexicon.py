import re
import unicodedata

from babel import Locale


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_COUNTRY_LEXICON_VERSION = "1.3"

ITALIAN_LOCALE = "it"


# ============================================================
# ALIAS ISTITUZIONALI / STORICI CAI
# ============================================================
#
# Gli alias qui sotto non sono specifici di un ente.
# Servono esclusivamente a riconciliare denominazioni
# effettivamente usate nelle fonti CAI con il codice paese.
#
# Il nome canonico continua a provenire da Babel/CLDR.
# ============================================================

CAI_COUNTRY_ALIASES = {
    "RU": {
        "FEDERAZIONE RUSSA",
    },

    "CD": {
        "REPUBBLICA DEMOCRATICA DEL CONGO",
        "CONGO KINSHASA",
        "R.D. DEL CONGO",
        "RD DEL CONGO",
    },

    "CG": {
        "REPUBBLICA DEL CONGO",
        "CONGO BRAZZAVILLE",
        "R. DEL CONGO",
        "R DEL CONGO",
    },

    "CN": {
        "REPUBBLICA POPOLARE CINESE",
    },

    "CR": {
        "COSTARICA",
    },

    "US": {
        "STATI UNITI D'AMERICA",
        "STATI UNITI D’AMERICA",
        "STATI UNITI AMERICA",
    },

    "CI": {
        "COSTA D'AVORIO",
        "COSTA D’AVORIO",
    },

    "CZ": {
        "REPUBBLICA CECA",
    },

    # Varianti linguistiche / ortografiche non specifiche di ente.
    # Sono forme correnti o storicamente frequenti nelle fonti
    # italiane/istituzionali e vengono usate solo per identity matching.
    "MD": {
        "MOLDOVA",
    },

    "BA": {
        "BOSNIA",
        "BOSNIA ERZEGOVINA",
        "BOSNIA-ERZEGOVINA",
    },

    "KE": {
        "KENIA",
    },

    "KZ": {
        "KAZAKHSTAN",
        "KAZAKSTAN",
    },

    "KH": {
        "CAMBODIA",
    },

    "SV": {
        "SALVADOR",
    },

    "AZ": {
        "AZERBAIJAN",
    },

    "DO": {
        "REP DOMINICANA",
        "REP. DOMINICANA",
    },

    "KG": {
        "KYRGISTAN",
        "KYRGYZSTAN",
        "KIRGIZISTAN",
    },
}


# ============================================================
# NORMALIZZAZIONE
# ============================================================

def normalize_country_text(
    value: str,
) -> str:
    if not isinstance(
        value,
        str,
    ):
        raise ValueError(
            "Nome paese non-stringa."
        )

    text = unicodedata.normalize(
        "NFKD",
        value,
    )

    text = "".join(
        char
        for char in text
        if not unicodedata.combining(
            char
        )
    )

    text = (
        text
        .replace("’", "'")
        .replace("‘", "'")
        .replace("`", "'")
        .replace("–", "-")
        .replace("—", "-")
        .casefold()
    )

    text = re.sub(
        r"[^a-z0-9]+",
        " ",
        text,
    )

    return re.sub(
        r"\s+",
        " ",
        text,
    ).strip()


# ============================================================
# TERRITORI BABEL
# ============================================================

def load_italian_territories() -> dict[str, str]:
    locale = Locale(
        ITALIAN_LOCALE
    )

    result = {}

    for code, name in locale.territories.items():
        code = str(
            code
        ).upper()

        if (
            len(code) != 2
            or not code.isalpha()
        ):
            continue

        if (
            not isinstance(
                name,
                str,
            )
            or not name.strip()
        ):
            continue

        result[
            code
        ] = name.strip()

    return result


# ============================================================
# COSTRUZIONE LESSICO
# ============================================================

def build_country_lexicon() -> dict:
    territories = (
        load_italian_territories()
    )

    by_code = {}
    alias_to_code = {}

    for code in sorted(
        territories
    ):
        canonical_name = (
            territories[
                code
            ]
        )

        aliases = {
            canonical_name,
        }

        aliases.update(
            CAI_COUNTRY_ALIASES.get(
                code,
                set(),
            )
        )

        normalized_aliases = set()

        for alias in aliases:
            normalized = (
                normalize_country_text(
                    alias
                )
            )

            if not normalized:
                raise RuntimeError(
                    f"Alias vuoto per {code}."
                )

            previous = (
                alias_to_code.get(
                    normalized
                )
            )

            if (
                previous is not None
                and previous != code
            ):
                raise RuntimeError(
                    "Collisione alias paese: "
                    f"{alias!r} => "
                    f"{previous}/{code}"
                )

            alias_to_code[
                normalized
            ] = code

            normalized_aliases.add(
                normalized
            )

        by_code[
            code
        ] = {
            "country_code":
                code,

            "nome_canonico":
                canonical_name,

            "aliases_normalizzati":
                sorted(
                    normalized_aliases
                ),
        }

    missing_codes = sorted(
        set(
            CAI_COUNTRY_ALIASES
        )
        - set(
            by_code
        )
    )

    if missing_codes:
        raise RuntimeError(
            "Codici alias CAI non presenti "
            "in Babel: "
            + ", ".join(
                missing_codes
            )
        )

    return {
        "version":
            CAI_COUNTRY_LEXICON_VERSION,

        "by_code":
            by_code,

        "alias_to_code":
            alias_to_code,
    }


# ============================================================
# RISOLUZIONE
# ============================================================

def resolve_country_name(
    value: str,
    lexicon: dict | None = None,
) -> dict | None:
    if lexicon is None:
        lexicon = (
            build_country_lexicon()
        )

    normalized = (
        normalize_country_text(
            value
        )
    )

    code = (
        lexicon[
            "alias_to_code"
        ].get(
            normalized
        )
    )

    if code is None:
        return None

    country = (
        lexicon[
            "by_code"
        ][
            code
        ]
    )

    return {
        "country_code":
            code,

        "nome_canonico":
            country[
                "nome_canonico"
            ],

        "nome_input":
            str(
                value
            ).strip(),

        "nome_normalizzato":
            normalized,
    }


# ============================================================
# LISTE DI PAESI
# ============================================================

COUNTRY_LIST_RESOLUTION_VERSION = "1.0"

_COUNTRY_LIST_SPLIT_RE = re.compile(
    r"\s*(?:,|;|\||\r?\n)\s*"
)


def split_country_name_list(
    value: str,
) -> list[str]:
    """
    Atomizza esclusivamente il campo identità-Paese quando contiene
    separatori espliciti. Non effettua alcuna risoluzione semantica.
    """
    if not isinstance(
        value,
        str,
    ):
        raise ValueError(
            "Nome/lista paese non-stringa."
        )

    raw = value.strip()

    if not raw:
        return []

    return [
        part.strip()
        for part in _COUNTRY_LIST_SPLIT_RE.split(
            raw
        )
        if part.strip()
    ]


def resolve_country_name_list(
    value: str,
    lexicon: dict | None = None,
) -> list[dict] | None:
    """
    Risolve deterministicamente una singola denominazione Paese oppure
    una lista testuale di Paesi.

    Una stringa multi-Paese viene atomizzata SOLO se:
    - contiene almeno due segmenti separati da virgola, punto e virgola,
      pipe o newline;
    - ogni segmento è risolvibile univocamente dal lessico corrente.

    Se anche un solo segmento non è risolvibile, ritorna None: nessuna
    atomizzazione parziale e nessuna inferenza.
    """
    if not isinstance(
        value,
        str,
    ):
        raise ValueError(
            "Nome/lista paese non-stringa."
        )

    raw = value.strip()

    if not raw:
        return None

    if lexicon is None:
        lexicon = (
            build_country_lexicon()
        )

    direct = resolve_country_name(
        raw,
        lexicon,
    )

    if direct is not None:
        return [
            direct
        ]

    parts = split_country_name_list(
        raw
    )

    if len(
        parts
    ) < 2:
        return None

    resolved = []
    seen_codes = set()

    for part in parts:
        item = resolve_country_name(
            part,
            lexicon,
        )

        if item is None:
            return None

        code = item[
            "country_code"
        ]

        if code in seen_codes:
            continue

        seen_codes.add(
            code
        )
        resolved.append(
            item
        )

    if len(
        resolved
    ) < 2:
        return None

    return resolved


# ============================================================
# ID STABILE PAESE
# ============================================================

def stable_cai_country_id(
    country_code: str,
) -> str:
    code = str(
        country_code or ""
    ).strip().upper()

    if (
        len(code) != 2
        or not code.isalpha()
    ):
        raise ValueError(
            "country_code non valido: "
            f"{country_code!r}"
        )

    lexicon = (
        build_country_lexicon()
    )

    if code not in lexicon[
        "by_code"
    ]:
        raise ValueError(
            "country_code non presente "
            f"nel lessico: {code}"
        )

    return (
        "CAI-P-"
        + code
    )


# ============================================================
# VALIDAZIONE
# ============================================================

def validate_country_lexicon(
    lexicon: dict,
) -> list[str]:
    if not isinstance(
        lexicon,
        dict,
    ):
        raise RuntimeError(
            "Lessico paesi non-oggetto."
        )

    if (
        lexicon.get(
            "version"
        )
        != CAI_COUNTRY_LEXICON_VERSION
    ):
        raise RuntimeError(
            "Versione lessico paesi "
            "non valida."
        )

    by_code = lexicon.get(
        "by_code"
    )

    alias_to_code = lexicon.get(
        "alias_to_code"
    )

    if not isinstance(
        by_code,
        dict,
    ):
        raise RuntimeError(
            "by_code non valido."
        )

    if not isinstance(
        alias_to_code,
        dict,
    ):
        raise RuntimeError(
            "alias_to_code non valido."
        )

    seen_aliases = set()

    for code, country in by_code.items():
        if (
            not isinstance(
                code,
                str,
            )
            or len(code) != 2
            or not code.isalpha()
            or code != code.upper()
        ):
            raise RuntimeError(
                f"Codice paese non valido: {code!r}"
            )

        if not isinstance(
            country,
            dict,
        ):
            raise RuntimeError(
                f"Record paese {code} non valido."
            )

        if (
            country.get(
                "country_code"
            )
            != code
        ):
            raise RuntimeError(
                f"country_code incoerente: {code}"
            )

        nome_canonico = (
            country.get(
                "nome_canonico"
            )
        )

        if (
            not isinstance(
                nome_canonico,
                str,
            )
            or not nome_canonico.strip()
        ):
            raise RuntimeError(
                f"Nome canonico mancante: {code}"
            )

        aliases = country.get(
            "aliases_normalizzati"
        )

        if (
            not isinstance(
                aliases,
                list,
            )
            or not aliases
        ):
            raise RuntimeError(
                f"Alias mancanti: {code}"
            )

        for alias in aliases:
            if (
                not isinstance(
                    alias,
                    str,
                )
                or not alias
            ):
                raise RuntimeError(
                    f"Alias non valido: {code}"
                )

            if alias in seen_aliases:
                raise RuntimeError(
                    "Alias duplicato nel "
                    f"registry: {alias}"
                )

            seen_aliases.add(
                alias
            )

            if (
                alias_to_code.get(
                    alias
                )
                != code
            ):
                raise RuntimeError(
                    "alias_to_code incoerente "
                    f"per {alias!r}"
                )

    if (
        set(
            alias_to_code
        )
        != seen_aliases
    ):
        raise RuntimeError(
            "alias_to_code contiene "
            "alias non presenti in by_code."
        )

    return []