import json
from pathlib import Path

from pipeline.cai_relation_registry import (
    CAI_RELATION_ID_VERSION,
    CAI_RELATION_REGISTRY_VERSION,
    validate_cai_relation_registry,
)

from pipeline.cai_storage import (
    write_json_atomic,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_ENTE_PAESE_SCHEMA_VERSION = "2.0"
CAI_SCOPE = "CAI_GLOBAL"


# ============================================================
# COSTRUZIONE DOCUMENTO
# ============================================================

def build_cai_relations_document(
    registry: dict,
    *,
    valid_entity_ids: set[str] | None = None,
    valid_source_ids: set[str] | None = None,
    valid_country_ids: set[str] | None = None,
) -> dict:
    validate_cai_relation_registry(
        registry,
        valid_entity_ids=valid_entity_ids,
    )

    document = {
        "schema_version":
            CAI_ENTE_PAESE_SCHEMA_VERSION,

        "scope":
            CAI_SCOPE,

        "registry_version":
            CAI_RELATION_REGISTRY_VERSION,

        "relation_id_version":
            CAI_RELATION_ID_VERSION,

        "relations":
            registry.get(
                "relations",
                [],
            ),

        "semantic_queue":
            registry.get(
                "semantic_queue",
                [],
            ),

        "structural_errors":
            registry.get(
                "structural_errors",
                [],
            ),
    }

    validate_cai_relations_document(
        document,
        valid_entity_ids=valid_entity_ids,
        valid_source_ids=valid_source_ids,
        valid_country_ids=valid_country_ids,
    )

    return document


# ============================================================
# VALIDAZIONE DOCUMENTO
# ============================================================

def validate_cai_relations_document(
    data: dict,
    *,
    valid_entity_ids: set[str] | None = None,
    valid_source_ids: set[str] | None = None,
    valid_country_ids: set[str] | None = None,
) -> list[str]:
    errors = []

    if not isinstance(
        data,
        dict,
    ):
        raise RuntimeError(
            "Documento ENTE_PAESE_CAI non-oggetto."
        )

    if (
        data.get(
            "schema_version"
        )
        != CAI_ENTE_PAESE_SCHEMA_VERSION
    ):
        errors.append(
            "schema_version non valida."
        )

    if (
        data.get(
            "scope"
        )
        != CAI_SCOPE
    ):
        errors.append(
            "scope non valido."
        )

    if (
        data.get(
            "registry_version"
        )
        != CAI_RELATION_REGISTRY_VERSION
    ):
        errors.append(
            "registry_version non valida."
        )

    if (
        data.get(
            "relation_id_version"
        )
        != CAI_RELATION_ID_VERSION
    ):
        errors.append(
            "relation_id_version non valida."
        )

    registry = {
        "registry_version":
            data.get(
                "registry_version"
            ),

        "relation_id_version":
            data.get(
                "relation_id_version"
            ),

        "relations":
            data.get(
                "relations"
            ),

        "semantic_queue":
            data.get(
                "semantic_queue"
            ),

        "structural_errors":
            data.get(
                "structural_errors"
            ),
    }

    try:
        validate_cai_relation_registry(
            registry,
            valid_entity_ids=valid_entity_ids,
        )

    except Exception as exc:
        errors.append(
            str(exc)
        )

    relations = data.get(
        "relations"
    )

    semantic_queue = data.get(
        "semantic_queue"
    )

    structural_errors = data.get(
        "structural_errors"
    )

    # ========================================================
    # VALIDAZIONE JOIN FONTI / PAESI
    # ========================================================

    if isinstance(
        relations,
        list,
    ):
        for index, relation in enumerate(
            relations,
            start=1,
        ):
            if not isinstance(
                relation,
                dict,
            ):
                continue

            source_id = relation.get(
                "source_id"
            )

            country_id = relation.get(
                "country_id"
            )

            if (
                valid_source_ids is not None
                and source_id
                not in valid_source_ids
            ):
                errors.append(
                    f"Relazione {index}: "
                    "source_id inesistente: "
                    f"{source_id!r}."
                )

            if (
                valid_country_ids is not None
                and country_id
                not in valid_country_ids
            ):
                errors.append(
                    f"Relazione {index}: "
                    "country_id inesistente: "
                    f"{country_id!r}."
                )

    # ========================================================
    # VALIDAZIONE SEMANTIC QUEUE
    # ========================================================

    if isinstance(
        semantic_queue,
        list,
    ):
        for index, item in enumerate(
            semantic_queue,
            start=1,
        ):
            if not isinstance(
                item,
                dict,
            ):
                continue

            source_id = item.get(
                "source_id"
            )

            entity_id = item.get(
                "entity_id"
            )

            if (
                valid_source_ids is not None
                and source_id
                not in valid_source_ids
            ):
                errors.append(
                    f"Semantic queue {index}: "
                    "source_id inesistente: "
                    f"{source_id!r}."
                )

            if (
                valid_entity_ids is not None
                and entity_id
                not in valid_entity_ids
            ):
                errors.append(
                    f"Semantic queue {index}: "
                    "entity_id inesistente: "
                    f"{entity_id!r}."
                )

    # ========================================================
    # VALIDAZIONE ERRORI STRUTTURALI
    # ========================================================

    if isinstance(
        structural_errors,
        list,
    ):
        for index, item in enumerate(
            structural_errors,
            start=1,
        ):
            if not isinstance(
                item,
                dict,
            ):
                errors.append(
                    f"Errore strutturale {index}: "
                    "record non-oggetto."
                )
                continue

            source_id = item.get(
                "source_id"
            )

            entity_id = item.get(
                "entity_id"
            )

            if (
                valid_source_ids is not None
                and source_id
                not in valid_source_ids
            ):
                errors.append(
                    f"Errore strutturale {index}: "
                    "source_id inesistente: "
                    f"{source_id!r}."
                )

            if (
                valid_entity_ids is not None
                and entity_id
                not in valid_entity_ids
            ):
                errors.append(
                    f"Errore strutturale {index}: "
                    "entity_id inesistente: "
                    f"{entity_id!r}."
                )

    if errors:
        raise RuntimeError(
            "Documento ENTE_PAESE_CAI "
            "non valido:\n- "
            + "\n- ".join(
                errors
            )
        )

    return []


# ============================================================
# SCRITTURA
# ============================================================

def write_cai_relations_document(
    path: Path,
    registry: dict,
    *,
    valid_entity_ids: set[str] | None = None,
    valid_source_ids: set[str] | None = None,
    valid_country_ids: set[str] | None = None,
) -> dict:
    document = (
        build_cai_relations_document(
            registry,
            valid_entity_ids=valid_entity_ids,
            valid_source_ids=valid_source_ids,
            valid_country_ids=valid_country_ids,
        )
    )

    write_json_atomic(
        Path(path),
        document,
    )

    return document


# ============================================================
# LETTURA
# ============================================================

def load_cai_relations_document(
    path: Path,
    *,
    valid_entity_ids: set[str] | None = None,
    valid_source_ids: set[str] | None = None,
    valid_country_ids: set[str] | None = None,
) -> dict:
    path = Path(
        path
    )

    if not path.exists():
        raise RuntimeError(
            "File ENTE_PAESE_CAI "
            f"mancante: {path}"
        )

    data = json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )

    validate_cai_relations_document(
        data,
        valid_entity_ids=valid_entity_ids,
        valid_source_ids=valid_source_ids,
        valid_country_ids=valid_country_ids,
    )

    return data


def load_cai_relations(
    path: Path,
    *,
    valid_entity_ids: set[str] | None = None,
    valid_source_ids: set[str] | None = None,
    valid_country_ids: set[str] | None = None,
) -> list[dict]:
    document = (
        load_cai_relations_document(
            path,
            valid_entity_ids=valid_entity_ids,
            valid_source_ids=valid_source_ids,
            valid_country_ids=valid_country_ids,
        )
    )

    return document[
        "relations"
    ]


def load_cai_semantic_queue(
    path: Path,
    *,
    valid_entity_ids: set[str] | None = None,
    valid_source_ids: set[str] | None = None,
    valid_country_ids: set[str] | None = None,
) -> list[dict]:
    document = (
        load_cai_relations_document(
            path,
            valid_entity_ids=valid_entity_ids,
            valid_source_ids=valid_source_ids,
            valid_country_ids=valid_country_ids,
        )
    )

    return document[
        "semantic_queue"
    ]


def load_cai_relation_ids(
    path: Path,
    *,
    valid_entity_ids: set[str] | None = None,
    valid_source_ids: set[str] | None = None,
    valid_country_ids: set[str] | None = None,
) -> set[str]:
    relations = load_cai_relations(
        path,
        valid_entity_ids=valid_entity_ids,
        valid_source_ids=valid_source_ids,
        valid_country_ids=valid_country_ids,
    )

    return {
        relation[
            "relation_id"
        ]
        for relation
        in relations
    }