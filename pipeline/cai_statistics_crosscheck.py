import re
import unicodedata

from pipeline.cai_statistics_fetch import (
    DIMENSION_ENTE,
    DIMENSION_PAESE,
)

from pipeline.cai_statistics_parser import (
    CAI_STATISTICS_PARSER_VERSION,
    SUBTOTAL_MISMATCH,
    validate_parsed_statistics_dimension,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_STATISTICS_CROSSCHECK_VERSION = "1.0"

CROSSCHECK_STATUS_OK = "OK"
CROSSCHECK_STATUS_ERROR = "ERROR"

UNASSIGNED_COUNTRY_KEY = "nonindicato"


# ============================================================
# NORMALIZZAZIONE GENERICA
# ============================================================

def normalize_ascii_text(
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

    text = (
        text
        .replace("’", "'")
        .replace("‘", "'")
        .replace("–", "-")
        .replace("—", "-")
    )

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

    return text.casefold()


# ============================================================
# CANONICALIZZAZIONE ENTI
#
# Solo trasformazioni strutturali generiche:
# - note tra parentesi rimosse
# - suffissi giuridici generici rimossi
# - punteggiatura/spazi ignorati
#
# Nessun alias specifico di singolo ente.
# ============================================================

def canonical_entity_key(
    value,
) -> str:
    text = normalize_ascii_text(
        value
    )

    text = re.sub(
        r"\([^)]*\)",
        " ",
        text,
    )

    text = re.sub(
        r"\b(?:ets|onlus|odv|aps)\b",
        " ",
        text,
    )

    text = re.sub(
        r"[^a-z0-9]+",
        "",
        text,
    )

    if not text:
        raise RuntimeError(
            "Nome ente statistico "
            "non canonicalizzabile."
        )

    return text


# ============================================================
# CANONICALIZZAZIONE PAESI
#
# Le abbreviazioni istituzionali ricorrenti
# sono normalizzate semanticamente:
# REP. -> REPUBBLICA
# DEM. -> DEMOCRATICA
# FED. -> FEDERAZIONE
#
# Le specificazioni parentetiche geografiche
# non modificano l'identità del Paese.
# ============================================================

def canonical_country_key(
    value,
) -> str:
    text = normalize_ascii_text(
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

    tokens = [
        token
        for token in text.split()
        if token
    ]

    replacements = {
        "rep":
            "repubblica",

        "dem":
            "democratica",

        "fed":
            "federazione",
    }

    normalized_tokens = []

    for token in tokens:
        normalized_tokens.append(
            replacements.get(
                token,
                token,
            )
        )

    key = "".join(
        normalized_tokens
    )

    if not key:
        raise RuntimeError(
            "Nome Paese statistico "
            "non canonicalizzabile."
        )

    return key


# ============================================================
# METRICHE
# ============================================================

def metric_ids_from_dimension(
    dimension_data: dict,
) -> list[str]:
    return [
        metric[
            "metric_id"
        ]
        for metric
        in dimension_data[
            "metric_columns"
        ]
    ]


def zero_metric_totals(
    metric_ids: list[str],
) -> dict:
    return {
        metric_id:
            0
        for metric_id
        in metric_ids
    }


def add_values_to_totals(
    totals: dict,
    values: dict,
) -> None:
    if (
        set(totals)
        != set(values)
    ):
        raise RuntimeError(
            "Set metriche incoerente "
            "durante il calcolo totali."
        )

    for metric_id in totals:
        totals[
            metric_id
        ] += values[
            metric_id
        ]


# ============================================================
# CONVERSIONE RECORD IN COPPIA
# ============================================================

def record_pair(
    record: dict,
    *,
    dimension: str,
) -> dict:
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

    country_key = (
        canonical_country_key(
            country_raw
        )
    )

    entity_key = (
        canonical_entity_key(
            entity_raw
        )
    )

    return {
        "country_raw":
            country_raw,

        "entity_raw":
            entity_raw,

        "country_key":
            country_key,

        "entity_key":
            entity_key,

        "pair_key":
            (
                country_key,
                entity_key,
            ),
    }


# ============================================================
# INDICE DI UNA DIMENSIONE
# ============================================================

def build_dimension_index(
    dimension_data: dict,
) -> dict:
    validate_parsed_statistics_dimension(
        dimension_data
    )

    dimension = dimension_data[
        "dimension"
    ]

    metric_ids = (
        metric_ids_from_dimension(
            dimension_data
        )
    )

    index = {}
    unassigned = []

    assigned_totals = (
        zero_metric_totals(
            metric_ids
        )
    )

    unassigned_totals = (
        zero_metric_totals(
            metric_ids
        )
    )

    for record in dimension_data[
        "records"
    ]:
        pair = record_pair(
            record,
            dimension=dimension,
        )

        indexed_record = {
            "dimension":
                dimension,

            "country_raw":
                pair[
                    "country_raw"
                ],

            "entity_raw":
                pair[
                    "entity_raw"
                ],

            "country_key":
                pair[
                    "country_key"
                ],

            "entity_key":
                pair[
                    "entity_key"
                ],

            "pair_key":
                pair[
                    "pair_key"
                ],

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
        }

        # ====================================================
        # NON INDICATO
        # ====================================================

        if (
            pair[
                "country_key"
            ]
            == UNASSIGNED_COUNTRY_KEY
        ):
            unassigned.append(
                indexed_record
            )

            add_values_to_totals(
                unassigned_totals,
                indexed_record[
                    "values"
                ],
            )

            continue

        pair_key = pair[
            "pair_key"
        ]

        if pair_key in index:
            previous = index[
                pair_key
            ]

            raise RuntimeError(
                "Collisione dopo "
                "canonicalizzazione statistica: "
                f"{pair_key} | "
                f"precedente="
                f"{previous['country_raw']!r}/"
                f"{previous['entity_raw']!r} | "
                f"nuovo="
                f"{pair['country_raw']!r}/"
                f"{pair['entity_raw']!r}"
            )

        index[
            pair_key
        ] = indexed_record

        add_values_to_totals(
            assigned_totals,
            indexed_record[
                "values"
            ],
        )

    return {
        "dimension":
            dimension,

        "metric_ids":
            metric_ids,

        "index":
            index,

        "unassigned":
            unassigned,

        "assigned_totals":
            assigned_totals,

        "unassigned_totals":
            unassigned_totals,
    }


# ============================================================
# SERIALIZZAZIONE CHIAVE COPPIA
# ============================================================

def pair_key_to_dict(
    pair_key: tuple,
) -> dict:
    return {
        "country_key":
            pair_key[
                0
            ],

        "entity_key":
            pair_key[
                1
            ],
    }


# ============================================================
# CROSS-CHECK DELLE COPPIE
# ============================================================

def compare_dimension_indexes(
    paese_index_data: dict,
    ente_index_data: dict,
) -> dict:
    paese_index = paese_index_data[
        "index"
    ]

    ente_index = ente_index_data[
        "index"
    ]

    paese_keys = set(
        paese_index
    )

    ente_keys = set(
        ente_index
    )

    matched_keys = sorted(
        paese_keys
        & ente_keys
    )

    missing_in_ente_keys = sorted(
        paese_keys
        - ente_keys
    )

    missing_in_paese_keys = sorted(
        ente_keys
        - paese_keys
    )

    value_mismatches = []

    for pair_key in matched_keys:
        paese_record = paese_index[
            pair_key
        ]

        ente_record = ente_index[
            pair_key
        ]

        if (
            paese_record[
                "values"
            ]
            == ente_record[
                "values"
            ]
        ):
            continue

        differences = {}

        metric_ids = set(
            paese_record[
                "values"
            ]
        )

        if (
            metric_ids
            != set(
                ente_record[
                    "values"
                ]
            )
        ):
            raise RuntimeError(
                "Set metriche differente "
                "nella stessa coppia."
            )

        for metric_id in sorted(
            metric_ids
        ):
            paese_value = (
                paese_record[
                    "values"
                ][
                    metric_id
                ]
            )

            ente_value = (
                ente_record[
                    "values"
                ][
                    metric_id
                ]
            )

            if (
                paese_value
                == ente_value
            ):
                continue

            differences[
                metric_id
            ] = {
                "paese_pdf":
                    paese_value,

                "ente_pdf":
                    ente_value,

                "delta":
                    paese_value
                    - ente_value,
            }

        value_mismatches.append({
            "pair":
                pair_key_to_dict(
                    pair_key
                ),

            "paese_raw": {
                "country":
                    paese_record[
                        "country_raw"
                    ],

                "entity":
                    paese_record[
                        "entity_raw"
                    ],
            },

            "ente_raw": {
                "country":
                    ente_record[
                        "country_raw"
                    ],

                "entity":
                    ente_record[
                        "entity_raw"
                    ],
            },

            "differences":
                differences,

            "paese_location":
                paese_record[
                    "location"
                ],

            "ente_location":
                ente_record[
                    "location"
                ],
        })

    missing_in_ente = []

    for pair_key in (
        missing_in_ente_keys
    ):
        record = paese_index[
            pair_key
        ]

        missing_in_ente.append({
            "pair":
                pair_key_to_dict(
                    pair_key
                ),

            "country_raw":
                record[
                    "country_raw"
                ],

            "entity_raw":
                record[
                    "entity_raw"
                ],

            "values":
                record[
                    "values"
                ],

            "location":
                record[
                    "location"
                ],
        })

    missing_in_paese = []

    for pair_key in (
        missing_in_paese_keys
    ):
        record = ente_index[
            pair_key
        ]

        missing_in_paese.append({
            "pair":
                pair_key_to_dict(
                    pair_key
                ),

            "country_raw":
                record[
                    "country_raw"
                ],

            "entity_raw":
                record[
                    "entity_raw"
                ],

            "values":
                record[
                    "values"
                ],

            "location":
                record[
                    "location"
                ],
        })

    return {
        "matched_pair_count":
            len(
                matched_keys
            ),

        "missing_in_ente":
            missing_in_ente,

        "missing_in_paese":
            missing_in_paese,

        "value_mismatches":
            value_mismatches,
    }


# ============================================================
# CORROBORAZIONE SUBTOTAL MISMATCH
# ============================================================

def corroborate_subtotal_mismatches(
    dimension_data: dict,
    *,
    own_index_data: dict,
    opposite_index_data: dict,
) -> list[dict]:
    dimension = dimension_data[
        "dimension"
    ]

    own_index = own_index_data[
        "index"
    ]

    opposite_index = (
        opposite_index_data[
            "index"
        ]
    )

    result = []

    for subtotal in dimension_data[
        "subtotal_mismatches"
    ]:
        if (
            subtotal[
                "validation"
            ]
            != SUBTOTAL_MISMATCH
        ):
            raise RuntimeError(
                "Mismatch subtotal con stato "
                "incoerente."
            )

        primary_raw = subtotal[
            "primary_name_raw"
        ]

        related_keys = []

        for pair_key, record in (
            own_index.items()
        ):
            if dimension == DIMENSION_PAESE:
                record_primary = (
                    record[
                        "country_raw"
                    ]
                )

                same_primary = (
                    canonical_country_key(
                        record_primary
                    )
                    ==
                    canonical_country_key(
                        primary_raw
                    )
                )

            elif dimension == DIMENSION_ENTE:
                record_primary = (
                    record[
                        "entity_raw"
                    ]
                )

                same_primary = (
                    canonical_entity_key(
                        record_primary
                    )
                    ==
                    canonical_entity_key(
                        primary_raw
                    )
                )

            else:
                raise RuntimeError(
                    "Dimensione subtotal "
                    "non gestita."
                )

            if same_primary:
                related_keys.append(
                    pair_key
                )

        missing_pairs = []
        value_mismatches = []

        for pair_key in related_keys:
            own_record = own_index[
                pair_key
            ]

            opposite_record = (
                opposite_index.get(
                    pair_key
                )
            )

            if opposite_record is None:
                missing_pairs.append(
                    pair_key_to_dict(
                        pair_key
                    )
                )

                continue

            if (
                own_record[
                    "values"
                ]
                != opposite_record[
                    "values"
                ]
            ):
                value_mismatches.append({
                    "pair":
                        pair_key_to_dict(
                            pair_key
                        ),

                    "own_values":
                        own_record[
                            "values"
                        ],

                    "opposite_values":
                        opposite_record[
                            "values"
                        ],
                })

        corroborated = (
            bool(
                related_keys
            )
            and not missing_pairs
            and not value_mismatches
        )

        result.append({
            "dimension":
                dimension,

            "primary_name_raw":
                primary_raw,

            "differences":
                subtotal[
                    "differences"
                ],

            "related_pair_count":
                len(
                    related_keys
                ),

            "missing_pairs":
                missing_pairs,

            "value_mismatches":
                value_mismatches,

            "corroborated_by_opposite_pdf":
                corroborated,

            "subtotal_location":
                subtotal[
                    "location"
                ],
        })

    return result


# ============================================================
# REPORT COMPLETO
# ============================================================

def build_statistics_crosscheck(
    parsed: dict,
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
            "incompatibile."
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

    paese = dimensions[
        DIMENSION_PAESE
    ]

    ente = dimensions[
        DIMENSION_ENTE
    ]

    validate_parsed_statistics_dimension(
        paese
    )

    validate_parsed_statistics_dimension(
        ente
    )

    paese_metric_ids = (
        metric_ids_from_dimension(
            paese
        )
    )

    ente_metric_ids = (
        metric_ids_from_dimension(
            ente
        )
    )

    if (
        paese_metric_ids
        != ente_metric_ids
    ):
        raise RuntimeError(
            "Metriche Paese/Ente "
            "non coincidenti."
        )

    paese_index_data = (
        build_dimension_index(
            paese
        )
    )

    ente_index_data = (
        build_dimension_index(
            ente
        )
    )

    comparison = (
        compare_dimension_indexes(
            paese_index_data,
            ente_index_data,
        )
    )

    subtotal_checks = []

    subtotal_checks.extend(
        corroborate_subtotal_mismatches(
            paese,
            own_index_data=(
                paese_index_data
            ),
            opposite_index_data=(
                ente_index_data
            ),
        )
    )

    subtotal_checks.extend(
        corroborate_subtotal_mismatches(
            ente,
            own_index_data=(
                ente_index_data
            ),
            opposite_index_data=(
                paese_index_data
            ),
        )
    )

    uncorroborated_subtotals = [
        item
        for item
        in subtotal_checks
        if not item[
            "corroborated_by_opposite_pdf"
        ]
    ]

    assigned_totals_match = (
        paese_index_data[
            "assigned_totals"
        ]
        ==
        ente_index_data[
            "assigned_totals"
        ]
    )

    status = CROSSCHECK_STATUS_OK

    if comparison[
        "missing_in_ente"
    ]:
        status = (
            CROSSCHECK_STATUS_ERROR
        )

    if comparison[
        "missing_in_paese"
    ]:
        status = (
            CROSSCHECK_STATUS_ERROR
        )

    if comparison[
        "value_mismatches"
    ]:
        status = (
            CROSSCHECK_STATUS_ERROR
        )

    if not assigned_totals_match:
        status = (
            CROSSCHECK_STATUS_ERROR
        )

    if uncorroborated_subtotals:
        status = (
            CROSSCHECK_STATUS_ERROR
        )

    report = {
        "crosscheck_version":
            CAI_STATISTICS_CROSSCHECK_VERSION,

        "status":
            status,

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

        "metric_ids":
            paese_metric_ids,

        "counts": {
            "paese_records":
                len(
                    paese[
                        "records"
                    ]
                ),

            "ente_records":
                len(
                    ente[
                        "records"
                    ]
                ),

            "paese_assigned_pairs":
                len(
                    paese_index_data[
                        "index"
                    ]
                ),

            "ente_assigned_pairs":
                len(
                    ente_index_data[
                        "index"
                    ]
                ),

            "ente_unassigned_records":
                len(
                    ente_index_data[
                        "unassigned"
                    ]
                ),

            "paese_unassigned_records":
                len(
                    paese_index_data[
                        "unassigned"
                    ]
                ),

            "matched_pairs":
                comparison[
                    "matched_pair_count"
                ],

            "missing_in_ente":
                len(
                    comparison[
                        "missing_in_ente"
                    ]
                ),

            "missing_in_paese":
                len(
                    comparison[
                        "missing_in_paese"
                    ]
                ),

            "value_mismatches":
                len(
                    comparison[
                        "value_mismatches"
                    ]
                ),

            "subtotal_mismatches":
                len(
                    subtotal_checks
                ),

            "uncorroborated_subtotals":
                len(
                    uncorroborated_subtotals
                ),
        },

        "assigned_totals": {
            DIMENSION_PAESE:
                paese_index_data[
                    "assigned_totals"
                ],

            DIMENSION_ENTE:
                ente_index_data[
                    "assigned_totals"
                ],

            "match":
                assigned_totals_match,
        },

        "unassigned": {
            DIMENSION_PAESE:
                paese_index_data[
                    "unassigned"
                ],

            DIMENSION_ENTE:
                ente_index_data[
                    "unassigned"
                ],

            "totals_paese":
                paese_index_data[
                    "unassigned_totals"
                ],

            "totals_ente":
                ente_index_data[
                    "unassigned_totals"
                ],
        },

        "missing_in_ente":
            comparison[
                "missing_in_ente"
            ],

        "missing_in_paese":
            comparison[
                "missing_in_paese"
            ],

        "value_mismatches":
            comparison[
                "value_mismatches"
            ],

        "subtotal_crosschecks":
            subtotal_checks,

        "uncorroborated_subtotals":
            uncorroborated_subtotals,
    }

    validate_statistics_crosscheck(
        report
    )

    return report


# ============================================================
# VALIDAZIONE REPORT
# ============================================================

def validate_statistics_crosscheck(
    report: dict,
) -> list[str]:
    if not isinstance(
        report,
        dict,
    ):
        raise RuntimeError(
            "Crosscheck statistiche "
            "non-oggetto."
        )

    if (
        report.get(
            "crosscheck_version"
        )
        != CAI_STATISTICS_CROSSCHECK_VERSION
    ):
        raise RuntimeError(
            "Versione crosscheck "
            "statistiche non valida."
        )

    status = report.get(
        "status"
    )

    if status not in {
        CROSSCHECK_STATUS_OK,
        CROSSCHECK_STATUS_ERROR,
    }:
        raise RuntimeError(
            "Status crosscheck "
            "non valido."
        )

    counts = report.get(
        "counts"
    )

    if not isinstance(
        counts,
        dict,
    ):
        raise RuntimeError(
            "Counts crosscheck mancanti."
        )

    required_count_keys = {
        "paese_records",
        "ente_records",
        "paese_assigned_pairs",
        "ente_assigned_pairs",
        "ente_unassigned_records",
        "paese_unassigned_records",
        "matched_pairs",
        "missing_in_ente",
        "missing_in_paese",
        "value_mismatches",
        "subtotal_mismatches",
        "uncorroborated_subtotals",
    }

    if (
        set(counts)
        != required_count_keys
    ):
        raise RuntimeError(
            "Schema counts crosscheck "
            "incoerente."
        )

    for key, value in (
        counts.items()
    ):
        if (
            not isinstance(
                value,
                int,
            )
            or isinstance(
                value,
                bool,
            )
            or value < 0
        ):
            raise RuntimeError(
                "Count crosscheck "
                f"non valido: {key}"
            )

    missing_in_ente = report.get(
        "missing_in_ente"
    )

    missing_in_paese = report.get(
        "missing_in_paese"
    )

    value_mismatches = report.get(
        "value_mismatches"
    )

    subtotal_checks = report.get(
        "subtotal_crosschecks"
    )

    uncorroborated = report.get(
        "uncorroborated_subtotals"
    )

    for value, label in (
        (
            missing_in_ente,
            "missing_in_ente",
        ),
        (
            missing_in_paese,
            "missing_in_paese",
        ),
        (
            value_mismatches,
            "value_mismatches",
        ),
        (
            subtotal_checks,
            "subtotal_crosschecks",
        ),
        (
            uncorroborated,
            "uncorroborated_subtotals",
        ),
    ):
        if not isinstance(
            value,
            list,
        ):
            raise RuntimeError(
                f"{label} non-lista."
            )

    if (
        counts[
            "missing_in_ente"
        ]
        != len(
            missing_in_ente
        )
    ):
        raise RuntimeError(
            "Count missing_in_ente "
            "incoerente."
        )

    if (
        counts[
            "missing_in_paese"
        ]
        != len(
            missing_in_paese
        )
    ):
        raise RuntimeError(
            "Count missing_in_paese "
            "incoerente."
        )

    if (
        counts[
            "value_mismatches"
        ]
        != len(
            value_mismatches
        )
    ):
        raise RuntimeError(
            "Count value_mismatches "
            "incoerente."
        )

    if (
        counts[
            "subtotal_mismatches"
        ]
        != len(
            subtotal_checks
        )
    ):
        raise RuntimeError(
            "Count subtotal_mismatches "
            "incoerente."
        )

    if (
        counts[
            "uncorroborated_subtotals"
        ]
        != len(
            uncorroborated
        )
    ):
        raise RuntimeError(
            "Count subtotal non "
            "corroborati incoerente."
        )

    assigned_totals = report.get(
        "assigned_totals"
    )

    if not isinstance(
        assigned_totals,
        dict,
    ):
        raise RuntimeError(
            "assigned_totals mancanti."
        )

    if set(
        assigned_totals
    ) != {
        DIMENSION_PAESE,
        DIMENSION_ENTE,
        "match",
    }:
        raise RuntimeError(
            "Schema assigned_totals "
            "incoerente."
        )

    should_be_ok = (
        not missing_in_ente
        and not missing_in_paese
        and not value_mismatches
        and bool(
            assigned_totals[
                "match"
            ]
        )
        and not uncorroborated
    )

    expected_status = (
        CROSSCHECK_STATUS_OK
        if should_be_ok
        else CROSSCHECK_STATUS_ERROR
    )

    if (
        status
        != expected_status
    ):
        raise RuntimeError(
            "Status crosscheck "
            "incoerente con il report."
        )

    return []