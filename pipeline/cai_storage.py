import json
from pathlib import Path

from .cai_source_registry import (
    CAI_SOURCE_ID_VERSION,
    CAI_SOURCE_REGISTRY_VERSION,
    validate_cai_source_registry,
)
from .io_utils import write_json_atomic


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_FONTI_SCHEMA_VERSION = "1.0"
CAI_SCOPE = "CAI_GLOBAL"


# ============================================================
# COSTRUZIONE ARTEFATTO
# ============================================================

def build_cai_sources_document(
    registry: list[dict],
) -> dict:
    validate_cai_source_registry(
        registry
    )

    return {
        "schema_version":
            CAI_FONTI_SCHEMA_VERSION,

        "scope":
            CAI_SCOPE,

        "registry_version":
            CAI_SOURCE_REGISTRY_VERSION,

        "source_id_version":
            CAI_SOURCE_ID_VERSION,

        "sources":
            registry,
    }


# ============================================================
# VALIDAZIONE DOCUMENTO
# ============================================================

def validate_cai_sources_document(
    data: dict,
) -> list[str]:
    errors = []

    if not isinstance(
        data,
        dict,
    ):
        raise RuntimeError(
            "Documento fonti CAI non-oggetto."
        )

    if (
        data.get(
            "schema_version"
        )
        != CAI_FONTI_SCHEMA_VERSION
    ):
        errors.append(
            "schema_version CAI non valida."
        )

    if (
        data.get(
            "scope"
        )
        != CAI_SCOPE
    ):
        errors.append(
            "scope CAI non valido."
        )

    if (
        data.get(
            "registry_version"
        )
        != CAI_SOURCE_REGISTRY_VERSION
    ):
        errors.append(
            "registry_version CAI non valida."
        )

    if (
        data.get(
            "source_id_version"
        )
        != CAI_SOURCE_ID_VERSION
    ):
        errors.append(
            "source_id_version CAI non valida."
        )

    sources = data.get(
        "sources"
    )

    if not isinstance(
        sources,
        list,
    ):
        errors.append(
            "sources CAI non è una lista."
        )

    else:
        try:
            validate_cai_source_registry(
                sources
            )

        except Exception as exc:
            errors.append(
                str(
                    exc
                )
            )

    if errors:
        raise RuntimeError(
            "Documento fonti CAI non valido:\n- "
            + "\n- ".join(
                errors
            )
        )

    return []


# ============================================================
# SCRITTURA
# ============================================================

def write_cai_sources_document(
    path: Path,
    registry: list[dict],
) -> dict:
    data = build_cai_sources_document(
        registry
    )

    validate_cai_sources_document(
        data
    )

    write_json_atomic(
        path,
        data,
    )

    return data


# ============================================================
# LETTURA
# ============================================================

def load_cai_sources_document(
    path: Path,
) -> dict:
    if not path.exists():
        raise FileNotFoundError(
            f"File fonti CAI mancante: {path}"
        )

    data = json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )

    validate_cai_sources_document(
        data
    )

    return data


def load_cai_sources(
    path: Path,
) -> list[dict]:
    data = load_cai_sources_document(
        path
    )

    return data[
        "sources"
    ]


# ============================================================
# SOURCE IDS
# ============================================================

def load_cai_source_ids(
    path: Path,
) -> set[str]:
    return {
        source[
            "source_id"
        ]
        for source in load_cai_sources(
            path
        )
    }