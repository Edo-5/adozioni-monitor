import json
from pathlib import Path

from pipeline.cai_entity_registry import (
    CAI_ENTITY_ID_VERSION,
    CAI_ENTITY_REGISTRY_VERSION,
    validate_cai_entity_registry,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_ENTI_SCHEMA_VERSION = "1.0"
CAI_SCOPE = "CAI_GLOBAL"


# ============================================================
# SCRITTURA ATOMICA
# ============================================================

def write_json_atomic(
    path: Path,
    data: dict,
) -> None:
    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temp_path = path.with_suffix(
        path.suffix + ".tmp"
    )

    temp_path.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    temp_path.replace(
        path
    )


# ============================================================
# COSTRUZIONE DOCUMENTO
# ============================================================

def build_cai_entities_document(
    registry: list[dict],
    valid_source_ids: set[str] | None = None,
) -> dict:
    validate_cai_entity_registry(
        registry,
        valid_source_ids=valid_source_ids,
    )

    return {
        "schema_version":
            CAI_ENTI_SCHEMA_VERSION,

        "scope":
            CAI_SCOPE,

        "registry_version":
            CAI_ENTITY_REGISTRY_VERSION,

        "entity_id_version":
            CAI_ENTITY_ID_VERSION,

        "entities":
            registry,
    }


# ============================================================
# VALIDAZIONE DOCUMENTO
# ============================================================

def validate_cai_entities_document(
    data: dict,
    valid_source_ids: set[str] | None = None,
) -> list[str]:
    errors = []

    if not isinstance(
        data,
        dict,
    ):
        raise RuntimeError(
            "Documento ENTI_CAI non-oggetto."
        )

    if (
        data.get(
            "schema_version"
        )
        != CAI_ENTI_SCHEMA_VERSION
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
        != CAI_ENTITY_REGISTRY_VERSION
    ):
        errors.append(
            "registry_version non valida."
        )

    if (
        data.get(
            "entity_id_version"
        )
        != CAI_ENTITY_ID_VERSION
    ):
        errors.append(
            "entity_id_version non valida."
        )

    entities = data.get(
        "entities"
    )

    if not isinstance(
        entities,
        list,
    ):
        errors.append(
            "entities non è una lista."
        )

    else:
        try:
            validate_cai_entity_registry(
                entities,
                valid_source_ids=valid_source_ids,
            )

        except Exception as exc:
            errors.append(
                str(exc)
            )

    if errors:
        raise RuntimeError(
            "Documento ENTI_CAI non valido:\n- "
            + "\n- ".join(
                errors
            )
        )

    return []


# ============================================================
# SCRITTURA
# ============================================================

def write_cai_entities_document(
    path: Path,
    registry: list[dict],
    valid_source_ids: set[str] | None = None,
) -> dict:
    document = (
        build_cai_entities_document(
            registry,
            valid_source_ids=valid_source_ids,
        )
    )

    validate_cai_entities_document(
        document,
        valid_source_ids=valid_source_ids,
    )

    write_json_atomic(
        path,
        document,
    )

    return document


# ============================================================
# LETTURA
# ============================================================

def load_cai_entities_document(
    path: Path,
    valid_source_ids: set[str] | None = None,
) -> dict:
    path = Path(path)

    if not path.exists():
        raise RuntimeError(
            f"File ENTI_CAI mancante: {path}"
        )

    data = json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )

    validate_cai_entities_document(
        data,
        valid_source_ids=valid_source_ids,
    )

    return data


def load_cai_entities(
    path: Path,
    valid_source_ids: set[str] | None = None,
) -> list[dict]:
    document = (
        load_cai_entities_document(
            path,
            valid_source_ids=valid_source_ids,
        )
    )

    return document[
        "entities"
    ]


def load_cai_entity_ids(
    path: Path,
    valid_source_ids: set[str] | None = None,
) -> set[str]:
    entities = load_cai_entities(
        path,
        valid_source_ids=valid_source_ids,
    )

    return {
        entity[
            "entity_id"
        ]
        for entity
        in entities
    }