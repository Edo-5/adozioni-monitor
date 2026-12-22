import hashlib
import json
from pathlib import Path

from pipeline.cai_storage import (
    write_json_atomic,
)

from pipeline.cai_validation import (
    CAI_GLOBAL_VALIDATION_VERSION,
    CAI_SCOPE,
    validate_cai_global_state,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_SNAPSHOT_SCHEMA_VERSION = "2.0"
CAI_SNAPSHOT_VERSION = "2.0"

SNAPSHOT_ID_PREFIX = "CAI-SNAP-"


# ============================================================
# HASH DETERMINISTICO
# ============================================================

def canonical_json_bytes(
    value,
) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(
            ",",
            ":",
        ),
    ).encode(
        "utf-8"
    )


def sha256_json(
    value,
) -> str:
    return hashlib.sha256(
        canonical_json_bytes(
            value
        )
    ).hexdigest().upper()


# ============================================================
# SNAPSHOT ID
# ============================================================

def stable_cai_snapshot_id(
    *,
    sources_document: dict,
    entities_document: dict,
    countries_document: dict,
    relations_document: dict,
    statistics_document: dict,
) -> str:
    payload = {
        "sources":
            sources_document,

        "entities":
            entities_document,

        "countries":
            countries_document,

        "relations":
            relations_document,

        "statistics":
            statistics_document,
    }

    digest = sha256_json(
        payload
    )

    return (
        SNAPSHOT_ID_PREFIX
        + digest[:20]
    )


# ============================================================
# COSTRUZIONE SNAPSHOT
# ============================================================

def build_cai_snapshot(
    *,
    sources_document: dict,
    entities_document: dict,
    countries_document: dict,
    relations_document: dict,
    statistics_document: dict,
    lexicon: dict,
) -> dict:
    validation_report = (
        validate_cai_global_state(
            sources_document=sources_document,
            entities_document=entities_document,
            countries_document=countries_document,
            relations_document=relations_document,
            statistics_document=statistics_document,
            lexicon=lexicon,
        )
    )

    if (
        validation_report.get(
            "status"
        )
        != "OK"
    ):
        raise RuntimeError(
            "Impossibile costruire snapshot "
            "da stato CAI non valido."
        )

    snapshot_id = (
        stable_cai_snapshot_id(
            sources_document=sources_document,
            entities_document=entities_document,
            countries_document=countries_document,
            relations_document=relations_document,
            statistics_document=statistics_document,
        )
    )

    component_hashes = {
        "fonti":
            sha256_json(
                sources_document
            ),

        "enti":
            sha256_json(
                entities_document
            ),

        "paesi":
            sha256_json(
                countries_document
            ),

        "ente_paese":
            sha256_json(
                relations_document
            ),

        "statistiche":
            sha256_json(
                statistics_document
            ),
    }

    snapshot = {
        "schema_version":
            CAI_SNAPSHOT_SCHEMA_VERSION,

        "snapshot_version":
            CAI_SNAPSHOT_VERSION,

        "scope":
            CAI_SCOPE,

        "snapshot_id":
            snapshot_id,

        "validation_version":
            CAI_GLOBAL_VALIDATION_VERSION,

        "component_hashes":
            component_hashes,

        "validation":
            validation_report,

        "documents": {
            "fonti":
                sources_document,

            "enti":
                entities_document,

            "paesi":
                countries_document,

            "ente_paese":
                relations_document,

            "statistiche":
                statistics_document,
        },
    }

    validate_cai_snapshot(
        snapshot,
        lexicon=lexicon,
    )

    return snapshot


# ============================================================
# VALIDAZIONE SNAPSHOT
# ============================================================

def validate_cai_snapshot(
    snapshot: dict,
    *,
    lexicon: dict,
) -> list[str]:
    if not isinstance(
        snapshot,
        dict,
    ):
        raise RuntimeError(
            "Snapshot CAI non-oggetto."
        )

    if (
        snapshot.get(
            "schema_version"
        )
        != CAI_SNAPSHOT_SCHEMA_VERSION
    ):
        raise RuntimeError(
            "schema_version snapshot "
            "non valida."
        )

    if (
        snapshot.get(
            "snapshot_version"
        )
        != CAI_SNAPSHOT_VERSION
    ):
        raise RuntimeError(
            "snapshot_version non valida."
        )

    if (
        snapshot.get(
            "scope"
        )
        != CAI_SCOPE
    ):
        raise RuntimeError(
            "scope snapshot non valido."
        )

    if (
        snapshot.get(
            "validation_version"
        )
        != CAI_GLOBAL_VALIDATION_VERSION
    ):
        raise RuntimeError(
            "validation_version snapshot "
            "non valida."
        )

    documents = snapshot.get(
        "documents"
    )

    if not isinstance(
        documents,
        dict,
    ):
        raise RuntimeError(
            "documents snapshot non valido."
        )

    required_documents = {
        "fonti",
        "enti",
        "paesi",
        "ente_paese",
        "statistiche",
    }

    if (
        set(
            documents
        )
        != required_documents
    ):
        raise RuntimeError(
            "Documenti snapshot mancanti "
            "o inattesi."
        )

    sources_document = (
        documents[
            "fonti"
        ]
    )

    entities_document = (
        documents[
            "enti"
        ]
    )

    countries_document = (
        documents[
            "paesi"
        ]
    )

    relations_document = (
        documents[
            "ente_paese"
        ]
    )

    statistics_document = (
        documents[
            "statistiche"
        ]
    )

    # ========================================================
    # RIVALIDAZIONE GLOBALE
    # ========================================================

    expected_validation = (
        validate_cai_global_state(
            sources_document=sources_document,
            entities_document=entities_document,
            countries_document=countries_document,
            relations_document=relations_document,
            statistics_document=statistics_document,
            lexicon=lexicon,
        )
    )

    actual_validation = snapshot.get(
        "validation"
    )

    if (
        actual_validation
        != expected_validation
    ):
        raise RuntimeError(
            "Report di validazione snapshot "
            "non coerente con i documenti."
        )

    # ========================================================
    # HASH COMPONENTI
    # ========================================================

    component_hashes = snapshot.get(
        "component_hashes"
    )

    if not isinstance(
        component_hashes,
        dict,
    ):
        raise RuntimeError(
            "component_hashes non valido."
        )

    expected_hashes = {
        "fonti":
            sha256_json(
                sources_document
            ),

        "enti":
            sha256_json(
                entities_document
            ),

        "paesi":
            sha256_json(
                countries_document
            ),

        "ente_paese":
            sha256_json(
                relations_document
            ),

        "statistiche":
            sha256_json(
                statistics_document
            ),
    }

    if (
        component_hashes
        != expected_hashes
    ):
        raise RuntimeError(
            "Hash componenti snapshot "
            "non coerenti."
        )

    # ========================================================
    # SNAPSHOT ID
    # ========================================================

    expected_snapshot_id = (
        stable_cai_snapshot_id(
            sources_document=sources_document,
            entities_document=entities_document,
            countries_document=countries_document,
            relations_document=relations_document,
            statistics_document=statistics_document,
        )
    )

    snapshot_id = snapshot.get(
        "snapshot_id"
    )

    if (
        snapshot_id
        != expected_snapshot_id
    ):
        raise RuntimeError(
            "snapshot_id non coerente."
        )

    if (
        not isinstance(
            snapshot_id,
            str,
        )
        or not snapshot_id.startswith(
            SNAPSHOT_ID_PREFIX
        )
    ):
        raise RuntimeError(
            "snapshot_id non valido."
        )

    return []


# ============================================================
# SCRITTURA
# ============================================================

def write_cai_snapshot(
    path: Path,
    *,
    sources_document: dict,
    entities_document: dict,
    countries_document: dict,
    relations_document: dict,
    statistics_document: dict,
    lexicon: dict,
) -> dict:
    snapshot = (
        build_cai_snapshot(
            sources_document=sources_document,
            entities_document=entities_document,
            countries_document=countries_document,
            relations_document=relations_document,
            statistics_document=statistics_document,
            lexicon=lexicon,
        )
    )

    write_json_atomic(
        Path(path),
        snapshot,
    )

    return snapshot


# ============================================================
# LETTURA
# ============================================================

def load_cai_snapshot(
    path: Path,
    *,
    lexicon: dict,
) -> dict:
    path = Path(
        path
    )

    if not path.exists():
        raise RuntimeError(
            "Snapshot CAI mancante: "
            f"{path}"
        )

    snapshot = json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )

    validate_cai_snapshot(
        snapshot,
        lexicon=lexicon,
    )

    return snapshot