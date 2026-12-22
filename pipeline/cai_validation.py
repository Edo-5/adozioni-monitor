from pipeline.cai_storage import (
    validate_cai_sources_document,
)

from pipeline.cai_entity_storage import (
    validate_cai_entities_document,
)

from pipeline.cai_country_storage import (
    validate_cai_countries_document,
)

from pipeline.cai_relation_storage import (
    validate_cai_relations_document,
)

from pipeline.cai_country_lexicon import (
    stable_cai_country_id,
    validate_country_lexicon,
)

from pipeline.cai_statistics_storage import (
    validate_statistics_document,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_GLOBAL_VALIDATION_VERSION = "1.1"
CAI_SCOPE = "CAI_GLOBAL"


# ============================================================
# HELPER
# ============================================================

def _require_document(
    value: dict,
    name: str,
) -> dict:
    if not isinstance(
        value,
        dict,
    ):
        raise RuntimeError(
            f"{name} non è un documento."
        )

    return value


def _require_list(
    document: dict,
    key: str,
    name: str,
) -> list:
    value = document.get(
        key
    )

    if not isinstance(
        value,
        list,
    ):
        raise RuntimeError(
            f"{name}.{key} non è una lista."
        )

    return value


# ============================================================
# VALIDAZIONE GLOBALE
# ============================================================

def validate_cai_global_state(
    *,
    sources_document: dict,
    entities_document: dict,
    countries_document: dict,
    relations_document: dict,
    statistics_document: dict,
    lexicon: dict,
) -> dict:
    sources_document = (
        _require_document(
            sources_document,
            "FONTI_CAI",
        )
    )

    entities_document = (
        _require_document(
            entities_document,
            "ENTI_CAI",
        )
    )

    countries_document = (
        _require_document(
            countries_document,
            "PAESI_CAI",
        )
    )

    relations_document = (
        _require_document(
            relations_document,
            "ENTE_PAESE_CAI",
        )
    )

    statistics_document = (
        _require_document(
            statistics_document,
            "STATISTICHE_CAI",
        )
    )

    # ========================================================
    # LESSICO
    # ========================================================

    if (
        validate_country_lexicon(
            lexicon
        )
        != []
    ):
        raise RuntimeError(
            "Lessico paesi CAI non valido."
        )

    # ========================================================
    # SCOPE DOCUMENTI CORE
    #
    # statistiche.json ha un proprio schema e non replica
    # il campo scope dei documenti core.
    # ========================================================

    for name, document in (
        (
            "FONTI_CAI",
            sources_document,
        ),
        (
            "ENTI_CAI",
            entities_document,
        ),
        (
            "PAESI_CAI",
            countries_document,
        ),
        (
            "ENTE_PAESE_CAI",
            relations_document,
        ),
    ):
        if (
            document.get(
                "scope"
            )
            != CAI_SCOPE
        ):
            raise RuntimeError(
                f"{name}: scope non valido."
            )

    # ========================================================
    # RECORD CORE
    # ========================================================

    sources = (
        _require_list(
            sources_document,
            "sources",
            "FONTI_CAI",
        )
    )

    entities = (
        _require_list(
            entities_document,
            "entities",
            "ENTI_CAI",
        )
    )

    countries = (
        _require_list(
            countries_document,
            "countries",
            "PAESI_CAI",
        )
    )

    relations = (
        _require_list(
            relations_document,
            "relations",
            "ENTE_PAESE_CAI",
        )
    )

    semantic_queue = (
        _require_list(
            relations_document,
            "semantic_queue",
            "ENTE_PAESE_CAI",
        )
    )

    structural_errors = (
        _require_list(
            relations_document,
            "structural_errors",
            "ENTE_PAESE_CAI",
        )
    )

    statistics_records = (
        _require_list(
            statistics_document,
            "records",
            "STATISTICHE_CAI",
        )
    )

    # ========================================================
    # ID SET
    # ========================================================

    source_ids = {
        source[
            "source_id"
        ]
        for source
        in sources
    }

    entity_ids = {
        entity[
            "entity_id"
        ]
        for entity
        in entities
    }

    country_ids = {
        country[
            "country_id"
        ]
        for country
        in countries
    }

    relation_ids = {
        relation[
            "relation_id"
        ]
        for relation
        in relations
    }

    relation_keys = {
        relation[
            "relation_key"
        ]
        for relation
        in relations
    }

    valid_lexicon_country_ids = {
        stable_cai_country_id(
            code
        )
        for code
        in lexicon[
            "by_code"
        ]
    }

    statistics_ids = {
        record[
            "statistics_id"
        ]
        for record
        in statistics_records
    }

    # ========================================================
    # UNICITÀ
    # ========================================================

    if (
        len(source_ids)
        != len(sources)
    ):
        raise RuntimeError(
            "source_id globali non univoci."
        )

    if (
        len(entity_ids)
        != len(entities)
    ):
        raise RuntimeError(
            "entity_id globali non univoci."
        )

    if (
        len(country_ids)
        != len(countries)
    ):
        raise RuntimeError(
            "country_id globali non univoci."
        )

    if (
        len(relation_ids)
        != len(relations)
    ):
        raise RuntimeError(
            "relation_id globali non univoci."
        )

    if not relation_keys:
        raise RuntimeError(
            "relation_key globali mancanti."
        )

    if (
        len(statistics_ids)
        != len(statistics_records)
    ):
        raise RuntimeError(
            "statistics_id globali non univoci."
        )

    # ========================================================
    # VALIDATORI LOCALI
    # ========================================================

    if (
        validate_cai_sources_document(
            sources_document
        )
        != []
    ):
        raise RuntimeError(
            "FONTI_CAI non valido."
        )

    if (
        validate_cai_entities_document(
            entities_document,
            valid_source_ids=source_ids,
        )
        != []
    ):
        raise RuntimeError(
            "ENTI_CAI non valido."
        )

    if (
        validate_cai_countries_document(
            countries_document,
            lexicon=lexicon,
            valid_source_ids=source_ids,
            valid_relation_ids=relation_ids,
        )
        != []
    ):
        raise RuntimeError(
            "PAESI_CAI non valido."
        )

    if (
        validate_cai_relations_document(
            relations_document,
            valid_entity_ids=entity_ids,
            valid_source_ids=source_ids,
            valid_country_ids=country_ids,
        )
        != []
    ):
        raise RuntimeError(
            "ENTE_PAESE_CAI non valido."
        )

    if (
        validate_statistics_document(
            statistics_document,
            entities=entities,
            countries=countries,
        )
        != []
    ):
        raise RuntimeError(
            "STATISTICHE_CAI non valido."
        )

    # ========================================================
    # FAIL-CLOSED PRODUZIONE CORE
    # ========================================================

    if semantic_queue:
        raise RuntimeError(
            "Stato CAI globale non chiuso: "
            f"{len(semantic_queue)} elementi "
            "nella semantic queue relazioni."
        )

    if structural_errors:
        raise RuntimeError(
            "Stato CAI globale non chiuso: "
            f"{len(structural_errors)} "
            "errori strutturali."
        )

    if not sources:
        raise RuntimeError(
            "FONTI_CAI vuoto."
        )

    if not entities:
        raise RuntimeError(
            "ENTI_CAI vuoto."
        )

    if not countries:
        raise RuntimeError(
            "PAESI_CAI vuoto."
        )

    if not relations:
        raise RuntimeError(
            "ENTE_PAESE_CAI vuoto."
        )

    if not statistics_records:
        raise RuntimeError(
            "STATISTICHE_CAI vuoto."
        )

    statistics_counts = (
        statistics_document.get(
            "counts"
        )
    )

    if not isinstance(
        statistics_counts,
        dict,
    ):
        raise RuntimeError(
            "STATISTICHE_CAI.counts "
            "non valido."
        )

    if (
        statistics_counts.get(
            "semantic_queue_items"
        )
        != 0
    ):
        raise RuntimeError(
            "Stato CAI globale non chiuso: "
            "semantic queue statistiche "
            "non vuota."
        )

    # ========================================================
    # JOIN ESPLICITE RELAZIONI
    # ========================================================

    for index, relation in enumerate(
        relations,
        start=1,
    ):
        entity_id = relation.get(
            "entity_id"
        )

        country_id = relation.get(
            "country_id"
        )

        source_id = relation.get(
            "source_id"
        )

        if entity_id not in entity_ids:
            raise RuntimeError(
                f"Relazione {index}: "
                f"entity_id orfano "
                f"{entity_id!r}."
            )

        if country_id not in country_ids:
            raise RuntimeError(
                f"Relazione {index}: "
                f"country_id orfano "
                f"{country_id!r}."
            )

        if source_id not in source_ids:
            raise RuntimeError(
                f"Relazione {index}: "
                f"source_id orfano "
                f"{source_id!r}."
            )

    # ========================================================
    # JOIN ESPLICITE PAESI → RELAZIONI / FONTI
    # ========================================================

    for index, country in enumerate(
        countries,
        start=1,
    ):
        country_relation_ids = (
            country.get(
                "relation_ids"
            )
        )

        country_source_ids = (
            country.get(
                "source_ids"
            )
        )

        if not isinstance(
            country_relation_ids,
            list,
        ):
            raise RuntimeError(
                f"Paese {index}: "
                "relation_ids non è una lista."
            )

        if not isinstance(
            country_source_ids,
            list,
        ):
            raise RuntimeError(
                f"Paese {index}: "
                "source_ids non è una lista."
            )

        for relation_id in (
            country_relation_ids
        ):
            if (
                relation_id
                not in relation_ids
            ):
                raise RuntimeError(
                    f"Paese {index}: "
                    "relation_id orfano "
                    f"{relation_id!r}."
                )

        for source_id in (
            country_source_ids
        ):
            if (
                source_id
                not in source_ids
            ):
                raise RuntimeError(
                    f"Paese {index}: "
                    "source_id orfano "
                    f"{source_id!r}."
                )

    # ========================================================
    # JOIN ESPLICITE STATISTICHE
    #
    # entity_id deve appartenere sempre al registry ENTI.
    #
    # country_id può:
    # - appartenere al registry PAESI operativo corrente;
    # - essere un Paese valido del lessico CAI/Babel ma non
    #   presente nelle relazioni operative correnti;
    # - essere None solo per "non indicato".
    # ========================================================

    statistics_entity_ids = set()
    statistics_country_ids = set()
    statistics_lexicon_only_country_ids = set()
    statistics_unassigned_count = 0

    for index, record in enumerate(
        statistics_records,
        start=1,
    ):
        entity_id = record.get(
            "entity_id"
        )

        country_id = record.get(
            "country_id"
        )

        country_unassigned = bool(
            record.get(
                "country_unassigned"
            )
        )

        if entity_id not in entity_ids:
            raise RuntimeError(
                f"Statistica {index}: "
                f"entity_id orfano "
                f"{entity_id!r}."
            )

        statistics_entity_ids.add(
            entity_id
        )

        if country_unassigned:
            if country_id is not None:
                raise RuntimeError(
                    f"Statistica {index}: "
                    "country_unassigned con "
                    "country_id valorizzato."
                )

            statistics_unassigned_count += 1
            continue

        if (
            country_id
            not in valid_lexicon_country_ids
        ):
            raise RuntimeError(
                f"Statistica {index}: "
                f"country_id fuori lessico "
                f"{country_id!r}."
            )

        statistics_country_ids.add(
            country_id
        )

        if country_id not in country_ids:
            statistics_lexicon_only_country_ids.add(
                country_id
            )

    # ========================================================
    # COERENZA COUNTS STATISTICHE
    # ========================================================

    if (
        statistics_counts.get(
            "canonical_records"
        )
        != len(
            statistics_records
        )
    ):
        raise RuntimeError(
            "STATISTICHE_CAI: "
            "canonical_records incoerente."
        )

    if (
        statistics_counts.get(
            "unassigned_country_records"
        )
        != statistics_unassigned_count
    ):
        raise RuntimeError(
            "STATISTICHE_CAI: "
            "unassigned_country_records "
            "incoerente."
        )

    # Il count lexicon_only del documento è per record,
    # non per Paese distinto: la verifica puntuale completa
    # resta responsabilità del validator locale dello storage.

    # ========================================================
    # COVERAGE CORE
    # ========================================================

    referenced_entity_ids = {
        relation[
            "entity_id"
        ]
        for relation
        in relations
    }

    referenced_country_ids = {
        relation[
            "country_id"
        ]
        for relation
        in relations
    }

    referenced_source_ids = {
        relation[
            "source_id"
        ]
        for relation
        in relations
    }

    entities_without_relations = (
        entity_ids
        - referenced_entity_ids
    )

    countries_without_relations = (
        country_ids
        - referenced_country_ids
    )

    if countries_without_relations:
        raise RuntimeError(
            "PAESI_CAI contiene paesi senza "
            "alcuna relazione: "
            + ", ".join(
                sorted(
                    countries_without_relations
                )
            )
        )

    sources_without_relations = (
        source_ids
        - referenced_source_ids
    )

    if sources_without_relations:
        raise RuntimeError(
            "FONTI_CAI contiene fonti senza "
            "alcuna relazione: "
            + ", ".join(
                sorted(
                    sources_without_relations
                )
            )
        )

    # ========================================================
    # REPORT
    #
    # I conflitti statistici documentati non rendono lo stato
    # globale invalido: sono fatti della fonte ufficiale da
    # preservare, non errori della pipeline.
    # ========================================================

    report = {
        "validation_version":
            CAI_GLOBAL_VALIDATION_VERSION,

        "scope":
            CAI_SCOPE,

        "status":
            "OK",

        "counts": {
            "sources":
                len(
                    sources
                ),

            "entities":
                len(
                    entities
                ),

            "countries":
                len(
                    countries
                ),

            "relations":
                len(
                    relations
                ),

            "relation_keys":
                len(
                    relation_keys
                ),

            "semantic_queue":
                len(
                    semantic_queue
                ),

            "structural_errors":
                len(
                    structural_errors
                ),

            "entities_with_relations":
                len(
                    referenced_entity_ids
                ),

            "entities_without_relations":
                len(
                    entities_without_relations
                ),

            "statistics_records":
                len(
                    statistics_records
                ),

            "statistics_source_rows":
                statistics_counts[
                    "source_rows"
                ],

            "statistics_dimension_attestations":
                statistics_counts[
                    "dimension_attestations"
                ],

            "statistics_dual_source_records":
                statistics_counts[
                    "dual_source_records"
                ],

            "statistics_single_source_records":
                statistics_counts[
                    "single_source_records"
                ],

            "statistics_conflict_records":
                statistics_counts[
                    "conflict_records"
                ],

            "statistics_unassigned_country_records":
                statistics_counts[
                    "unassigned_country_records"
                ],

            "statistics_lexicon_only_country_records":
                statistics_counts[
                    "lexicon_only_country_records"
                ],

            "statistics_multirow_dimension_attestations":
                statistics_counts[
                    "multirow_dimension_attestations"
                ],

            "statistics_semantic_queue":
                statistics_counts[
                    "semantic_queue_items"
                ],

            "statistics_entities":
                len(
                    statistics_entity_ids
                ),

            "statistics_countries":
                len(
                    statistics_country_ids
                ),

            "statistics_lexicon_only_countries":
                len(
                    statistics_lexicon_only_country_ids
                ),
        },

        "entities_without_relations":
            sorted(
                entities_without_relations
            ),

        "statistics_lexicon_only_country_ids":
            sorted(
                statistics_lexicon_only_country_ids
            ),
    }

    return report