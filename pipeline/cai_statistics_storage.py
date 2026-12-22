import copy
import hashlib
import json

from pipeline.cai_country_lexicon import (
    build_country_lexicon,
    stable_cai_country_id,
    validate_country_lexicon,
)

from pipeline.cai_country_registry import (
    validate_cai_country_registry,
)

from pipeline.cai_entity_registry import (
    validate_cai_entity_registry,
)

from pipeline.cai_statistics_crosscheck import (
    CAI_STATISTICS_CROSSCHECK_VERSION,
    validate_statistics_crosscheck,
)

from pipeline.cai_statistics_fetch import (
    CAI_STATISTICS_FETCH_VERSION,
    DIMENSION_ENTE,
    DIMENSION_PAESE,
    validate_fetched_statistics,
)

from pipeline.cai_statistics_parser import (
    CAI_STATISTICS_PARSER_VERSION,
    validate_parsed_statistics_dimension,
)

from pipeline.cai_statistics_resolver import (
    CAI_STATISTICS_RESOLVER_VERSION,
    validate_resolved_statistics,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_STATISTICS_STORAGE_VERSION = "1.2"
CAI_STATISTICS_SCHEMA_VERSION = "1.2"

STATISTICS_ID_PREFIX = "CAI-ST-"

CONSENSUS_MATCH = "MATCH"
CONSENSUS_SINGLE_SOURCE = "SINGLE_SOURCE"
CONSENSUS_CONFLICT = "CONFLICT"

UNASSIGNED_COUNTRY_TOKEN = "__UNASSIGNED__"


# ============================================================
# JSON-NATIVE
# ============================================================

def json_native_copy(
    value,
):
    """
    Converte una struttura Python in una struttura
    semanticamente equivalente composta esclusivamente
    da tipi nativi JSON.

    In particolare:
    - tuple -> list
    - dict/list/scalari restano semanticamente invariati

    Questo garantisce che un documento persistente sia
    identico prima e dopo json.dumps/json.loads.
    """
    return json.loads(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
        )
    )


# ============================================================
# ID STABILE RECORD STATISTICO
# ============================================================

def stable_statistics_id(
    *,
    period_start: str,
    period_end: str,
    entity_id: str,
    country_id: str | None,
    country_unassigned: bool,
) -> str:
    if (
        not isinstance(
            entity_id,
            str,
        )
        or not entity_id.startswith(
            "CAI-E-"
        )
    ):
        raise ValueError(
            "entity_id statistico non valido."
        )

    if country_unassigned:
        if country_id is not None:
            raise ValueError(
                "UNASSIGNED con country_id."
            )

        country_part = (
            UNASSIGNED_COUNTRY_TOKEN
        )

    else:
        if (
            not isinstance(
                country_id,
                str,
            )
            or not country_id.startswith(
                "CAI-P-"
            )
        ):
            raise ValueError(
                "country_id statistico "
                "non valido."
            )

        country_part = country_id

    material = "|".join([
        str(
            period_start
        ),
        str(
            period_end
        ),
        entity_id,
        country_part,
    ])

    digest = hashlib.sha256(
        material.encode(
            "utf-8"
        )
    ).hexdigest().upper()

    return (
        STATISTICS_ID_PREFIX
        + digest[:20]
    )


# ============================================================
# METADATI FONTI
# ============================================================

def source_metadata(
    source: dict,
) -> dict:
    if not isinstance(
        source,
        dict,
    ):
        raise RuntimeError(
            "Fonte statistica non-oggetto."
        )

    result = {}

    for key, value in source.items():
        if key == "pdf_bytes":
            continue

        result[
            key
        ] = copy.deepcopy(
            value
        )

    return result


# ============================================================
# METRICHE
# ============================================================

def metric_ids_from_columns(
    metric_columns: list[dict],
) -> list[str]:
    if (
        not isinstance(
            metric_columns,
            list,
        )
        or not metric_columns
    ):
        raise RuntimeError(
            "metric_columns statistiche "
            "non valide."
        )

    result = []

    for index, metric in enumerate(
        metric_columns,
        start=1,
    ):
        if not isinstance(
            metric,
            dict,
        ):
            raise RuntimeError(
                f"metric_columns[{index}] "
                "non-oggetto."
            )

        metric_id = metric.get(
            "metric_id"
        )

        if (
            not isinstance(
                metric_id,
                str,
            )
            or not metric_id
        ):
            raise RuntimeError(
                f"metric_columns[{index}] "
                "senza metric_id."
            )

        if metric_id in result:
            raise RuntimeError(
                "metric_id duplicato: "
                f"{metric_id}"
            )

        result.append(
            metric_id
        )

    return result


def zero_metric_totals(
    metric_ids: list[str],
) -> dict:
    return {
        metric_id:
            0
        for metric_id
        in metric_ids
    }


def validate_metric_values(
    values: dict,
    metric_ids: list[str],
) -> None:
    if (
        not isinstance(
            values,
            dict,
        )
        or set(
            values
        )
        != set(
            metric_ids
        )
    ):
        raise RuntimeError(
            "Set metriche incoerente."
        )

    for metric_id in metric_ids:
        value = values[
            metric_id
        ]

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
                "Valore statistico "
                f"non valido: "
                f"{metric_id}={value!r}"
            )


def add_metric_values(
    totals: dict,
    values: dict,
) -> None:
    metric_ids = list(
        totals
    )

    validate_metric_values(
        values,
        metric_ids,
    )

    for metric_id in metric_ids:
        totals[
            metric_id
        ] += values[
            metric_id
        ]


def aggregate_source_rows(
    source_rows: list[dict],
    metric_ids: list[str],
) -> dict:
    if (
        not isinstance(
            source_rows,
            list,
        )
        or not source_rows
    ):
        raise RuntimeError(
            "Attestazione senza "
            "source_rows."
        )

    totals = zero_metric_totals(
        metric_ids
    )

    for source_row in source_rows:
        if not isinstance(
            source_row,
            dict,
        ):
            raise RuntimeError(
                "source_row non-oggetto."
            )

        values = source_row.get(
            "values"
        )

        add_metric_values(
            totals,
            values,
        )

    return totals


# ============================================================
# CONSENSUS FRA I DUE PDF
# ============================================================

def build_record_consensus(
    attestations: list[dict],
    metric_ids: list[str],
) -> dict:
    if (
        not isinstance(
            attestations,
            list,
        )
        or not attestations
    ):
        raise RuntimeError(
            "Record statistico "
            "senza attestazioni."
        )

    if len(
        attestations
    ) > 2:
        raise RuntimeError(
            "Più di due dimensioni "
            "statistiche."
        )

    by_dimension = {}

    for attestation in attestations:
        if not isinstance(
            attestation,
            dict,
        ):
            raise RuntimeError(
                "Attestazione non-oggetto."
            )

        dimension = attestation.get(
            "dimension"
        )

        if dimension not in {
            DIMENSION_PAESE,
            DIMENSION_ENTE,
        }:
            raise RuntimeError(
                "Dimensione attestazione "
                "non valida."
            )

        if dimension in by_dimension:
            raise RuntimeError(
                "Dimensione statistica "
                "duplicata."
            )

        values = attestation.get(
            "values"
        )

        validate_metric_values(
            values,
            metric_ids,
        )

        by_dimension[
            dimension
        ] = attestation

    if len(
        attestations
    ) == 1:
        return {
            "status":
                CONSENSUS_SINGLE_SOURCE,

            "values":
                copy.deepcopy(
                    attestations[
                        0
                    ][
                        "values"
                    ]
                ),

            "conflicts":
                {},
        }

    if set(
        by_dimension
    ) != {
        DIMENSION_PAESE,
        DIMENSION_ENTE,
    }:
        raise RuntimeError(
            "Doppia attestazione senza "
            "coppia PAESE/ENTE."
        )

    paese_values = (
        by_dimension[
            DIMENSION_PAESE
        ][
            "values"
        ]
    )

    ente_values = (
        by_dimension[
            DIMENSION_ENTE
        ][
            "values"
        ]
    )

    conflicts = {}

    for metric_id in metric_ids:
        paese_value = (
            paese_values[
                metric_id
            ]
        )

        ente_value = (
            ente_values[
                metric_id
            ]
        )

        if (
            paese_value
            == ente_value
        ):
            continue

        conflicts[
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

    if conflicts:
        return {
            "status":
                CONSENSUS_CONFLICT,

            "values":
                None,

            "conflicts":
                conflicts,
        }

    return {
        "status":
            CONSENSUS_MATCH,

        "values":
            copy.deepcopy(
                paese_values
            ),

        "conflicts":
            {},
    }


# ============================================================
# CHIAVE COPPIA CANONICA
# ============================================================

def canonical_pair_key(
    record: dict,
) -> tuple[str, str]:
    entity_id = record[
        "entity_id"
    ]

    if record[
        "country_unassigned"
    ]:
        country_part = (
            UNASSIGNED_COUNTRY_TOKEN
        )

    else:
        country_part = record[
            "country_id"
        ]

    return (
        entity_id,
        country_part,
    )


# ============================================================
# SOURCE ROW
# ============================================================

def source_row_from_record(
    record: dict,
) -> dict:
    return {
        "country_raw":
            record[
                "country_raw"
            ],

        "entity_raw":
            record[
                "entity_raw"
            ],

        "values":
            copy.deepcopy(
                record[
                    "values"
                ]
            ),

        "raw_values":
            copy.deepcopy(
                record[
                    "raw_values"
                ]
            ),

        "location":
            copy.deepcopy(
                record[
                    "location"
                ]
            ),

        "country_resolution":
            copy.deepcopy(
                record[
                    "country_resolution"
                ]
            ),

        "entity_resolution":
            copy.deepcopy(
                record[
                    "entity_resolution"
                ]
            ),
    }


def source_row_sort_key(
    source_row: dict,
) -> tuple:
    location = source_row.get(
        "location"
    )

    if not isinstance(
        location,
        dict,
    ):
        location = {}

    return (
        int(
            location.get(
                "page"
            )
            or 0
        ),
        int(
            location.get(
                "table"
            )
            or 0
        ),
        int(
            location.get(
                "row"
            )
            or 0
        ),
        str(
            source_row.get(
                "country_raw"
            )
            or ""
        ).casefold(),
        str(
            source_row.get(
                "entity_raw"
            )
            or ""
        ).casefold(),
    )


# ============================================================
# ATTESTAZIONE DI DIMENSIONE
# ============================================================

def build_dimension_attestation(
    *,
    dimension: str,
    resolved_records: list[dict],
    metric_ids: list[str],
    source: dict,
) -> dict:
    if dimension not in {
        DIMENSION_PAESE,
        DIMENSION_ENTE,
    }:
        raise RuntimeError(
            "Dimensione attestazione "
            "non valida."
        )

    if (
        not isinstance(
            resolved_records,
            list,
        )
        or not resolved_records
    ):
        raise RuntimeError(
            "Attestazione senza "
            "record sorgente."
        )

    source_rows = []

    for record in resolved_records:
        if (
            record.get(
                "dimension"
            )
            != dimension
        ):
            raise RuntimeError(
                "Record con dimensione "
                "incoerente."
            )

        source_rows.append(
            source_row_from_record(
                record
            )
        )

    source_rows.sort(
        key=source_row_sort_key
    )

    values = aggregate_source_rows(
        source_rows,
        metric_ids,
    )

    return {
        "dimension":
            dimension,

        "values":
            values,

        "source_row_count":
            len(
                source_rows
            ),

        "source_rows":
            source_rows,

        "source_url":
            source[
                "url"
            ],

        "source_pdf_sha256":
            source[
                "pdf_sha256"
            ],
    }


# ============================================================
# TOTALI PER SINGOLA FONTE
# ============================================================

def calculate_source_totals(
    resolved_records: list[dict],
    metric_ids: list[str],
) -> dict:
    totals = {
        DIMENSION_PAESE:
            zero_metric_totals(
                metric_ids
            ),

        DIMENSION_ENTE:
            zero_metric_totals(
                metric_ids
            ),
    }

    for record in resolved_records:
        dimension = record[
            "dimension"
        ]

        if dimension not in totals:
            raise RuntimeError(
                "Dimensione statistica "
                "non valida nei totali."
            )

        add_metric_values(
            totals[
                dimension
            ],
            record[
                "values"
            ],
        )

    return totals


# ============================================================
# BUILD DOCUMENTO STATISTICHE
# ============================================================

def build_statistics_document(
    *,
    fetched: dict,
    parsed: dict,
    resolved: dict,
    crosscheck: dict,
    entities: list[dict],
    countries: list[dict],
) -> dict:
    validate_fetched_statistics(
        fetched
    )

    validate_cai_entity_registry(
        entities
    )

    validate_cai_country_registry(
        countries
    )

    validate_resolved_statistics(
        resolved,
        entities=entities,
        countries=countries,
    )

    validate_statistics_crosscheck(
        crosscheck
    )

    if (
        fetched.get(
            "fetch_version"
        )
        != CAI_STATISTICS_FETCH_VERSION
    ):
        raise RuntimeError(
            "Versione fetch statistiche "
            "inattesa."
        )

    if (
        parsed.get(
            "parser_version"
        )
        != CAI_STATISTICS_PARSER_VERSION
    ):
        raise RuntimeError(
            "Versione parser statistiche "
            "inattesa."
        )

    if (
        resolved.get(
            "resolver_version"
        )
        != CAI_STATISTICS_RESOLVER_VERSION
    ):
        raise RuntimeError(
            "Versione resolver statistiche "
            "inattesa."
        )

    if (
        crosscheck.get(
            "crosscheck_version"
        )
        != CAI_STATISTICS_CROSSCHECK_VERSION
    ):
        raise RuntimeError(
            "Versione crosscheck statistiche "
            "inattesa."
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
            "Dimensioni parser statistiche "
            "incomplete."
        )

    for dimension in (
        DIMENSION_PAESE,
        DIMENSION_ENTE,
    ):
        validate_parsed_statistics_dimension(
            dimensions[
                dimension
            ]
        )

    # ========================================================
    # STESSO PERIODO IN TUTTI GLI STADI
    # ========================================================

    for field in (
        "period_kind",
        "year",
        "period_start",
        "period_end",
    ):
        values = {
            fetched.get(
                field
            ),
            parsed.get(
                field
            ),
            resolved.get(
                field
            ),
            crosscheck.get(
                field
            ),
        }

        if len(
            values
        ) != 1:
            raise RuntimeError(
                "Periodo statistiche "
                "incoerente nel campo "
                f"{field}: {values!r}"
            )

    # ========================================================
    # FAIL-CLOSED RISOLUZIONE
    # ========================================================

    if (
        resolved[
            "counts"
        ][
            "unresolved_records"
        ]
        != 0
    ):
        raise RuntimeError(
            "Impossibile persistere "
            "record non risolti."
        )

    if (
        resolved[
            "counts"
        ][
            "semantic_queue_items"
        ]
        != 0
    ):
        raise RuntimeError(
            "Impossibile persistere con "
            "semantic queue non vuota."
        )

    metric_columns = copy.deepcopy(
        parsed[
            "metric_columns"
        ]
    )

    metric_ids = (
        metric_ids_from_columns(
            metric_columns
        )
    )

    if (
        crosscheck.get(
            "metric_ids"
        )
        != metric_ids
    ):
        raise RuntimeError(
            "Metriche parser/crosscheck "
            "incoerenti."
        )

    # ========================================================
    # FONTI SENZA PDF BYTES
    # ========================================================

    sources = {}

    for dimension in (
        DIMENSION_PAESE,
        DIMENSION_ENTE,
    ):
        sources[
            dimension
        ] = source_metadata(
            fetched[
                "sources"
            ][
                dimension
            ]
        )

    # ========================================================
    # AGGREGAZIONE CANONICA
    #
    # Una coppia canonica può avere N righe nello stesso PDF.
    # Le righe restano distinte in source_rows.
    # I valori sono sommati soltanto all'interno della stessa
    # attestazione/dimensione.
    # ========================================================

    groups = {}

    for record in (
        resolved[
            "records"
        ]
    ):
        if not record[
            "fully_resolved"
        ]:
            raise RuntimeError(
                "Record resolver non "
                "completamente risolto."
            )

        pair_key = canonical_pair_key(
            record
        )

        group = groups.get(
            pair_key
        )

        if group is None:
            group = {
                "entity_id":
                    record[
                        "entity_id"
                    ],

                "country_id":
                    record[
                        "country_id"
                    ],

                "country_code":
                    record[
                        "country_code"
                    ],

                "country_unassigned":
                    bool(
                        record[
                            "country_unassigned"
                        ]
                    ),

                "records_by_dimension": {
                    DIMENSION_PAESE:
                        [],

                    DIMENSION_ENTE:
                        [],
                },
            }

            groups[
                pair_key
            ] = group

        else:
            if (
                group[
                    "entity_id"
                ]
                != record[
                    "entity_id"
                ]
                or group[
                    "country_id"
                ]
                != record[
                    "country_id"
                ]
                or group[
                    "country_code"
                ]
                != record[
                    "country_code"
                ]
                or group[
                    "country_unassigned"
                ]
                != bool(
                    record[
                        "country_unassigned"
                    ]
                )
            ):
                raise RuntimeError(
                    "Collisione identità "
                    "canonica statistiche."
                )

        dimension = record[
            "dimension"
        ]

        if dimension not in {
            DIMENSION_PAESE,
            DIMENSION_ENTE,
        }:
            raise RuntimeError(
                "Dimensione record "
                "statistico non valida."
            )

        group[
            "records_by_dimension"
        ][
            dimension
        ].append(
            record
        )

    # ========================================================
    # RECORD CANONICI
    # ========================================================

    records = []

    for pair_key in sorted(
        groups,
        key=lambda item: (
            item[
                0
            ],
            item[
                1
            ],
        ),
    ):
        group = groups[
            pair_key
        ]

        attestations = []

        for dimension in (
            DIMENSION_PAESE,
            DIMENSION_ENTE,
        ):
            dimension_records = (
                group[
                    "records_by_dimension"
                ][
                    dimension
                ]
            )

            if not dimension_records:
                continue

            attestations.append(
                build_dimension_attestation(
                    dimension=dimension,
                    resolved_records=(
                        dimension_records
                    ),
                    metric_ids=metric_ids,
                    source=(
                        sources[
                            dimension
                        ]
                    ),
                )
            )

        consensus = (
            build_record_consensus(
                attestations,
                metric_ids,
            )
        )

        statistics_id = (
            stable_statistics_id(
                period_start=(
                    parsed[
                        "period_start"
                    ]
                ),
                period_end=(
                    parsed[
                        "period_end"
                    ]
                ),
                entity_id=(
                    group[
                        "entity_id"
                    ]
                ),
                country_id=(
                    group[
                        "country_id"
                    ]
                ),
                country_unassigned=(
                    group[
                        "country_unassigned"
                    ]
                ),
            )
        )

        records.append({
            "statistics_id":
                statistics_id,

            "entity_id":
                group[
                    "entity_id"
                ],

            "country_id":
                group[
                    "country_id"
                ],

            "country_code":
                group[
                    "country_code"
                ],

            "country_unassigned":
                group[
                    "country_unassigned"
                ],

            "attestations":
                attestations,

            "consensus":
                consensus,
        })

    # ========================================================
    # TOTALI GREZZI PER PDF
    # ========================================================

    source_totals = (
        calculate_source_totals(
            resolved[
                "records"
            ],
            metric_ids,
        )
    )

    # ========================================================
    # INDICI ANOMALIE
    # ========================================================

    current_country_ids = {
        country[
            "country_id"
        ]
        for country
        in countries
    }

    conflict_ids = []
    single_source_ids = []
    single_source_assigned_ids = []
    unassigned_ids = []
    lexicon_only_ids = []
    multirow_attestations = []

    source_row_count = 0
    dimension_attestation_count = 0
    dual_source_count = 0

    for record in records:
        statistics_id = record[
            "statistics_id"
        ]

        attestations = record[
            "attestations"
        ]

        dimension_attestation_count += (
            len(
                attestations
            )
        )

        if len(
            attestations
        ) == 2:
            dual_source_count += 1

        for attestation in attestations:
            row_count = attestation[
                "source_row_count"
            ]

            source_row_count += row_count

            if row_count > 1:
                multirow_attestations.append({
                    "statistics_id":
                        statistics_id,

                    "dimension":
                        attestation[
                            "dimension"
                        ],

                    "source_row_count":
                        row_count,
                })

        consensus_status = (
            record[
                "consensus"
            ][
                "status"
            ]
        )

        if (
            consensus_status
            == CONSENSUS_CONFLICT
        ):
            conflict_ids.append(
                statistics_id
            )

        if (
            consensus_status
            == CONSENSUS_SINGLE_SOURCE
        ):
            single_source_ids.append(
                statistics_id
            )

            if not record[
                "country_unassigned"
            ]:
                single_source_assigned_ids.append(
                    statistics_id
                )

        if record[
            "country_unassigned"
        ]:
            unassigned_ids.append(
                statistics_id
            )

        country_id = record[
            "country_id"
        ]

        if (
            country_id is not None
            and country_id
            not in current_country_ids
        ):
            lexicon_only_ids.append(
                statistics_id
            )

    # ========================================================
    # CROSSCHECK JSON-NATIVE
    #
    # Il report grezzo può contenere tuple Python interne.
    # Il documento persistente deve invece essere stabile
    # prima e dopo un roundtrip JSON.
    # ========================================================

    persisted_crosscheck = (
        json_native_copy(
            crosscheck
        )
    )

    validate_statistics_crosscheck(
        persisted_crosscheck
    )

    document = {
        "schema_version":
            CAI_STATISTICS_SCHEMA_VERSION,

        "storage_version":
            CAI_STATISTICS_STORAGE_VERSION,

        "build_versions": {
            "fetch":
                fetched[
                    "fetch_version"
                ],

            "parser":
                parsed[
                    "parser_version"
                ],

            "resolver":
                resolved[
                    "resolver_version"
                ],

            "crosscheck":
                crosscheck[
                    "crosscheck_version"
                ],

            "entity_aliases":
                resolved.get(
                    "entity_aliases_version"
                ),

            "country_lexicon":
                resolved.get(
                    "country_lexicon_version"
                ),
        },

        "period": {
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
        },

        "index_url":
            fetched[
                "index_url"
            ],

        "sources":
            sources,

        "metric_columns":
            metric_columns,

        "source_totals":
            source_totals,

        "records":
            records,

        "anomalies": {
            "conflict_record_ids":
                conflict_ids,

            "single_source_record_ids":
                single_source_ids,

            "single_source_assigned_record_ids":
                single_source_assigned_ids,

            "unassigned_country_record_ids":
                unassigned_ids,

            "lexicon_only_country_record_ids":
                lexicon_only_ids,

            "multirow_dimension_attestations":
                multirow_attestations,

            "source_crosscheck":
                persisted_crosscheck,
        },

        "counts": {
            "source_rows":
                source_row_count,

            "dimension_attestations":
                dimension_attestation_count,

            "canonical_records":
                len(
                    records
                ),

            "dual_source_records":
                dual_source_count,

            "single_source_records":
                len(
                    single_source_ids
                ),

            "single_source_assigned_records":
                len(
                    single_source_assigned_ids
                ),

            "conflict_records":
                len(
                    conflict_ids
                ),

            "unassigned_country_records":
                len(
                    unassigned_ids
                ),

            "lexicon_only_country_records":
                len(
                    lexicon_only_ids
                ),

            "multirow_dimension_attestations":
                len(
                    multirow_attestations
                ),

            "semantic_queue_items":
                resolved[
                    "counts"
                ][
                    "semantic_queue_items"
                ],
        },
    }

    validate_statistics_document(
        document,
        entities=entities,
        countries=countries,
    )

    return document


# ============================================================
# VALIDAZIONE DOCUMENTO
# ============================================================

def validate_statistics_document(
    document: dict,
    *,
    entities: list[dict],
    countries: list[dict],
) -> list[str]:
    if not isinstance(
        document,
        dict,
    ):
        raise RuntimeError(
            "Documento statistiche "
            "non-oggetto."
        )

    if (
        document.get(
            "schema_version"
        )
        != CAI_STATISTICS_SCHEMA_VERSION
    ):
        raise RuntimeError(
            "Schema statistiche "
            "non valido."
        )

    if (
        document.get(
            "storage_version"
        )
        != CAI_STATISTICS_STORAGE_VERSION
    ):
        raise RuntimeError(
            "Versione storage "
            "statistiche non valida."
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
        for entity
        in entities
    }

    valid_country_ids = set()

    for code in lexicon[
        "by_code"
    ]:
        valid_country_ids.add(
            stable_cai_country_id(
                code
            )
        )

    current_country_ids = {
        country[
            "country_id"
        ]
        for country
        in countries
    }

    # ========================================================
    # PERIODO
    # ========================================================

    period = document.get(
        "period"
    )

    if not isinstance(
        period,
        dict,
    ):
        raise RuntimeError(
            "Periodo statistiche "
            "mancante."
        )

    if set(
        period
    ) != {
        "period_kind",
        "year",
        "period_start",
        "period_end",
    }:
        raise RuntimeError(
            "Schema periodo statistiche "
            "incoerente."
        )

    # ========================================================
    # FONTI
    # ========================================================

    sources = document.get(
        "sources"
    )

    if (
        not isinstance(
            sources,
            dict,
        )
        or set(
            sources
        )
        != {
            DIMENSION_PAESE,
            DIMENSION_ENTE,
        }
    ):
        raise RuntimeError(
            "Sources statistiche "
            "non valide."
        )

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
                f"Fonte {dimension} "
                "non-oggetto."
            )

        if "pdf_bytes" in source:
            raise RuntimeError(
                "pdf_bytes non deve essere "
                "persistito."
            )

        if (
            source.get(
                "dimension"
            )
            != dimension
        ):
            raise RuntimeError(
                f"Fonte {dimension} "
                "incoerente."
            )

        pdf_hash = source.get(
            "pdf_sha256"
        )

        if (
            not isinstance(
                pdf_hash,
                str,
            )
            or len(
                pdf_hash
            )
            != 64
        ):
            raise RuntimeError(
                f"Hash PDF {dimension} "
                "non valido."
            )

        pdf_size = source.get(
            "pdf_size_bytes"
        )

        if (
            not isinstance(
                pdf_size,
                int,
            )
            or isinstance(
                pdf_size,
                bool,
            )
            or pdf_size <= 0
        ):
            raise RuntimeError(
                f"Dimensione PDF "
                f"{dimension} non valida."
            )

    # ========================================================
    # METRICHE
    # ========================================================

    metric_columns = document.get(
        "metric_columns"
    )

    metric_ids = (
        metric_ids_from_columns(
            metric_columns
        )
    )

    source_totals = document.get(
        "source_totals"
    )

    if (
        not isinstance(
            source_totals,
            dict,
        )
        or set(
            source_totals
        )
        != {
            DIMENSION_PAESE,
            DIMENSION_ENTE,
        }
    ):
        raise RuntimeError(
            "source_totals non validi."
        )

    for dimension in (
        DIMENSION_PAESE,
        DIMENSION_ENTE,
    ):
        totals = source_totals[
            dimension
        ]

        validate_metric_values(
            totals,
            metric_ids,
        )

    # ========================================================
    # RECORD
    # ========================================================

    records = document.get(
        "records"
    )

    if not isinstance(
        records,
        list,
    ):
        raise RuntimeError(
            "records statistiche "
            "non-lista."
        )

    seen_ids = set()
    seen_pairs = set()

    recomputed_source_totals = {
        DIMENSION_PAESE:
            zero_metric_totals(
                metric_ids
            ),

        DIMENSION_ENTE:
            zero_metric_totals(
                metric_ids
            ),
    }

    conflict_ids = []
    single_source_ids = []
    single_source_assigned_ids = []
    unassigned_ids = []
    lexicon_only_ids = []
    multirow_attestations = []

    source_row_count = 0
    dimension_attestation_count = 0
    dual_source_count = 0

    for index, record in enumerate(
        records,
        start=1,
    ):
        if not isinstance(
            record,
            dict,
        ):
            raise RuntimeError(
                f"Record statistico "
                f"{index} non-oggetto."
            )

        statistics_id = record.get(
            "statistics_id"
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

        if (
            not isinstance(
                statistics_id,
                str,
            )
            or not statistics_id.startswith(
                STATISTICS_ID_PREFIX
            )
        ):
            raise RuntimeError(
                f"Record {index}: "
                "statistics_id non valido."
            )

        if statistics_id in seen_ids:
            raise RuntimeError(
                "statistics_id duplicato."
            )

        if (
            entity_id
            not in valid_entity_ids
        ):
            raise RuntimeError(
                f"Record {index}: "
                "entity_id inesistente."
            )

        if country_unassigned:
            if (
                country_id is not None
                or country_code is not None
            ):
                raise RuntimeError(
                    f"Record {index}: "
                    "UNASSIGNED incoerente."
                )

            pair_key = (
                entity_id,
                UNASSIGNED_COUNTRY_TOKEN,
            )

            unassigned_ids.append(
                statistics_id
            )

        else:
            if (
                country_id
                not in valid_country_ids
            ):
                raise RuntimeError(
                    f"Record {index}: "
                    "country_id non valido."
                )

            if (
                not isinstance(
                    country_code,
                    str,
                )
                or len(
                    country_code
                )
                != 2
            ):
                raise RuntimeError(
                    f"Record {index}: "
                    "country_code non valido."
                )

            expected_country_id = (
                stable_cai_country_id(
                    country_code
                )
            )

            if (
                country_id
                != expected_country_id
            ):
                raise RuntimeError(
                    f"Record {index}: "
                    "country_id/country_code "
                    "incoerenti."
                )

            pair_key = (
                entity_id,
                country_id,
            )

            if (
                country_id
                not in current_country_ids
            ):
                lexicon_only_ids.append(
                    statistics_id
                )

        if pair_key in seen_pairs:
            raise RuntimeError(
                "Coppia statistica "
                "canonica duplicata."
            )

        expected_statistics_id = (
            stable_statistics_id(
                period_start=(
                    period[
                        "period_start"
                    ]
                ),
                period_end=(
                    period[
                        "period_end"
                    ]
                ),
                entity_id=entity_id,
                country_id=country_id,
                country_unassigned=(
                    country_unassigned
                ),
            )
        )

        if (
            statistics_id
            != expected_statistics_id
        ):
            raise RuntimeError(
                f"Record {index}: "
                "statistics_id incoerente."
            )

        # ====================================================
        # ATTESTAZIONI
        # ====================================================

        attestations = record.get(
            "attestations"
        )

        if (
            not isinstance(
                attestations,
                list,
            )
            or not attestations
            or len(
                attestations
            )
            > 2
        ):
            raise RuntimeError(
                f"Record {index}: "
                "attestations non valide."
            )

        seen_dimensions = set()

        for attestation in attestations:
            if not isinstance(
                attestation,
                dict,
            ):
                raise RuntimeError(
                    f"Record {index}: "
                    "attestazione non-oggetto."
                )

            dimension = attestation.get(
                "dimension"
            )

            if dimension not in {
                DIMENSION_PAESE,
                DIMENSION_ENTE,
            }:
                raise RuntimeError(
                    f"Record {index}: "
                    "dimension attestazione "
                    "non valida."
                )

            if dimension in seen_dimensions:
                raise RuntimeError(
                    f"Record {index}: "
                    "dimension attestazione "
                    "duplicata."
                )

            seen_dimensions.add(
                dimension
            )

            source_rows = (
                attestation.get(
                    "source_rows"
                )
            )

            if (
                not isinstance(
                    source_rows,
                    list,
                )
                or not source_rows
            ):
                raise RuntimeError(
                    f"Record {index}: "
                    "source_rows non validi."
                )

            if (
                attestation.get(
                    "source_row_count"
                )
                != len(
                    source_rows
                )
            ):
                raise RuntimeError(
                    f"Record {index}: "
                    "source_row_count "
                    "incoerente."
                )

            sorted_rows = sorted(
                source_rows,
                key=source_row_sort_key,
            )

            if source_rows != sorted_rows:
                raise RuntimeError(
                    f"Record {index}: "
                    "source_rows non "
                    "deterministici."
                )

            aggregated_values = (
                aggregate_source_rows(
                    source_rows,
                    metric_ids,
                )
            )

            if (
                attestation.get(
                    "values"
                )
                != aggregated_values
            ):
                raise RuntimeError(
                    f"Record {index}: "
                    "valori aggregati "
                    "attestazione incoerenti."
                )

            for source_row in source_rows:
                source_row_count += 1

                add_metric_values(
                    recomputed_source_totals[
                        dimension
                    ],
                    source_row[
                        "values"
                    ],
                )

            dimension_attestation_count += 1

            if len(
                source_rows
            ) > 1:
                multirow_attestations.append({
                    "statistics_id":
                        statistics_id,

                    "dimension":
                        dimension,

                    "source_row_count":
                        len(
                            source_rows
                        ),
                })

            if (
                attestation.get(
                    "source_url"
                )
                != sources[
                    dimension
                ][
                    "url"
                ]
            ):
                raise RuntimeError(
                    f"Record {index}: "
                    "source_url incoerente."
                )

            if (
                attestation.get(
                    "source_pdf_sha256"
                )
                != sources[
                    dimension
                ][
                    "pdf_sha256"
                ]
            ):
                raise RuntimeError(
                    f"Record {index}: "
                    "hash fonte incoerente."
                )

        if len(
            attestations
        ) == 2:
            dual_source_count += 1

        expected_consensus = (
            build_record_consensus(
                attestations,
                metric_ids,
            )
        )

        if (
            record.get(
                "consensus"
            )
            != expected_consensus
        ):
            raise RuntimeError(
                f"Record {index}: "
                "consensus incoerente."
            )

        status = expected_consensus[
            "status"
        ]

        if (
            status
            == CONSENSUS_CONFLICT
        ):
            conflict_ids.append(
                statistics_id
            )

        if (
            status
            == CONSENSUS_SINGLE_SOURCE
        ):
            single_source_ids.append(
                statistics_id
            )

            if not country_unassigned:
                single_source_assigned_ids.append(
                    statistics_id
                )

        seen_ids.add(
            statistics_id
        )

        seen_pairs.add(
            pair_key
        )

    # ========================================================
    # TOTALI
    # ========================================================

    if (
        recomputed_source_totals
        != source_totals
    ):
        raise RuntimeError(
            "source_totals non coerenti "
            "con source_rows."
        )

    # ========================================================
    # ANOMALIE
    # ========================================================

    anomalies = document.get(
        "anomalies"
    )

    if not isinstance(
        anomalies,
        dict,
    ):
        raise RuntimeError(
            "anomalies statistiche "
            "mancanti."
        )

    expected_anomaly_lists = {
        "conflict_record_ids":
            conflict_ids,

        "single_source_record_ids":
            single_source_ids,

        "single_source_assigned_record_ids":
            single_source_assigned_ids,

        "unassigned_country_record_ids":
            unassigned_ids,

        "lexicon_only_country_record_ids":
            lexicon_only_ids,

        "multirow_dimension_attestations":
            multirow_attestations,
    }

    for key, expected in (
        expected_anomaly_lists.items()
    ):
        if (
            anomalies.get(
                key
            )
            != expected
        ):
            raise RuntimeError(
                "Anomalia "
                f"{key} incoerente."
            )

    source_crosscheck = (
        anomalies.get(
            "source_crosscheck"
        )
    )

    validate_statistics_crosscheck(
        source_crosscheck
    )

    # Il crosscheck persistito deve essere JSON-native.
    if (
        json_native_copy(
            source_crosscheck
        )
        != source_crosscheck
    ):
        raise RuntimeError(
            "source_crosscheck non "
            "JSON-native."
        )

    # ========================================================
    # COUNTS
    # ========================================================

    counts = document.get(
        "counts"
    )

    if not isinstance(
        counts,
        dict,
    ):
        raise RuntimeError(
            "counts statistiche "
            "mancanti."
        )

    expected_counts = {
        "source_rows":
            source_row_count,

        "dimension_attestations":
            dimension_attestation_count,

        "canonical_records":
            len(
                records
            ),

        "dual_source_records":
            dual_source_count,

        "single_source_records":
            len(
                single_source_ids
            ),

        "single_source_assigned_records":
            len(
                single_source_assigned_ids
            ),

        "conflict_records":
            len(
                conflict_ids
            ),

        "unassigned_country_records":
            len(
                unassigned_ids
            ),

        "lexicon_only_country_records":
            len(
                lexicon_only_ids
            ),

        "multirow_dimension_attestations":
            len(
                multirow_attestations
            ),

        "semantic_queue_items":
            0,
    }

    if counts != expected_counts:
        raise RuntimeError(
            "counts statistiche "
            "incoerenti."
        )

    # ========================================================
    # JSON SERIALIZZABILE + ROUNDTRIP IDENTICO
    # ========================================================

    serialized = json.dumps(
        document,
        ensure_ascii=False,
        sort_keys=True,
    )

    roundtrip = json.loads(
        serialized
    )

    if roundtrip != document:
        raise RuntimeError(
            "Documento statistiche non "
            "JSON-native: il roundtrip "
            "JSON modifica la struttura."
        )

    return []


# ============================================================
# SERIALIZZAZIONE DETERMINISTICA
# ============================================================

def statistics_document_json_bytes(
    document: dict,
    *,
    entities: list[dict],
    countries: list[dict],
) -> bytes:
    validate_statistics_document(
        document,
        entities=entities,
        countries=countries,
    )

    text = json.dumps(
        document,
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    )

    return (
        text
        + "\n"
    ).encode(
        "utf-8"
    )