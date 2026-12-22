import re

from pipeline.cai_country_lexicon import (
    build_country_lexicon,
    normalize_country_text,
    stable_cai_country_id,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_COUNTRY_SEGMENTER_VERSION = "1.0"


# ============================================================
# ESITI
# ============================================================

RISOLTO_DETERMINISTICAMENTE = (
    "RISOLTO_DETERMINISTICAMENTE"
)

DA_RISOLVERE_SEMANTICAMENTE = (
    "DA_RISOLVERE_SEMANTICAMENTE"
)

ERRORE_STRUTTURALE = (
    "ERRORE_STRUTTURALE"
)


VALID_OUTCOMES = {
    RISOLTO_DETERMINISTICAMENTE,
    DA_RISOLVERE_SEMANTICAMENTE,
    ERRORE_STRUTTURALE,
}


# ============================================================
# CONTINENTI
# ============================================================

CONTINENTS = {
    "AFRICA",
    "AMERICA",
    "ASIA",
    "EUROPA",
    "OCEANIA",
}


CONTINENT_PATTERN = re.compile(
    r"\*\*\s*"
    r"(AFRICA|AMERICA|ASIA|EUROPA|OCEANIA)"
    r"\s*\*\*",
    flags=re.IGNORECASE,
)


# ============================================================
# MARKER CAI
# ============================================================

RELATION_MARKERS = {
    "A",
    "O",
    "R",
    "S",
    "X",
}

ACCREDITATION_MARKER = "(*)"


# ============================================================
# TOKENIZZAZIONE
# ============================================================

def tokenize_country_section(
    text: str,
) -> list[str]:
    if not isinstance(
        text,
        str,
    ):
        raise ValueError(
            "Sezione Paesi non-stringa."
        )

    return [
        token
        for token in re.findall(
            r"\(\*\)|\S+",
            text,
        )
        if token.strip()
    ]


def is_special_token(
    token: str,
) -> bool:
    value = str(
        token or ""
    ).strip().upper()

    return (
        value == ACCREDITATION_MARKER
        or value in RELATION_MARKERS
    )


def normalized_token_parts(
    token: str,
) -> list[str]:
    if is_special_token(
        token
    ):
        return []

    normalized = normalize_country_text(
        token
    )

    if not normalized:
        return []

    return normalized.split()


# ============================================================
# INDICE ALIAS
# ============================================================

def build_alias_index(
    lexicon: dict,
) -> dict[str, list[tuple[tuple[str, ...], str]]]:
    alias_to_code = lexicon.get(
        "alias_to_code"
    )

    if not isinstance(
        alias_to_code,
        dict,
    ):
        raise RuntimeError(
            "Lessico privo di alias_to_code."
        )

    index = {}

    for alias, code in alias_to_code.items():
        words = tuple(
            str(alias).split()
        )

        if not words:
            continue

        first = words[0]

        index.setdefault(
            first,
            []
        ).append(
            (
                words,
                code,
            )
        )

    # Longest-match first:
    # "repubblica democratica del congo"
    # deve essere provato prima di eventuali forme più corte.
    for first in index:
        index[first].sort(
            key=lambda item: (
                -len(
                    item[0]
                ),
                item[0],
                item[1],
            )
        )

    return index


# ============================================================
# MATCH DI UN PAESE
# ============================================================

def match_country_at(
    tokens: list[str],
    start_index: int,
    alias_index: dict,
) -> dict | None:
    if (
        start_index < 0
        or start_index >= len(
            tokens
        )
    ):
        return None

    if is_special_token(
        tokens[start_index]
    ):
        return None

    first_parts = normalized_token_parts(
        tokens[start_index]
    )

    if not first_parts:
        return None

    first_word = first_parts[0]

    candidates = alias_index.get(
        first_word,
        [],
    )

    for alias_words, country_code in candidates:
        collected = []
        raw_end = None

        for raw_index in range(
            start_index,
            len(tokens),
        ):
            raw_token = tokens[
                raw_index
            ]

            if is_special_token(
                raw_token
            ):
                break

            parts = normalized_token_parts(
                raw_token
            )

            if not parts:
                break

            collected.extend(
                parts
            )

            if len(
                collected
            ) > len(
                alias_words
            ):
                break

            # Fail-fast se ciò che abbiamo raccolto
            # non è più prefisso dell'alias candidato.
            if tuple(
                collected
            ) != alias_words[
                :len(
                    collected
                )
            ]:
                break

            if tuple(
                collected
            ) == alias_words:
                raw_end = raw_index
                break

        if raw_end is not None:
            return {
                "country_code":
                    country_code,

                "raw_start":
                    start_index,

                "raw_end":
                    raw_end,
            }

    return None


# ============================================================
# SPLIT PER CONTINENTE
# ============================================================

def split_continent_sections(
    paesi_raw: str,
) -> tuple[list[dict], list[dict]]:
    if not isinstance(
        paesi_raw,
        str,
    ):
        raise ValueError(
            "paesi_raw non-stringa."
        )

    if not paesi_raw.strip():
        return (
            [],
            [],
        )

    matches = list(
        CONTINENT_PATTERN.finditer(
            paesi_raw
        )
    )

    if not matches:
        return (
            [],
            [
                {
                    "esito":
                        ERRORE_STRUTTURALE,

                    "motivo":
                        "Nessun continente riconosciuto.",

                    "testo_raw":
                        paesi_raw.strip(),
                }
            ],
        )

    errors = []

    prefix = paesi_raw[
        :matches[0].start()
    ].strip()

    if prefix:
        errors.append({
            "esito":
                ERRORE_STRUTTURALE,

            "motivo":
                "Testo presente prima del primo continente.",

            "testo_raw":
                prefix,
        })

    sections = []

    for index, match in enumerate(
        matches
    ):
        continent = (
            match.group(1)
            .strip()
            .upper()
        )

        if continent not in CONTINENTS:
            errors.append({
                "esito":
                    ERRORE_STRUTTURALE,

                "motivo":
                    f"Continente non valido: {continent}",

                "testo_raw":
                    match.group(0),
            })

            continue

        start = match.end()

        if (
            index + 1
            < len(matches)
        ):
            end = matches[
                index + 1
            ].start()

        else:
            end = len(
                paesi_raw
            )

        section_text = (
            paesi_raw[
                start:end
            ].strip()
        )

        sections.append({
            "continente":
                continent,

            "testo_raw":
                section_text,
        })

    return (
        sections,
        errors,
    )


# ============================================================
# SEGMENTAZIONE DI UNA SEZIONE
# ============================================================

def segment_country_section(
    section_text: str,
    continent: str,
    lexicon: dict,
    alias_index: dict,
) -> list[dict]:
    tokens = tokenize_country_section(
        section_text
    )

    segments = []

    index = 0

    while index < len(
        tokens
    ):
        matched = match_country_at(
            tokens,
            index,
            alias_index,
        )

        # ====================================================
        # CASO RISOLTO DETERMINISTICAMENTE
        # ====================================================

        if matched is not None:
            country_code = (
                matched[
                    "country_code"
                ]
            )

            raw_start = matched[
                "raw_start"
            ]

            raw_end = matched[
                "raw_end"
            ]

            country_tokens = tokens[
                raw_start:
                raw_end + 1
            ]

            cursor = raw_end + 1

            accreditation_required = False
            marker = ""

            if (
                cursor < len(tokens)
                and tokens[
                    cursor
                ].strip()
                == ACCREDITATION_MARKER
            ):
                accreditation_required = True
                cursor += 1

            if (
                cursor < len(tokens)
                and tokens[
                    cursor
                ].strip().upper()
                in RELATION_MARKERS
            ):
                marker = (
                    tokens[
                        cursor
                    ]
                    .strip()
                    .upper()
                )

                cursor += 1

            country = (
                lexicon[
                    "by_code"
                ][
                    country_code
                ]
            )

            evidence_tokens = tokens[
                raw_start:
                cursor
            ]

            segments.append({
                "esito":
                    RISOLTO_DETERMINISTICAMENTE,

                "continente":
                    continent,

                "country_code":
                    country_code,

                "country_id":
                    stable_cai_country_id(
                        country_code
                    ),

                "nome_canonico":
                    country[
                        "nome_canonico"
                    ],

                "nome_fonte":
                    " ".join(
                        country_tokens
                    ),

                "accreditamento_obbligatorio":
                    accreditation_required,

                "marker":
                    marker,

                "evidence_text":
                    " ".join(
                        evidence_tokens
                    ),
            })

            index = cursor
            continue

        # ====================================================
        # CASO NON RICONOSCIUTO:
        # NON INVENTIAMO.
        # Accumuliamo il testo fino al prossimo Paese
        # riconoscibile e lo demandiamo al resolver semantico.
        # ====================================================

        unresolved_start = index
        cursor = index + 1

        while cursor < len(
            tokens
        ):
            next_match = (
                match_country_at(
                    tokens,
                    cursor,
                    alias_index,
                )
            )

            if next_match is not None:
                break

            cursor += 1

        unresolved_tokens = tokens[
            unresolved_start:
            cursor
        ]

        unresolved_text = " ".join(
            unresolved_tokens
        ).strip()

        segments.append({
            "esito":
                DA_RISOLVERE_SEMANTICAMENTE,

            "continente":
                continent,

            "country_code":
                None,

            "country_id":
                None,

            "nome_canonico":
                None,

            "nome_fonte":
                unresolved_text,

            "accreditamento_obbligatorio":
                None,

            "marker":
                None,

            "evidence_text":
                unresolved_text,
        })

        index = cursor

    return segments


# ============================================================
# SEGMENTAZIONE COMPLETA CELLA PAESI
# ============================================================

def segment_country_cell(
    paesi_raw: str,
    lexicon: dict | None = None,
) -> dict:
    if lexicon is None:
        lexicon = (
            build_country_lexicon()
        )

    alias_index = (
        build_alias_index(
            lexicon
        )
    )

    sections, structural_errors = (
        split_continent_sections(
            paesi_raw
        )
    )

    segments = []

    for section in sections:
        segments.extend(
            segment_country_section(
                section_text=section[
                    "testo_raw"
                ],
                continent=section[
                    "continente"
                ],
                lexicon=lexicon,
                alias_index=alias_index,
            )
        )

    return {
        "segmenter_version":
            CAI_COUNTRY_SEGMENTER_VERSION,

        "segments":
            segments,

        "structural_errors":
            structural_errors,
    }


# ============================================================
# VALIDAZIONE OUTPUT
# ============================================================

def validate_segmented_country_cell(
    data: dict,
) -> list[str]:
    if not isinstance(
        data,
        dict,
    ):
        raise RuntimeError(
            "Output segmentatore non-oggetto."
        )

    if (
        data.get(
            "segmenter_version"
        )
        != CAI_COUNTRY_SEGMENTER_VERSION
    ):
        raise RuntimeError(
            "Versione segmentatore non valida."
        )

    segments = data.get(
        "segments"
    )

    structural_errors = data.get(
        "structural_errors"
    )

    if not isinstance(
        segments,
        list,
    ):
        raise RuntimeError(
            "segments non è una lista."
        )

    if not isinstance(
        structural_errors,
        list,
    ):
        raise RuntimeError(
            "structural_errors non è una lista."
        )

    for index, segment in enumerate(
        segments,
        start=1,
    ):
        if not isinstance(
            segment,
            dict,
        ):
            raise RuntimeError(
                f"Segmento {index} non-oggetto."
            )

        outcome = segment.get(
            "esito"
        )

        if outcome not in {
            RISOLTO_DETERMINISTICAMENTE,
            DA_RISOLVERE_SEMANTICAMENTE,
        }:
            raise RuntimeError(
                f"Segmento {index}: esito non valido."
            )

        continent = segment.get(
            "continente"
        )

        if continent not in CONTINENTS:
            raise RuntimeError(
                f"Segmento {index}: continente non valido."
            )

        evidence_text = segment.get(
            "evidence_text"
        )

        if (
            not isinstance(
                evidence_text,
                str,
            )
            or not evidence_text.strip()
        ):
            raise RuntimeError(
                f"Segmento {index}: evidence_text mancante."
            )

        if (
            outcome
            == RISOLTO_DETERMINISTICAMENTE
        ):
            country_code = (
                segment.get(
                    "country_code"
                )
            )

            country_id = (
                segment.get(
                    "country_id"
                )
            )

            if (
                not isinstance(
                    country_code,
                    str,
                )
                or len(
                    country_code
                ) != 2
            ):
                raise RuntimeError(
                    f"Segmento {index}: country_code non valido."
                )

            if (
                country_id
                != "CAI-P-"
                + country_code
            ):
                raise RuntimeError(
                    f"Segmento {index}: country_id incoerente."
                )

            if (
                segment.get(
                    "marker"
                )
                not in (
                    RELATION_MARKERS
                    | {""}
                )
            ):
                raise RuntimeError(
                    f"Segmento {index}: marker non valido."
                )

            if (
                segment.get(
                    "accreditamento_obbligatorio"
                )
                not in {
                    True,
                    False,
                }
            ):
                raise RuntimeError(
                    f"Segmento {index}: "
                    "accreditamento_obbligatorio non valido."
                )

        else:
            if (
                segment.get(
                    "country_code"
                )
                is not None
                or segment.get(
                    "country_id"
                )
                is not None
            ):
                raise RuntimeError(
                    f"Segmento {index}: "
                    "segmento semantico già associato a un Paese."
                )

    for index, error in enumerate(
        structural_errors,
        start=1,
    ):
        if not isinstance(
            error,
            dict,
        ):
            raise RuntimeError(
                f"Errore strutturale {index} non-oggetto."
            )

        if (
            error.get(
                "esito"
            )
            != ERRORE_STRUTTURALE
        ):
            raise RuntimeError(
                f"Errore strutturale {index}: esito non valido."
            )

    return []