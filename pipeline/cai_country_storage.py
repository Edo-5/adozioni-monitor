import json
from pathlib import Path

from pipeline.cai_country_registry import (
    CAI_COUNTRY_ID_VERSION,
    CAI_COUNTRY_REGISTRY_VERSION,
    validate_cai_country_registry,
)

from pipeline.cai_storage import (
    write_json_atomic,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_PAESI_SCHEMA_VERSION = "1.0"
CAI_SCOPE = "CAI_GLOBAL"


# ============================================================
# COSTRUZIONE DOCUMENTO
# ============================================================

def build_cai_countries_document(
    registry: list[dict],
    *,
    lexicon: dict | None = None,
    valid_source_ids: set[str] | None = None,
    valid_relation_ids: set[str] | None = None,
) -> dict:
    validate_cai_country_registry(
        registry,
        lexicon=lexicon,
        valid_source_ids=valid_source_ids,
        valid_relation_ids=valid_relation_ids,
    )

    document = {
        "schema_version":
            CAI_PAESI_SCHEMA_VERSION,

        "scope":
            CAI_SCOPE,

        "registry_version":
            CAI_COUNTRY_REGISTRY_VERSION,

        "country_id_version":
            CAI_COUNTRY_ID_VERSION,

        "countries":
            registry,
    }

    validate_cai_countries_document(
        document,
        lexicon=lexicon,
        valid_source_ids=valid_source_ids,
        valid_relation_ids=valid_relation_ids,
    )

    return document


# ============================================================
# VALIDAZIONE DOCUMENTO
# ============================================================

def validate_cai_countries_document(
    data: dict,
    *,
    lexicon: dict | None = None,
    valid_source_ids: set[str] | None = None,
    valid_relation_ids: set[str] | None = None,
) -> list[str]:
    errors = []

    if not isinstance(
        data,
        dict,
    ):
        raise RuntimeError(
            "Documento PAESI_CAI non-oggetto."
        )

    if (
        data.get(
            "schema_version"
        )
        != CAI_PAESI_SCHEMA_VERSION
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
        != CAI_COUNTRY_REGISTRY_VERSION
    ):
        errors.append(
            "registry_version non valida."
        )

    if (
        data.get(
            "country_id_version"
        )
        != CAI_COUNTRY_ID_VERSION
    ):
        errors.append(
            "country_id_version non valida."
        )

    countries = data.get(
        "countries"
    )

    if not isinstance(
        countries,
        list,
    ):
        errors.append(
            "countries non è una lista."
        )

    else:
        try:
            validate_cai_country_registry(
                countries,
                lexicon=lexicon,
                valid_source_ids=valid_source_ids,
                valid_relation_ids=valid_relation_ids,
            )

        except Exception as exc:
            errors.append(
                str(exc)
            )

    if errors:
        raise RuntimeError(
            "Documento PAESI_CAI non valido:\n- "
            + "\n- ".join(
                errors
            )
        )

    return []


# ============================================================
# SCRITTURA
# ============================================================

def write_cai_countries_document(
    path: Path,
    registry: list[dict],
    *,
    lexicon: dict | None = None,
    valid_source_ids: set[str] | None = None,
    valid_relation_ids: set[str] | None = None,
) -> dict:
    document = (
        build_cai_countries_document(
            registry,
            lexicon=lexicon,
            valid_source_ids=valid_source_ids,
            valid_relation_ids=valid_relation_ids,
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

def load_cai_countries_document(
    path: Path,
    *,
    lexicon: dict | None = None,
    valid_source_ids: set[str] | None = None,
    valid_relation_ids: set[str] | None = None,
) -> dict:
    path = Path(
        path
    )

    if not path.exists():
        raise RuntimeError(
            "File PAESI_CAI mancante: "
            f"{path}"
        )

    data = json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )

    validate_cai_countries_document(
        data,
        lexicon=lexicon,
        valid_source_ids=valid_source_ids,
        valid_relation_ids=valid_relation_ids,
    )

    return data


def load_cai_countries(
    path: Path,
    *,
    lexicon: dict | None = None,
    valid_source_ids: set[str] | None = None,
    valid_relation_ids: set[str] | None = None,
) -> list[dict]:
    document = (
        load_cai_countries_document(
            path,
            lexicon=lexicon,
            valid_source_ids=valid_source_ids,
            valid_relation_ids=valid_relation_ids,
        )
    )

    return document[
        "countries"
    ]


def load_cai_country_ids(
    path: Path,
    *,
    lexicon: dict | None = None,
    valid_source_ids: set[str] | None = None,
    valid_relation_ids: set[str] | None = None,
) -> set[str]:
    countries = load_cai_countries(
        path,
        lexicon=lexicon,
        valid_source_ids=valid_source_ids,
        valid_relation_ids=valid_relation_ids,
    )

    return {
        country[
            "country_id"
        ]
        for country
        in countries
    }