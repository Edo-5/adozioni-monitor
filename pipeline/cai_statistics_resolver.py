import re
import unicodedata
from collections import defaultdict

from pipeline.cai_country_lexicon import (
    CAI_COUNTRY_LEXICON_VERSION,
    build_country_lexicon,
    normalize_country_text,
    resolve_country_name as resolve_country_lexicon_name,
    stable_cai_country_id,
    validate_country_lexicon,
)

from pipeline.cai_country_registry import (
    validate_cai_country_registry,
)

from pipeline.cai_entity_registry import (
    canonical_entity_key,
    validate_cai_entity_registry,
)

from pipeline.cai_statistics_fetch import (
    DIMENSION_ENTE,
    DIMENSION_PAESE,
)

from pipeline.cai_statistics_parser import (
    CAI_STATISTICS_PARSER_VERSION,
    validate_parsed_statistics_dimension,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_STATISTICS_RESOLVER_VERSION = "1.2"
CAI_STATISTICS_ENTITY_ALIASES_VERSION = "1.0"

RESOLUTION_EXACT = "EXACT"
RESOLUTION_UNIQUE_VARIANT = "UNIQUE_VARIANT"
RESOLUTION_UNIQUE_ACRONYM = "UNIQUE_ACRONYM"
RESOLUTION_UNIQUE_TOKEN = "UNIQUE_TOKEN"
RESOLUTION_UNIQUE_ABBREVIATION = "UNIQUE_ABBREVIATION"

RESOLUTION_DOCUMENTED_ALIAS = "DOCUMENTED_ALIAS"
RESOLUTION_DOCUMENTED_REDIRECT = "DOCUMENTED_REDIRECT"

RESOLUTION_LEXICON_EXACT = "LEXICON_EXACT"
RESOLUTION_LEXICON_PARTIAL = "LEXICON_PARTIAL"
RESOLUTION_LEXICON_FUZZY = "LEXICON_FUZZY"

RESOLUTION_UNASSIGNED = "UNASSIGNED"
RESOLUTION_UNRESOLVED = "UNRESOLVED"
RESOLUTION_AMBIGUOUS = "AMBIGUOUS"

QUEUE_ENTITY = "ENTITY"
QUEUE_COUNTRY = "COUNTRY"


# ============================================================
# ALIAS ENTE DOCUMENTATI CAI
# ============================================================
#
# Questi NON sono trucchi di matching.
#
# Sono denominazioni/acronimi storicamente documentati
# nelle pubblicazioni CAI.
#
# Il target è sempre una entity_key del registry CAI
# corrente. Se il target non esiste, il resolver fallisce:
# nessun alias viene applicato silenziosamente.
# ============================================================

CAI_STATISTICS_ENTITY_ALIASES = {
    "anpas": {
        "target_entity_key":
            "associazionenazionalepubblicheassistenzeodv",

        "evidence_kind":
            "CAI_DOCUMENTED_ACRONYM",
    },

    "bambarco": {
        "target_entity_key":
            (
                "ibambinidellarcobaleno"
                "organizzazionedivolontariato"
            ),

        "evidence_kind":
            "CAI_DOCUMENTED_HISTORICAL_NAME",
    },

    "nadia": {
        "target_entity_key":
            (
                "nuovaassociazionedigenitori"
                "insiemeperladozioneodv"
            ),

        "evidence_kind":
            "CAI_DOCUMENTED_ACRONYM",
    },

    "nova": {
        "target_entity_key":
            (
                "nuoviorizzontipervivereladozione"
                "organizzazionedivolontariato"
            ),

        "evidence_kind":
            "CAI_DOCUMENTED_ACRONYM",
    },
}


# ============================================================
# NORMALIZZAZIONE BASE
# ============================================================

def normalize_unicode_text(
    value,
) -> str:
    text = str(
        value
        or ""
    )

    text = unicodedata.normalize(
        "NFKC",
        text,
    )

    return (
        text
        .replace("\xa0", " ")
        .replace("\u200b", "")
        .replace("’", "'")
        .replace("‘", "'")
        .replace("`", "'")
        .replace("–", "-")
        .replace("—", "-")
        .strip()
    )


def ascii_fold(
    value,
) -> str:
    text = normalize_unicode_text(
        value
    )

    text = unicodedata.normalize(
        "NFKD",
        text,
    )

    result = []

    for char in text:
        if not unicodedata.combining(
            char
        ):
            result.append(
                char
            )

    return "".join(
        result
    ).casefold()


# ============================================================
# TOKEN
# ============================================================

ENTITY_STOPWORDS = {
    "a",
    "al",
    "alla",
    "alle",
    "allo",
    "con",
    "d",
    "da",
    "dal",
    "dalla",
    "dalle",
    "de",
    "dei",
    "del",
    "della",
    "delle",
    "dello",
    "di",
    "e",
    "ed",
    "i",
    "il",
    "in",
    "l",
    "la",
    "le",
    "lo",
    "per",
}

ENTITY_LEGAL_SUFFIXES = {
    "aps",
    "ets",
    "odv",
    "onlus",
}

COUNTRY_STOPWORDS = {
    "di",
    "del",
    "della",
    "dello",
    "dei",
    "degli",
    "delle",
    "la",
    "il",
    "lo",
    "le",
    "i",
    "gli",
    "the",
    "of",
}


def basic_tokens(
    value,
) -> list[str]:
    text = ascii_fold(
        value
    )

    text = re.sub(
        r"\([^)]*\)",
        " ",
        text,
    )

    text = re.sub(
        r"[^a-z0-9]+",
        " ",
        text,
    )

    return [
        token
        for token in text.split()
        if token
    ]


def entity_tokens(
    value,
) -> list[str]:
    result = []

    for token in basic_tokens(
        value
    ):
        if token in ENTITY_STOPWORDS:
            continue

        if token in ENTITY_LEGAL_SUFFIXES:
            continue

        result.append(
            token
        )

    return result


def country_tokens(
    value,
) -> list[str]:
    replacements = {
        "rep":
            "repubblica",

        "repub":
            "repubblica",

        "dem":
            "democratica",

        "democr":
            "democratica",

        "fed":
            "federazione",
    }

    result = []

    for token in basic_tokens(
        value
    ):
        token = replacements.get(
            token,
            token,
        )

        if token in COUNTRY_STOPWORDS:
            continue

        result.append(
            token
        )

    return result


# ============================================================
# VARIANTI ENTE
# ============================================================

def strip_parenthetical_notes(
    value: str,
) -> str:
    return re.sub(
        r"\([^)]*\)",
        " ",
        normalize_unicode_text(
            value
        ),
    ).strip()


def strip_legal_suffixes(
    value: str,
) -> str:
    text = normalize_unicode_text(
        value
    )

    pattern = (
        r"(?:\s+|[-,;/]+\s*)"
        r"(?:ets|onlus|odv|aps)"
        r"\s*$"
    )

    previous = None

    while previous != text:
        previous = text

        text = re.sub(
            pattern,
            "",
            text,
            flags=re.IGNORECASE,
        ).strip()

    return text


def strip_dash_qualifier(
    value: str,
) -> str:
    text = normalize_unicode_text(
        value
    )

    match = re.match(
        r"^(.+?)\s+-\s+.+$",
        text,
    )

    if match is None:
        return text

    return match.group(
        1
    ).strip()


def strip_trailing_organization_descriptor(
    value: str,
) -> str:
    text = ascii_fold(
        value
    )

    patterns = (
        r"\borganizzazione\s+di\s+volontariato\s*$",
        r"\bassociazione\s+di\s+promozione\s+sociale\s*$",
        r"\bsocieta\s+cooperativa\s+sociale\s*$",
        r"\bente\s+del\s+terzo\s+settore\s*$",
    )

    previous = None

    while previous != text:
        previous = text

        for pattern in patterns:
            text = re.sub(
                pattern,
                "",
                text,
            ).strip()

    return text


def entity_text_variants(
    value: str,
) -> set[str]:
    source = normalize_unicode_text(
        value
    )

    if not source:
        return set()

    variants = {
        source,
    }

    without_parentheses = (
        strip_parenthetical_notes(
            source
        )
    )

    if without_parentheses:
        variants.add(
            without_parentheses
        )

    for current in list(
        variants
    ):
        stripped = strip_legal_suffixes(
            current
        )

        if stripped:
            variants.add(
                stripped
            )

    for current in list(
        variants
    ):
        stripped = strip_dash_qualifier(
            current
        )

        if stripped:
            variants.add(
                stripped
            )

    for current in list(
        variants
    ):
        stripped = strip_legal_suffixes(
            current
        )

        if stripped:
            variants.add(
                stripped
            )

    return variants


def entity_key_variants(
    value: str,
) -> set[str]:
    result = set()

    for variant in entity_text_variants(
        value
    ):
        try:
            key = canonical_entity_key(
                variant
            )

        except Exception:
            continue

        if key:
            result.add(
                key
            )

    return result


# ============================================================
# ACRONIMI ENTE
# ============================================================

def extract_explicit_acronyms(
    value: str,
) -> set[str]:
    text = normalize_unicode_text(
        value
    )

    result = set()

    # C.I.F.A. / A.I.A.U. / AI.BI.
    for match in re.finditer(
        r"\b(?:[A-Za-z]{1,3}\.){2,}",
        text,
    ):
        compact = re.sub(
            r"[^A-Za-z0-9]+",
            "",
            match.group(
                0
            ),
        ).casefold()

        if len(compact) >= 2:
            result.add(
                compact
            )

    # (SRAI), (AMI), (APS)
    for match in re.finditer(
        r"\(([A-Za-z][A-Za-z0-9.]{1,12})\)",
        text,
    ):
        compact = re.sub(
            r"[^A-Za-z0-9]+",
            "",
            match.group(
                1
            ),
        ).casefold()

        if (
            len(compact) >= 2
            and compact
            not in ENTITY_LEGAL_SUFFIXES
        ):
            result.add(
                compact
            )

    return result


def full_name_acronyms(
    value: str,
) -> set[str]:
    result = set()

    for variant in entity_text_variants(
        value
    ):
        cleaned = (
            strip_trailing_organization_descriptor(
                variant
            )
        )

        tokens = entity_tokens(
            cleaned
        )

        if len(tokens) < 2:
            continue

        acronym = "".join(
            token[0]
            for token in tokens
            if token
        )

        if 2 <= len(acronym) <= 12:
            result.add(
                acronym
            )

    return result


# ============================================================
# REDIRECT DOCUMENTATI NEL TESTO
# ============================================================

def extract_entity_redirect_target(
    value: str,
) -> str | None:
    text = normalize_unicode_text(
        value
    )

    patterns = (
        (
            r"\("
            r"(?:ora\s+)?"
            r"(?:accorpato|incorporato)"
            r"\s+in\s+"
            r"([^)]+)"
            r"\)"
        ),
    )

    for pattern in patterns:
        match = re.search(
            pattern,
            text,
            flags=re.IGNORECASE,
        )

        if match is not None:
            target = (
                match.group(
                    1
                )
                .strip()
            )

            if target:
                return target

    return None


# ============================================================
# MATCH TOKEN
# ============================================================

def tokens_are_ordered_prefixes(
    short_tokens: list[str],
    long_tokens: list[str],
) -> bool:
    if not short_tokens:
        return False

    if not long_tokens:
        return False

    if (
        len(short_tokens) == 1
        and len(
            short_tokens[
                0
            ]
        ) < 4
    ):
        return False

    long_index = 0

    for short_token in short_tokens:
        found = False

        while long_index < len(
            long_tokens
        ):
            long_token = long_tokens[
                long_index
            ]

            long_index += 1

            if long_token.startswith(
                short_token
            ):
                found = True
                break

        if not found:
            return False

    return True


# ============================================================
# NOMI UFFICIALI ENTI
# ============================================================

def entity_source_names(
    entity: dict,
) -> set[str]:
    names = set()

    canonical_name = (
        entity.get(
            "nome_canonico"
        )
    )

    if (
        isinstance(
            canonical_name,
            str,
        )
        and canonical_name.strip()
    ):
        names.add(
            canonical_name.strip()
        )

    aliases = entity.get(
        "aliases"
    )

    if isinstance(
        aliases,
        list,
    ):
        for alias in aliases:
            if (
                isinstance(
                    alias,
                    str,
                )
                and alias.strip()
            ):
                names.add(
                    alias.strip()
                )

    source_records = entity.get(
        "source_records"
    )

    if isinstance(
        source_records,
        list,
    ):
        for record in source_records:
            if not isinstance(
                record,
                dict,
            ):
                continue

            name = record.get(
                "nome_fonte"
            )

            if (
                isinstance(
                    name,
                    str,
                )
                and name.strip()
            ):
                names.add(
                    name.strip()
                )

    return names


# ============================================================
# INDICE ENTI
# ============================================================

def build_entity_resolution_index(
    entities: list[dict],
) -> dict:
    validate_cai_entity_registry(
        entities
    )

    exact = {}
    variants = defaultdict(
        set
    )
    acronyms = defaultdict(
        set
    )
    standalone_tokens = defaultdict(
        set
    )

    tokens_by_id = {}
    by_id = {}

    for entity in entities:
        entity_id = entity[
            "entity_id"
        ]

        entity_key = entity[
            "entity_key"
        ]

        if entity_id in by_id:
            raise RuntimeError(
                "entity_id duplicato."
            )

        if entity_key in exact:
            raise RuntimeError(
                "entity_key duplicata."
            )

        by_id[
            entity_id
        ] = entity

        exact[
            entity_key
        ] = entity_id

        token_sets = []

        for name in entity_source_names(
            entity
        ):
            for key in entity_key_variants(
                name
            ):
                variants[
                    key
                ].add(
                    entity_id
                )

            name_acronyms = set()

            name_acronyms.update(
                extract_explicit_acronyms(
                    name
                )
            )

            name_acronyms.update(
                full_name_acronyms(
                    name
                )
            )

            for acronym in name_acronyms:
                acronyms[
                    acronym
                ].add(
                    entity_id
                )

            tokens = entity_tokens(
                name
            )

            if tokens:
                token_sets.append(
                    tokens
                )

            for token in tokens:
                if len(token) >= 3:
                    standalone_tokens[
                        token
                    ].add(
                        entity_id
                    )

        tokens_by_id[
            entity_id
        ] = token_sets

    documented_aliases = {}

    for alias_key, alias_record in (
        CAI_STATISTICS_ENTITY_ALIASES.items()
    ):
        if not isinstance(
            alias_record,
            dict,
        ):
            raise RuntimeError(
                "Alias statistico ente "
                "non-oggetto."
            )

        target_key = alias_record.get(
            "target_entity_key"
        )

        if (
            not isinstance(
                target_key,
                str,
            )
            or not target_key
        ):
            raise RuntimeError(
                "Alias statistico ente "
                "senza target_entity_key."
            )

        target_id = exact.get(
            target_key
        )

        if target_id is None:
            raise RuntimeError(
                "Alias statistico ente "
                "riferisce entity_key "
                "inesistente: "
                f"{alias_key} -> {target_key}"
            )

        documented_aliases[
            alias_key
        ] = {
            "entity_id":
                target_id,

            "evidence_kind":
                alias_record.get(
                    "evidence_kind"
                ),
        }

    return {
        "exact":
            exact,

        "variants": {
            key:
                sorted(
                    values
                )
            for key, values
            in variants.items()
        },

        "acronyms": {
            key:
                sorted(
                    values
                )
            for key, values
            in acronyms.items()
        },

        "standalone_tokens": {
            key:
                sorted(
                    values
                )
            for key, values
            in standalone_tokens.items()
        },

        "tokens_by_id":
            tokens_by_id,

        "documented_aliases":
            documented_aliases,

        "by_id":
            by_id,
    }


# ============================================================
# RISULTATI ENTE
# ============================================================

def successful_entity_result(
    *,
    status: str,
    entity_id: str,
    normalized_key: str,
    evidence_kind: str | None = None,
    redirect_target_raw: str | None = None,
) -> dict:
    return {
        "status":
            status,

        "entity_id":
            entity_id,

        "normalized_key":
            normalized_key,

        "candidate_ids":
            [
                entity_id
            ],

        "evidence_kind":
            evidence_kind,

        "redirect_target_raw":
            redirect_target_raw,
    }


def unresolved_entity_result(
    *,
    status: str,
    normalized_key: str,
    candidate_ids: list[str],
) -> dict:
    return {
        "status":
            status,

        "entity_id":
            None,

        "normalized_key":
            normalized_key,

        "candidate_ids":
            list(
                candidate_ids
            ),

        "evidence_kind":
            None,

        "redirect_target_raw":
            None,
    }


# ============================================================
# RISOLUZIONE ENTE BASE
# ============================================================

def resolve_entity_without_redirect(
    value: str,
    entity_index: dict,
) -> dict:
    raw = normalize_unicode_text(
        value
    )

    if not raw:
        raise RuntimeError(
            "Nome ente statistico vuoto."
        )

    raw_key = canonical_entity_key(
        raw
    )

    # --------------------------------------------------------
    # 1. Alias CAI documentato
    # --------------------------------------------------------

    documented = entity_index[
        "documented_aliases"
    ].get(
        raw_key
    )

    if documented is not None:
        return successful_entity_result(
            status=RESOLUTION_DOCUMENTED_ALIAS,
            entity_id=(
                documented[
                    "entity_id"
                ]
            ),
            normalized_key=raw_key,
            evidence_kind=(
                documented[
                    "evidence_kind"
                ]
            ),
        )

    # --------------------------------------------------------
    # 2. entity_key esatta
    # --------------------------------------------------------

    exact_id = entity_index[
        "exact"
    ].get(
        raw_key
    )

    if exact_id is not None:
        return successful_entity_result(
            status=RESOLUTION_EXACT,
            entity_id=exact_id,
            normalized_key=raw_key,
        )

    # --------------------------------------------------------
    # 3. Varianti strutturali
    # --------------------------------------------------------

    candidates = set()

    for variant_key in (
        entity_key_variants(
            raw
        )
    ):
        for entity_id in (
            entity_index[
                "variants"
            ].get(
                variant_key,
                [],
            )
        ):
            candidates.add(
                entity_id
            )

    if len(candidates) == 1:
        entity_id = sorted(
            candidates
        )[0]

        return successful_entity_result(
            status=RESOLUTION_UNIQUE_VARIANT,
            entity_id=entity_id,
            normalized_key=raw_key,
        )

    if len(candidates) > 1:
        return unresolved_entity_result(
            status=RESOLUTION_AMBIGUOUS,
            normalized_key=raw_key,
            candidate_ids=sorted(
                candidates
            ),
        )

    # --------------------------------------------------------
    # 4. Acronimo esplicito / acronimo completo
    # --------------------------------------------------------

    acronym_candidates = set()

    raw_acronyms = {
        raw_key,
    }

    raw_acronyms.update(
        extract_explicit_acronyms(
            raw
        )
    )

    raw_acronyms.update(
        full_name_acronyms(
            raw
        )
    )

    for acronym in raw_acronyms:
        for entity_id in (
            entity_index[
                "acronyms"
            ].get(
                acronym,
                [],
            )
        ):
            acronym_candidates.add(
                entity_id
            )

    if len(
        acronym_candidates
    ) == 1:
        entity_id = sorted(
            acronym_candidates
        )[0]

        return successful_entity_result(
            status=RESOLUTION_UNIQUE_ACRONYM,
            entity_id=entity_id,
            normalized_key=raw_key,
        )

    if len(
        acronym_candidates
    ) > 1:
        return unresolved_entity_result(
            status=RESOLUTION_AMBIGUOUS,
            normalized_key=raw_key,
            candidate_ids=sorted(
                acronym_candidates
            ),
        )

    # --------------------------------------------------------
    # 5. Token autonomo univoco
    #
    # A.V.S.I. -> token AVSI contenuto nel nome ufficiale.
    # --------------------------------------------------------

    token_candidates = set()

    if 3 <= len(raw_key) <= 20:
        for entity_id in (
            entity_index[
                "standalone_tokens"
            ].get(
                raw_key,
                [],
            )
        ):
            token_candidates.add(
                entity_id
            )

    if len(
        token_candidates
    ) == 1:
        entity_id = sorted(
            token_candidates
        )[0]

        return successful_entity_result(
            status=RESOLUTION_UNIQUE_TOKEN,
            entity_id=entity_id,
            normalized_key=raw_key,
        )

    if len(
        token_candidates
    ) > 1:
        return unresolved_entity_result(
            status=RESOLUTION_AMBIGUOUS,
            normalized_key=raw_key,
            candidate_ids=sorted(
                token_candidates
            ),
        )

    # --------------------------------------------------------
    # 6. Abbreviazione ordinata per token
    #
    # "Az. Fam. Nuove"
    # -> "AZIONE PER FAMIGLIE NUOVE"
    #
    # Non si usano acronimi progressivi.
    # --------------------------------------------------------

    raw_token_sets = []

    for variant in entity_text_variants(
        raw
    ):
        tokens = entity_tokens(
            variant
        )

        if tokens:
            raw_token_sets.append(
                tokens
            )

    abbreviation_candidates = set()

    for entity_id, official_token_sets in (
        entity_index[
            "tokens_by_id"
        ].items()
    ):
        matched = False

        for raw_tokens in raw_token_sets:
            for official_tokens in (
                official_token_sets
            ):
                if tokens_are_ordered_prefixes(
                    raw_tokens,
                    official_tokens,
                ):
                    abbreviation_candidates.add(
                        entity_id
                    )

                    matched = True
                    break

            if matched:
                break

    if len(
        abbreviation_candidates
    ) == 1:
        entity_id = sorted(
            abbreviation_candidates
        )[0]

        return successful_entity_result(
            status=RESOLUTION_UNIQUE_ABBREVIATION,
            entity_id=entity_id,
            normalized_key=raw_key,
        )

    if len(
        abbreviation_candidates
    ) > 1:
        return unresolved_entity_result(
            status=RESOLUTION_AMBIGUOUS,
            normalized_key=raw_key,
            candidate_ids=sorted(
                abbreviation_candidates
            ),
        )

    return unresolved_entity_result(
        status=RESOLUTION_UNRESOLVED,
        normalized_key=raw_key,
        candidate_ids=[],
    )


# ============================================================
# RISOLUZIONE ENTE
# ============================================================

def resolve_entity_name(
    value: str,
    entity_index: dict,
) -> dict:
    raw = normalize_unicode_text(
        value
    )

    redirect_target = (
        extract_entity_redirect_target(
            raw
        )
    )

    if redirect_target:
        redirected = (
            resolve_entity_without_redirect(
                redirect_target,
                entity_index,
            )
        )

        redirected_id = redirected.get(
            "entity_id"
        )

        if redirected_id is not None:
            return successful_entity_result(
                status=RESOLUTION_DOCUMENTED_REDIRECT,
                entity_id=redirected_id,
                normalized_key=canonical_entity_key(
                    raw
                ),
                evidence_kind=(
                    "SOURCE_TEXT_REDIRECT"
                ),
                redirect_target_raw=(
                    redirect_target
                ),
            )

    return resolve_entity_without_redirect(
        raw,
        entity_index,
    )


# ============================================================
# PAESI — FIRME
# ============================================================

def country_signature(
    value: str,
) -> str:
    return "|".join(
        sorted(
            country_tokens(
                value
            )
        )
    )


def compact_country_key(
    value: str,
) -> str:
    return "".join(
        country_tokens(
            value
        )
    )


def is_unassigned_country_name(
    value: str,
) -> bool:
    return (
        basic_tokens(
            value
        )
        == [
            "non",
            "indicato",
        ]
    )


# ============================================================
# NOMI PAESE DAL REGISTRY CORRENTE
# ============================================================

def country_registry_names(
    country: dict,
) -> set[str]:
    names = set()

    canonical_name = (
        country.get(
            "nome_canonico"
        )
    )

    if (
        isinstance(
            canonical_name,
            str,
        )
        and canonical_name.strip()
    ):
        names.add(
            canonical_name.strip()
        )

    nomi_fonte = country.get(
        "nomi_fonte"
    )

    if isinstance(
        nomi_fonte,
        list,
    ):
        for name in nomi_fonte:
            if (
                isinstance(
                    name,
                    str,
                )
                and name.strip()
            ):
                names.add(
                    name.strip()
                )

    return names


# ============================================================
# INDICE PAESI
# ============================================================

def build_country_resolution_index(
    countries: list[dict],
    *,
    lexicon: dict | None = None,
) -> dict:
    validate_cai_country_registry(
        countries
    )

    if lexicon is None:
        lexicon = build_country_lexicon()

    validate_country_lexicon(
        lexicon
    )

    current_country_ids = {
        country[
            "country_id"
        ]
        for country in countries
    }

    signatures = defaultdict(
        set
    )

    token_sets_by_id = defaultdict(
        list
    )

    compact_keys_by_id = defaultdict(
        set
    )

    country_code_by_id = {}

    # --------------------------------------------------------
    # Intero lessico Babel/CAI
    # --------------------------------------------------------

    for country_code, country in (
        lexicon[
            "by_code"
        ].items()
    ):
        country_id = stable_cai_country_id(
            country_code
        )

        country_code_by_id[
            country_id
        ] = country_code

        names = {
            country[
                "nome_canonico"
            ],
        }

        for alias in country[
            "aliases_normalizzati"
        ]:
            names.add(
                alias
            )

        for name in names:
            signature = country_signature(
                name
            )

            if signature:
                signatures[
                    signature
                ].add(
                    country_id
                )

            tokens = country_tokens(
                name
            )

            if tokens:
                token_sets_by_id[
                    country_id
                ].append(
                    tokens
                )

            compact = compact_country_key(
                name
            )

            if compact:
                compact_keys_by_id[
                    country_id
                ].add(
                    compact
                )

    # --------------------------------------------------------
    # Denominazioni effettivamente usate nel registry CAI
    # corrente.
    # --------------------------------------------------------

    for country in countries:
        country_id = country[
            "country_id"
        ]

        country_code = country[
            "country_code"
        ]

        country_code_by_id[
            country_id
        ] = country_code

        for name in country_registry_names(
            country
        ):
            signature = country_signature(
                name
            )

            if signature:
                signatures[
                    signature
                ].add(
                    country_id
                )

            tokens = country_tokens(
                name
            )

            if tokens:
                token_sets_by_id[
                    country_id
                ].append(
                    tokens
                )

            compact = compact_country_key(
                name
            )

            if compact:
                compact_keys_by_id[
                    country_id
                ].add(
                    compact
                )

    return {
        "lexicon":
            lexicon,

        "current_country_ids":
            current_country_ids,

        "signatures": {
            key:
                sorted(
                    values
                )
            for key, values
            in signatures.items()
        },

        "token_sets_by_id":
            dict(
                token_sets_by_id
            ),

        "compact_keys_by_id": {
            key:
                sorted(
                    values
                )
            for key, values
            in compact_keys_by_id.items()
        },

        "country_code_by_id":
            country_code_by_id,
    }


# ============================================================
# LEVENSHTEIN
# ============================================================

def levenshtein_distance(
    left: str,
    right: str,
) -> int:
    if left == right:
        return 0

    if not left:
        return len(
            right
        )

    if not right:
        return len(
            left
        )

    previous = list(
        range(
            len(right) + 1
        )
    )

    for left_index, left_char in enumerate(
        left,
        start=1,
    ):
        current = [
            left_index
        ]

        for right_index, right_char in enumerate(
            right,
            start=1,
        ):
            insert_cost = (
                current[
                    right_index - 1
                ]
                + 1
            )

            delete_cost = (
                previous[
                    right_index
                ]
                + 1
            )

            replace_cost = (
                previous[
                    right_index - 1
                ]
                + (
                    0
                    if left_char
                    == right_char
                    else 1
                )
            )

            current.append(
                min(
                    insert_cost,
                    delete_cost,
                    replace_cost,
                )
            )

        previous = current

    return previous[
        -1
    ]


# ============================================================
# RISULTATI PAESE
# ============================================================

def successful_country_result(
    *,
    status: str,
    country_id: str,
    country_code: str,
    normalized_key: str,
    country_index: dict,
) -> dict:
    return {
        "status":
            status,

        "country_id":
            country_id,

        "country_code":
            country_code,

        "normalized_key":
            normalized_key,

        "candidate_ids":
            [
                country_id
            ],

        "in_current_registry":
            (
                country_id
                in country_index[
                    "current_country_ids"
                ]
            ),
    }


def unresolved_country_result(
    *,
    status: str,
    normalized_key: str,
    candidate_ids: list[str],
) -> dict:
    return {
        "status":
            status,

        "country_id":
            None,

        "country_code":
            None,

        "normalized_key":
            normalized_key,

        "candidate_ids":
            list(
                candidate_ids
            ),

        "in_current_registry":
            False,
    }


# ============================================================
# RISOLUZIONE PAESE
# ============================================================

def resolve_country_name(
    value: str,
    country_index: dict,
) -> dict:
    raw = normalize_unicode_text(
        value
    )

    if not raw:
        raise RuntimeError(
            "Nome Paese statistico vuoto."
        )

    if is_unassigned_country_name(
        raw
    ):
        return {
            "status":
                RESOLUTION_UNASSIGNED,

            "country_id":
                None,

            "country_code":
                None,

            "normalized_key":
                "non_indicato",

            "candidate_ids":
                [],

            "in_current_registry":
                False,
        }

    normalized = normalize_country_text(
        raw
    )

    lexicon = country_index[
        "lexicon"
    ]

    # --------------------------------------------------------
    # 1. Lessico CAI/Babel esatto
    #
    # Questo consente, per esempio, ERITREA anche se
    # non esiste nelle relazioni operative correnti.
    # --------------------------------------------------------

    lexicon_resolution = (
        resolve_country_lexicon_name(
            raw,
            lexicon=lexicon,
        )
    )

    if lexicon_resolution is not None:
        country_code = (
            lexicon_resolution[
                "country_code"
            ]
        )

        country_id = stable_cai_country_id(
            country_code
        )

        return successful_country_result(
            status=RESOLUTION_LEXICON_EXACT,
            country_id=country_id,
            country_code=country_code,
            normalized_key=normalized,
            country_index=country_index,
        )

    # --------------------------------------------------------
    # 2. Firma esatta, comprese denominazioni CAI correnti
    # --------------------------------------------------------

    signature = country_signature(
        raw
    )

    candidate_ids = (
        country_index[
            "signatures"
        ].get(
            signature,
            [],
        )
    )

    if len(candidate_ids) == 1:
        country_id = candidate_ids[
            0
        ]

        country_code = (
            country_index[
                "country_code_by_id"
            ][
                country_id
            ]
        )

        return successful_country_result(
            status=RESOLUTION_EXACT,
            country_id=country_id,
            country_code=country_code,
            normalized_key=signature,
            country_index=country_index,
        )

    if len(candidate_ids) > 1:
        return unresolved_country_result(
            status=RESOLUTION_AMBIGUOUS,
            normalized_key=signature,
            candidate_ids=list(
                candidate_ids
            ),
        )

    # --------------------------------------------------------
    # 3. Nome parziale univoco
    #
    # BOSNIA -> Bosnia ed Erzegovina
    # BURKINA -> Burkina Faso
    # --------------------------------------------------------

    raw_tokens = country_tokens(
        raw
    )

    partial_candidates = set()

    for country_id, official_sets in (
        country_index[
            "token_sets_by_id"
        ].items()
    ):
        for official_tokens in official_sets:
            if tokens_are_ordered_prefixes(
                raw_tokens,
                official_tokens,
            ):
                partial_candidates.add(
                    country_id
                )

                break

    if len(partial_candidates) == 1:
        country_id = sorted(
            partial_candidates
        )[0]

        country_code = (
            country_index[
                "country_code_by_id"
            ][
                country_id
            ]
        )

        return successful_country_result(
            status=RESOLUTION_LEXICON_PARTIAL,
            country_id=country_id,
            country_code=country_code,
            normalized_key=signature,
            country_index=country_index,
        )

    if len(partial_candidates) > 1:
        return unresolved_country_result(
            status=RESOLUTION_AMBIGUOUS,
            normalized_key=signature,
            candidate_ids=sorted(
                partial_candidates
            ),
        )

    # --------------------------------------------------------
    # 4. Typo conservativo distanza 1
    #
    # KOSSOVO -> KOSOVO
    # --------------------------------------------------------

    raw_compact = compact_country_key(
        raw
    )

    fuzzy_candidates = set()

    if len(raw_compact) >= 5:
        for country_id, official_keys in (
            country_index[
                "compact_keys_by_id"
            ].items()
        ):
            for official_key in official_keys:
                if abs(
                    len(raw_compact)
                    - len(official_key)
                ) > 1:
                    continue

                if (
                    levenshtein_distance(
                        raw_compact,
                        official_key,
                    )
                    <= 1
                ):
                    fuzzy_candidates.add(
                        country_id
                    )

                    break

    if len(fuzzy_candidates) == 1:
        country_id = sorted(
            fuzzy_candidates
        )[0]

        country_code = (
            country_index[
                "country_code_by_id"
            ][
                country_id
            ]
        )

        return successful_country_result(
            status=RESOLUTION_LEXICON_FUZZY,
            country_id=country_id,
            country_code=country_code,
            normalized_key=signature,
            country_index=country_index,
        )

    if len(fuzzy_candidates) > 1:
        return unresolved_country_result(
            status=RESOLUTION_AMBIGUOUS,
            normalized_key=signature,
            candidate_ids=sorted(
                fuzzy_candidates
            ),
        )

    return unresolved_country_result(
        status=RESOLUTION_UNRESOLVED,
        normalized_key=signature,
        candidate_ids=[],
    )


# ============================================================
# ESTRAZIONE NOMI RECORD
# ============================================================

def extract_record_names(
    record: dict,
    *,
    dimension: str,
) -> tuple[str, str]:
    if dimension == DIMENSION_PAESE:
        country_raw = record[
            "primary_name_raw"
        ]

        entity_raw = record[
            "secondary_name_raw"
        ]

    elif dimension == DIMENSION_ENTE:
        entity_raw = record[
            "primary_name_raw"
        ]

        country_raw = record[
            "secondary_name_raw"
        ]

    else:
        raise RuntimeError(
            "Dimensione statistica "
            f"non gestita: {dimension!r}"
        )

    return (
        country_raw,
        entity_raw,
    )


# ============================================================
# SEMANTIC QUEUE
# ============================================================

def queue_key(
    kind: str,
    raw_value: str,
) -> tuple[str, str]:
    return (
        kind,
        normalize_unicode_text(
            raw_value
        ).casefold(),
    )


def add_queue_occurrence(
    queue_map: dict,
    *,
    kind: str,
    raw_value: str,
    normalized_key: str,
    status: str,
    candidate_ids: list[str],
    dimension: str,
    location: dict,
) -> None:
    key = queue_key(
        kind,
        raw_value,
    )

    if key not in queue_map:
        queue_map[
            key
        ] = {
            "kind":
                kind,

            "raw_value":
                normalize_unicode_text(
                    raw_value
                ),

            "normalized_key":
                normalized_key,

            "status":
                status,

            "candidate_ids":
                list(
                    candidate_ids
                ),

            "occurrences":
                [],
        }

    item = queue_map[
        key
    ]

    if item[
        "status"
    ] != status:
        raise RuntimeError(
            "Stesso raw value con stati "
            "di risoluzione differenti."
        )

    if (
        item[
            "candidate_ids"
        ]
        != list(
            candidate_ids
        )
    ):
        raise RuntimeError(
            "Stesso raw value con candidati "
            "differenti."
        )

    item[
        "occurrences"
    ].append({
        "dimension":
            dimension,

        "location":
            dict(
                location
            ),
    })


# ============================================================
# BUILD RESOLVER
# ============================================================

def resolve_statistics_records(
    parsed: dict,
    *,
    entities: list[dict],
    countries: list[dict],
) -> dict:
    if not isinstance(
        parsed,
        dict,
    ):
        raise RuntimeError(
            "Statistiche parsate "
            "non-oggetto."
        )

    if (
        parsed.get(
            "parser_version"
        )
        != CAI_STATISTICS_PARSER_VERSION
    ):
        raise RuntimeError(
            "Versione parser statistiche "
            "non compatibile."
        )

    dimensions = parsed.get(
        "dimensions"
    )

    if (
        not isinstance(
            dimensions,
            dict,
        )
        or set(
            dimensions
        )
        != {
            DIMENSION_PAESE,
            DIMENSION_ENTE,
        }
    ):
        raise RuntimeError(
            "Dimensioni statistiche "
            "incomplete."
        )

    validate_cai_entity_registry(
        entities
    )

    validate_cai_country_registry(
        countries
    )

    lexicon = build_country_lexicon()

    validate_country_lexicon(
        lexicon
    )

    entity_index = (
        build_entity_resolution_index(
            entities
        )
    )

    country_index = (
        build_country_resolution_index(
            countries,
            lexicon=lexicon,
        )
    )

    resolved_records = []
    queue_map = {}

    input_count = 0
    full_resolution_count = 0
    unresolved_record_count = 0
    unassigned_country_count = 0
    lexicon_only_country_count = 0

    for dimension in (
        DIMENSION_PAESE,
        DIMENSION_ENTE,
    ):
        dimension_data = (
            dimensions[
                dimension
            ]
        )

        validate_parsed_statistics_dimension(
            dimension_data
        )

        for record in (
            dimension_data[
                "records"
            ]
        ):
            input_count += 1

            (
                country_raw,
                entity_raw,
            ) = extract_record_names(
                record,
                dimension=dimension,
            )

            entity_resolution = (
                resolve_entity_name(
                    entity_raw,
                    entity_index,
                )
            )

            country_resolution = (
                resolve_country_name(
                    country_raw,
                    country_index,
                )
            )

            entity_ok = (
                entity_resolution[
                    "entity_id"
                ]
                is not None
            )

            country_ok = (
                country_resolution[
                    "country_id"
                ]
                is not None
            )

            country_unassigned = (
                country_resolution[
                    "status"
                ]
                == RESOLUTION_UNASSIGNED
            )

            if country_unassigned:
                unassigned_country_count += 1

            if (
                country_ok
                and not country_resolution[
                    "in_current_registry"
                ]
            ):
                lexicon_only_country_count += 1

            fully_resolved = (
                entity_ok
                and (
                    country_ok
                    or country_unassigned
                )
            )

            if fully_resolved:
                full_resolution_count += 1

            else:
                unresolved_record_count += 1

            if not entity_ok:
                add_queue_occurrence(
                    queue_map,
                    kind=QUEUE_ENTITY,
                    raw_value=entity_raw,
                    normalized_key=(
                        entity_resolution[
                            "normalized_key"
                        ]
                    ),
                    status=(
                        entity_resolution[
                            "status"
                        ]
                    ),
                    candidate_ids=(
                        entity_resolution[
                            "candidate_ids"
                        ]
                    ),
                    dimension=dimension,
                    location=record[
                        "location"
                    ],
                )

            if (
                not country_ok
                and not country_unassigned
            ):
                add_queue_occurrence(
                    queue_map,
                    kind=QUEUE_COUNTRY,
                    raw_value=country_raw,
                    normalized_key=(
                        country_resolution[
                            "normalized_key"
                        ]
                    ),
                    status=(
                        country_resolution[
                            "status"
                        ]
                    ),
                    candidate_ids=(
                        country_resolution[
                            "candidate_ids"
                        ]
                    ),
                    dimension=dimension,
                    location=record[
                        "location"
                    ],
                )

            resolved_records.append({
                "dimension":
                    dimension,

                "country_raw":
                    country_raw,

                "entity_raw":
                    entity_raw,

                "country_resolution":
                    country_resolution,

                "entity_resolution":
                    entity_resolution,

                "country_id":
                    country_resolution[
                        "country_id"
                    ],

                "country_code":
                    country_resolution[
                        "country_code"
                    ],

                "entity_id":
                    entity_resolution[
                        "entity_id"
                    ],

                "country_unassigned":
                    country_unassigned,

                "fully_resolved":
                    fully_resolved,

                "values":
                    dict(
                        record[
                            "values"
                        ]
                    ),

                "raw_values":
                    dict(
                        record[
                            "raw_values"
                        ]
                    ),

                "location":
                    dict(
                        record[
                            "location"
                        ]
                    ),
            })

    semantic_queue = sorted(
        queue_map.values(),
        key=lambda item: (
            item[
                "kind"
            ],
            item[
                "raw_value"
            ].casefold(),
            item[
                "raw_value"
            ],
        ),
    )

    result = {
        "resolver_version":
            CAI_STATISTICS_RESOLVER_VERSION,

        "entity_aliases_version":
            CAI_STATISTICS_ENTITY_ALIASES_VERSION,

        "country_lexicon_version":
            CAI_COUNTRY_LEXICON_VERSION,

        "parser_version":
            parsed[
                "parser_version"
            ],

        "period_kind":
            parsed[
                "period_kind"
            ],

        "year":
            parsed[
                "year"
            ],

        "period_start":
            parsed[
                "period_start"
            ],

        "period_end":
            parsed[
                "period_end"
            ],

        "metric_columns":
            parsed[
                "metric_columns"
            ],

        "records":
            resolved_records,

        "semantic_queue":
            semantic_queue,

        "counts": {
            "input_records":
                input_count,

            "fully_resolved_records":
                full_resolution_count,

            "unresolved_records":
                unresolved_record_count,

            "unassigned_country_records":
                unassigned_country_count,

            "lexicon_only_country_records":
                lexicon_only_country_count,

            "semantic_queue_items":
                len(
                    semantic_queue
                ),

            "entity_queue_items":
                sum(
                    1
                    for item
                    in semantic_queue
                    if item[
                        "kind"
                    ]
                    == QUEUE_ENTITY
                ),

            "country_queue_items":
                sum(
                    1
                    for item
                    in semantic_queue
                    if item[
                        "kind"
                    ]
                    == QUEUE_COUNTRY
                ),
        },
    }

    validate_resolved_statistics(
        result,
        entities=entities,
        countries=countries,
    )

    return result


# ============================================================
# VALIDAZIONE OUTPUT
# ============================================================

def validate_resolved_statistics(
    data: dict,
    *,
    entities: list[dict],
    countries: list[dict],
) -> list[str]:
    if not isinstance(
        data,
        dict,
    ):
        raise RuntimeError(
            "Resolver statistiche "
            "non-oggetto."
        )

    if (
        data.get(
            "resolver_version"
        )
        != CAI_STATISTICS_RESOLVER_VERSION
    ):
        raise RuntimeError(
            "Versione resolver statistiche "
            "non valida."
        )

    if (
        data.get(
            "entity_aliases_version"
        )
        != CAI_STATISTICS_ENTITY_ALIASES_VERSION
    ):
        raise RuntimeError(
            "Versione alias enti "
            "statistiche non valida."
        )

    if (
        data.get(
            "country_lexicon_version"
        )
        != CAI_COUNTRY_LEXICON_VERSION
    ):
        raise RuntimeError(
            "Versione lessico Paesi "
            "non valida."
        )

    validate_cai_entity_registry(
        entities
    )

    validate_cai_country_registry(
        countries
    )

    lexicon = build_country_lexicon()

    validate_country_lexicon(
        lexicon
    )

    valid_entity_ids = {
        entity[
            "entity_id"
        ]
        for entity in entities
    }

    current_country_ids = {
        country[
            "country_id"
        ]
        for country in countries
    }

    valid_country_ids = set()
    country_code_by_id = {}

    for country_code in lexicon[
        "by_code"
    ]:
        country_id = stable_cai_country_id(
            country_code
        )

        valid_country_ids.add(
            country_id
        )

        country_code_by_id[
            country_id
        ] = country_code

    records = data.get(
        "records"
    )

    if not isinstance(
        records,
        list,
    ):
        raise RuntimeError(
            "records resolver non-lista."
        )

    semantic_queue = data.get(
        "semantic_queue"
    )

    if not isinstance(
        semantic_queue,
        list,
    ):
        raise RuntimeError(
            "semantic_queue non-lista."
        )

    counts = data.get(
        "counts"
    )

    if not isinstance(
        counts,
        dict,
    ):
        raise RuntimeError(
            "counts resolver mancanti."
        )

    fully_resolved_count = 0
    unresolved_count = 0
    unassigned_count = 0
    lexicon_only_count = 0

    for index, record in enumerate(
        records,
        start=1,
    ):
        if not isinstance(
            record,
            dict,
        ):
            raise RuntimeError(
                f"Record resolver {index} "
                "non-oggetto."
            )

        dimension = record.get(
            "dimension"
        )

        if dimension not in {
            DIMENSION_PAESE,
            DIMENSION_ENTE,
        }:
            raise RuntimeError(
                f"Record resolver {index}: "
                "dimension non valida."
            )

        entity_id = record.get(
            "entity_id"
        )

        country_id = record.get(
            "country_id"
        )

        country_code = record.get(
            "country_code"
        )

        country_unassigned = bool(
            record.get(
                "country_unassigned"
            )
        )

        fully_resolved = bool(
            record.get(
                "fully_resolved"
            )
        )

        if (
            entity_id is not None
            and entity_id
            not in valid_entity_ids
        ):
            raise RuntimeError(
                f"Record resolver {index}: "
                "entity_id inesistente."
            )

        if country_id is not None:
            if (
                country_id
                not in valid_country_ids
            ):
                raise RuntimeError(
                    f"Record resolver {index}: "
                    "country_id non presente "
                    "nel lessico CAI."
                )

            expected_code = (
                country_code_by_id[
                    country_id
                ]
            )

            if (
                country_code
                != expected_code
            ):
                raise RuntimeError(
                    f"Record resolver {index}: "
                    "country_code incoerente."
                )

            expected_id = (
                stable_cai_country_id(
                    country_code
                )
            )

            if (
                country_id
                != expected_id
            ):
                raise RuntimeError(
                    f"Record resolver {index}: "
                    "country_id incoerente "
                    "con country_code."
                )

            if (
                country_id
                not in current_country_ids
            ):
                lexicon_only_count += 1

        elif country_code is not None:
            raise RuntimeError(
                f"Record resolver {index}: "
                "country_code senza "
                "country_id."
            )

        if (
            country_unassigned
            and country_id is not None
        ):
            raise RuntimeError(
                f"Record resolver {index}: "
                "UNASSIGNED con country_id."
            )

        expected_fully_resolved = (
            entity_id is not None
            and (
                country_id is not None
                or country_unassigned
            )
        )

        if (
            fully_resolved
            != expected_fully_resolved
        ):
            raise RuntimeError(
                f"Record resolver {index}: "
                "fully_resolved incoerente."
            )

        if fully_resolved:
            fully_resolved_count += 1

        else:
            unresolved_count += 1

        if country_unassigned:
            unassigned_count += 1

    if (
        counts.get(
            "input_records"
        )
        != len(
            records
        )
    ):
        raise RuntimeError(
            "Count input_records "
            "incoerente."
        )

    if (
        counts.get(
            "fully_resolved_records"
        )
        != fully_resolved_count
    ):
        raise RuntimeError(
            "Count fully_resolved_records "
            "incoerente."
        )

    if (
        counts.get(
            "unresolved_records"
        )
        != unresolved_count
    ):
        raise RuntimeError(
            "Count unresolved_records "
            "incoerente."
        )

    if (
        counts.get(
            "unassigned_country_records"
        )
        != unassigned_count
    ):
        raise RuntimeError(
            "Count unassigned_country_records "
            "incoerente."
        )

    if (
        counts.get(
            "lexicon_only_country_records"
        )
        != lexicon_only_count
    ):
        raise RuntimeError(
            "Count lexicon_only_country_records "
            "incoerente."
        )

    if (
        counts.get(
            "semantic_queue_items"
        )
        != len(
            semantic_queue
        )
    ):
        raise RuntimeError(
            "Count semantic_queue_items "
            "incoerente."
        )

    entity_queue_count = 0
    country_queue_count = 0

    for index, item in enumerate(
        semantic_queue,
        start=1,
    ):
        if not isinstance(
            item,
            dict,
        ):
            raise RuntimeError(
                f"Queue item {index} "
                "non-oggetto."
            )

        kind = item.get(
            "kind"
        )

        if kind == QUEUE_ENTITY:
            entity_queue_count += 1
            valid_ids = valid_entity_ids

        elif kind == QUEUE_COUNTRY:
            country_queue_count += 1
            valid_ids = valid_country_ids

        else:
            raise RuntimeError(
                f"Queue item {index}: "
                "kind non valido."
            )

        status = item.get(
            "status"
        )

        if status not in {
            RESOLUTION_UNRESOLVED,
            RESOLUTION_AMBIGUOUS,
        }:
            raise RuntimeError(
                f"Queue item {index}: "
                "status non valido."
            )

        raw_value = item.get(
            "raw_value"
        )

        if (
            not isinstance(
                raw_value,
                str,
            )
            or not raw_value.strip()
        ):
            raise RuntimeError(
                f"Queue item {index}: "
                "raw_value mancante."
            )

        candidate_ids = item.get(
            "candidate_ids"
        )

        if not isinstance(
            candidate_ids,
            list,
        ):
            raise RuntimeError(
                f"Queue item {index}: "
                "candidate_ids non-lista."
            )

        if (
            set(
                candidate_ids
            )
            - valid_ids
        ):
            raise RuntimeError(
                f"Queue item {index}: "
                "candidate_ids inesistenti."
            )

        if (
            status
            == RESOLUTION_UNRESOLVED
            and candidate_ids
        ):
            raise RuntimeError(
                f"Queue item {index}: "
                "UNRESOLVED con candidati."
            )

        if (
            status
            == RESOLUTION_AMBIGUOUS
            and len(
                candidate_ids
            )
            < 2
        ):
            raise RuntimeError(
                f"Queue item {index}: "
                "AMBIGUOUS senza almeno "
                "due candidati."
            )

        occurrences = item.get(
            "occurrences"
        )

        if (
            not isinstance(
                occurrences,
                list,
            )
            or not occurrences
        ):
            raise RuntimeError(
                f"Queue item {index}: "
                "occurrences non valido."
            )

    if (
        counts.get(
            "entity_queue_items"
        )
        != entity_queue_count
    ):
        raise RuntimeError(
            "Count entity_queue_items "
            "incoerente."
        )

    if (
        counts.get(
            "country_queue_items"
        )
        != country_queue_count
    ):
        raise RuntimeError(
            "Count country_queue_items "
            "incoerente."
        )

    return []