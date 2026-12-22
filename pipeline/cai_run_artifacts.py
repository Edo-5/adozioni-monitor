import hashlib
import json
from pathlib import Path

from pipeline.cai_snapshot import (
    sha256_json,
    validate_cai_snapshot,
)

from pipeline.cai_storage import (
    write_json_atomic,
)

from pipeline.cai_validation import (
    CAI_SCOPE,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_VALIDATION_ARTIFACT_SCHEMA_VERSION = "2.0"
CAI_RUN_MANIFEST_SCHEMA_VERSION = "2.0"

RUN_ID_PREFIX = "CAI-RUN-"

CAI_ARTIFACT_FILENAMES = {
    "fonti":
        "fonti.json",

    "enti":
        "enti.json",

    "paesi":
        "paesi.json",

    "ente_paese":
        "ente_paese.json",

    "statistiche":
        "statistiche.json",

    "snapshot":
        "snapshot.json",

    "validazione":
        "validazione.json",

    "run_manifest":
        "run_manifest.json",
}


# ============================================================
# HELPER
# ============================================================

def _nonempty_string(
    value,
    field_name: str,
) -> str:
    value = str(
        value
        or ""
    ).strip()

    if not value:
        raise RuntimeError(
            f"{field_name} mancante."
        )

    return value


def _is_sha256(
    value,
) -> bool:
    if (
        not isinstance(
            value,
            str,
        )
        or len(value) != 64
    ):
        return False

    try:
        int(
            value,
            16,
        )

    except ValueError:
        return False

    return (
        value
        == value.upper()
    )


# ============================================================
# VALIDAZIONE.JSON
# ============================================================

def _expected_validation_artifact(
    snapshot: dict,
) -> dict:
    validation = snapshot[
        "validation"
    ]

    return {
        "schema_version":
            CAI_VALIDATION_ARTIFACT_SCHEMA_VERSION,

        "scope":
            CAI_SCOPE,

        "snapshot_id":
            snapshot[
                "snapshot_id"
            ],

        "snapshot_version":
            snapshot[
                "snapshot_version"
            ],

        "validation_version":
            snapshot[
                "validation_version"
            ],

        "status":
            validation[
                "status"
            ],

        "counts":
            validation[
                "counts"
            ],

        "entities_without_relations":
            validation[
                "entities_without_relations"
            ],

        "statistics_lexicon_only_country_ids":
            validation[
                "statistics_lexicon_only_country_ids"
            ],

        "component_hashes":
            snapshot[
                "component_hashes"
            ],
    }


def build_cai_validation_artifact(
    *,
    snapshot: dict,
    lexicon: dict,
) -> dict:
    validate_cai_snapshot(
        snapshot,
        lexicon=lexicon,
    )

    artifact = (
        _expected_validation_artifact(
            snapshot
        )
    )

    validate_cai_validation_artifact(
        artifact,
        snapshot=snapshot,
        lexicon=lexicon,
    )

    return artifact


def validate_cai_validation_artifact(
    data: dict,
    *,
    snapshot: dict,
    lexicon: dict,
) -> list[str]:
    if not isinstance(
        data,
        dict,
    ):
        raise RuntimeError(
            "Artefatto validazione CAI "
            "non-oggetto."
        )

    validate_cai_snapshot(
        snapshot,
        lexicon=lexicon,
    )

    expected = (
        _expected_validation_artifact(
            snapshot
        )
    )

    if data != expected:
        raise RuntimeError(
            "validazione.json non coerente "
            "con snapshot.json."
        )

    if (
        data.get(
            "status"
        )
        != "OK"
    ):
        raise RuntimeError(
            "Stato validazione CAI non OK."
        )

    hashes = data.get(
        "component_hashes"
    )

    if not isinstance(
        hashes,
        dict,
    ):
        raise RuntimeError(
            "component_hashes validazione "
            "non valido."
        )

    required_hashes = {
        "fonti",
        "enti",
        "paesi",
        "ente_paese",
        "statistiche",
    }

    if (
        set(
            hashes
        )
        != required_hashes
    ):
        raise RuntimeError(
            "Set component_hashes validazione "
            "non coerente."
        )

    for name, value in hashes.items():
        if not _is_sha256(
            value
        ):
            raise RuntimeError(
                "Hash componente non valido: "
                f"{name!r}."
            )

    statistics_lexicon_only_country_ids = (
        data.get(
            "statistics_lexicon_only_country_ids"
        )
    )

    if not isinstance(
        statistics_lexicon_only_country_ids,
        list,
    ):
        raise RuntimeError(
            "statistics_lexicon_only_country_ids "
            "non-lista."
        )

    if (
        statistics_lexicon_only_country_ids
        != sorted(
            statistics_lexicon_only_country_ids
        )
    ):
        raise RuntimeError(
            "statistics_lexicon_only_country_ids "
            "non ordinati."
        )

    if (
        len(
            statistics_lexicon_only_country_ids
        )
        != len(
            set(
                statistics_lexicon_only_country_ids
            )
        )
    ):
        raise RuntimeError(
            "statistics_lexicon_only_country_ids "
            "duplicati."
        )

    return []


def write_cai_validation_artifact(
    path: Path,
    *,
    snapshot: dict,
    lexicon: dict,
) -> dict:
    artifact = (
        build_cai_validation_artifact(
            snapshot=snapshot,
            lexicon=lexicon,
        )
    )

    write_json_atomic(
        Path(path),
        artifact,
    )

    return artifact


def load_cai_validation_artifact(
    path: Path,
    *,
    snapshot: dict,
    lexicon: dict,
) -> dict:
    path = Path(
        path
    )

    if not path.exists():
        raise RuntimeError(
            "validazione.json mancante: "
            f"{path}"
        )

    data = json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )

    validate_cai_validation_artifact(
        data,
        snapshot=snapshot,
        lexicon=lexicon,
    )

    return data


# ============================================================
# NORMALIZZAZIONE FETCH CORE PER MANIFEST
# ============================================================

def build_manifest_source_fetches(
    fetched: list[dict],
) -> list[dict]:
    if not isinstance(
        fetched,
        list,
    ):
        raise RuntimeError(
            "fetched non è una lista."
        )

    result = []
    seen_urls = set()

    for index, source in enumerate(
        fetched,
        start=1,
    ):
        if not isinstance(
            source,
            dict,
        ):
            raise RuntimeError(
                f"Fonte fetch {index} "
                "non-oggetto."
            )

        url = _nonempty_string(
            source.get(
                "url"
            ),
            f"Fonte fetch {index}: url",
        )

        if url in seen_urls:
            raise RuntimeError(
                "URL fetch duplicato nel "
                f"manifest: {url}"
            )

        seen_urls.add(
            url
        )

        html_sha256 = _nonempty_string(
            source.get(
                "html_sha256"
            ),
            (
                f"Fonte fetch {index}: "
                "html_sha256"
            ),
        ).upper()

        if not _is_sha256(
            html_sha256
        ):
            raise RuntimeError(
                f"Fonte fetch {index}: "
                "html_sha256 non valido."
            )

        entity_count = source.get(
            "entity_count"
        )

        if (
            not isinstance(
                entity_count,
                int,
            )
            or isinstance(
                entity_count,
                bool,
            )
            or entity_count < 0
        ):
            raise RuntimeError(
                f"Fonte fetch {index}: "
                "entity_count non valido."
            )

        result.append({
            "source_name":
                _nonempty_string(
                    source.get(
                        "source_name"
                    ),
                    (
                        f"Fonte fetch {index}: "
                        "source_name"
                    ),
                ),

            "source_role":
                _nonempty_string(
                    source.get(
                        "source_role"
                    ),
                    (
                        f"Fonte fetch {index}: "
                        "source_role"
                    ),
                ),

            "url":
                url,

            "html_sha256":
                html_sha256,

            "entity_count":
                entity_count,
        })

    result.sort(
        key=lambda item:
            item[
                "url"
            ]
    )

    return result


# ============================================================
# RUN ID
# ============================================================

def stable_cai_run_id(
    snapshot_id: str,
    started_at_utc: str,
) -> str:
    snapshot_id = (
        _nonempty_string(
            snapshot_id,
            "snapshot_id",
        )
    )

    started_at_utc = (
        _nonempty_string(
            started_at_utc,
            "started_at_utc",
        )
    )

    payload = (
        snapshot_id
        + "|"
        + started_at_utc
    )

    digest = hashlib.sha256(
        payload.encode(
            "utf-8"
        )
    ).hexdigest().upper()

    return (
        RUN_ID_PREFIX
        + digest[:20]
    )


# ============================================================
# RUN_MANIFEST.JSON
# ============================================================

def build_cai_run_manifest(
    *,
    snapshot: dict,
    validation_artifact: dict,
    lexicon: dict,
    fetched: list[dict],
    refresh_version: str,
    started_at_utc: str,
    validated_at_utc: str,
) -> dict:
    validate_cai_snapshot(
        snapshot,
        lexicon=lexicon,
    )

    validate_cai_validation_artifact(
        validation_artifact,
        snapshot=snapshot,
        lexicon=lexicon,
    )

    refresh_version = (
        _nonempty_string(
            refresh_version,
            "refresh_version",
        )
    )

    started_at_utc = (
        _nonempty_string(
            started_at_utc,
            "started_at_utc",
        )
    )

    validated_at_utc = (
        _nonempty_string(
            validated_at_utc,
            "validated_at_utc",
        )
    )

    source_fetches = (
        build_manifest_source_fetches(
            fetched
        )
    )

    snapshot_id = snapshot[
        "snapshot_id"
    ]

    manifest = {
        "schema_version":
            CAI_RUN_MANIFEST_SCHEMA_VERSION,

        "scope":
            CAI_SCOPE,

        "run_id":
            stable_cai_run_id(
                snapshot_id,
                started_at_utc,
            ),

        "status":
            "PASS",

        "refresh_version":
            refresh_version,

        "started_at_utc":
            started_at_utc,

        "validated_at_utc":
            validated_at_utc,

        "snapshot_id":
            snapshot_id,

        "counts":
            snapshot[
                "validation"
            ][
                "counts"
            ],

        "source_fetches":
            source_fetches,

        "artifact_files":
            dict(
                CAI_ARTIFACT_FILENAMES
            ),

        "artifact_hashes": {
            "fonti":
                snapshot[
                    "component_hashes"
                ][
                    "fonti"
                ],

            "enti":
                snapshot[
                    "component_hashes"
                ][
                    "enti"
                ],

            "paesi":
                snapshot[
                    "component_hashes"
                ][
                    "paesi"
                ],

            "ente_paese":
                snapshot[
                    "component_hashes"
                ][
                    "ente_paese"
                ],

            "statistiche":
                snapshot[
                    "component_hashes"
                ][
                    "statistiche"
                ],

            "snapshot":
                sha256_json(
                    snapshot
                ),

            "validazione":
                sha256_json(
                    validation_artifact
                ),
        },
    }

    validate_cai_run_manifest(
        manifest,
        snapshot=snapshot,
        validation_artifact=validation_artifact,
        lexicon=lexicon,
        fetched=fetched,
    )

    return manifest


def validate_cai_run_manifest(
    data: dict,
    *,
    snapshot: dict,
    validation_artifact: dict,
    lexicon: dict,
    fetched: list[dict],
) -> list[str]:
    if not isinstance(
        data,
        dict,
    ):
        raise RuntimeError(
            "run_manifest.json non-oggetto."
        )

    validate_cai_snapshot(
        snapshot,
        lexicon=lexicon,
    )

    validate_cai_validation_artifact(
        validation_artifact,
        snapshot=snapshot,
        lexicon=lexicon,
    )

    if (
        data.get(
            "schema_version"
        )
        != CAI_RUN_MANIFEST_SCHEMA_VERSION
    ):
        raise RuntimeError(
            "schema_version manifest "
            "non valida."
        )

    if (
        data.get(
            "scope"
        )
        != CAI_SCOPE
    ):
        raise RuntimeError(
            "scope manifest non valido."
        )

    if (
        data.get(
            "status"
        )
        != "PASS"
    ):
        raise RuntimeError(
            "status manifest non PASS."
        )

    refresh_version = (
        _nonempty_string(
            data.get(
                "refresh_version"
            ),
            "refresh_version manifest",
        )
    )

    if not refresh_version:
        raise RuntimeError(
            "refresh_version manifest "
            "mancante."
        )

    started_at_utc = (
        _nonempty_string(
            data.get(
                "started_at_utc"
            ),
            "started_at_utc manifest",
        )
    )

    _nonempty_string(
        data.get(
            "validated_at_utc"
        ),
        "validated_at_utc manifest",
    )

    snapshot_id = snapshot[
        "snapshot_id"
    ]

    if (
        data.get(
            "snapshot_id"
        )
        != snapshot_id
    ):
        raise RuntimeError(
            "snapshot_id manifest "
            "non coerente."
        )

    expected_run_id = (
        stable_cai_run_id(
            snapshot_id,
            started_at_utc,
        )
    )

    if (
        data.get(
            "run_id"
        )
        != expected_run_id
    ):
        raise RuntimeError(
            "run_id manifest non coerente."
        )

    if (
        data.get(
            "counts"
        )
        != snapshot[
            "validation"
        ][
            "counts"
        ]
    ):
        raise RuntimeError(
            "counts manifest non coerenti."
        )

    expected_source_fetches = (
        build_manifest_source_fetches(
            fetched
        )
    )

    if (
        data.get(
            "source_fetches"
        )
        != expected_source_fetches
    ):
        raise RuntimeError(
            "source_fetches manifest "
            "non coerenti."
        )

    if (
        data.get(
            "artifact_files"
        )
        != CAI_ARTIFACT_FILENAMES
    ):
        raise RuntimeError(
            "artifact_files manifest "
            "non coerenti."
        )

    expected_hashes = {
        "fonti":
            snapshot[
                "component_hashes"
            ][
                "fonti"
            ],

        "enti":
            snapshot[
                "component_hashes"
            ][
                "enti"
            ],

        "paesi":
            snapshot[
                "component_hashes"
            ][
                "paesi"
            ],

        "ente_paese":
            snapshot[
                "component_hashes"
            ][
                "ente_paese"
            ],

        "statistiche":
            snapshot[
                "component_hashes"
            ][
                "statistiche"
            ],

        "snapshot":
            sha256_json(
                snapshot
            ),

        "validazione":
            sha256_json(
                validation_artifact
            ),
    }

    if (
        data.get(
            "artifact_hashes"
        )
        != expected_hashes
    ):
        raise RuntimeError(
            "artifact_hashes manifest "
            "non coerenti."
        )

    for name, value in (
        expected_hashes.items()
    ):
        if not _is_sha256(
            value
        ):
            raise RuntimeError(
                "Hash artefatto manifest "
                f"non valido: {name!r}."
            )

    return []


def write_cai_run_manifest(
    path: Path,
    *,
    snapshot: dict,
    validation_artifact: dict,
    lexicon: dict,
    fetched: list[dict],
    refresh_version: str,
    started_at_utc: str,
    validated_at_utc: str,
) -> dict:
    manifest = (
        build_cai_run_manifest(
            snapshot=snapshot,
            validation_artifact=validation_artifact,
            lexicon=lexicon,
            fetched=fetched,
            refresh_version=refresh_version,
            started_at_utc=started_at_utc,
            validated_at_utc=validated_at_utc,
        )
    )

    write_json_atomic(
        Path(path),
        manifest,
    )

    return manifest


def load_cai_run_manifest(
    path: Path,
    *,
    snapshot: dict,
    validation_artifact: dict,
    lexicon: dict,
    fetched: list[dict],
) -> dict:
    path = Path(
        path
    )

    if not path.exists():
        raise RuntimeError(
            "run_manifest.json mancante: "
            f"{path}"
        )

    data = json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )

    validate_cai_run_manifest(
        data,
        snapshot=snapshot,
        validation_artifact=validation_artifact,
        lexicon=lexicon,
        fetched=fetched,
    )

    return data