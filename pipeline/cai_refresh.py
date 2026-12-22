import json
import os
import shutil
import sys
import uuid
from datetime import (
    datetime,
    timezone,
)
from pathlib import Path

from pipeline.cai_context import (
    GlobalCaiContext,
)

from pipeline.cai_fetch import (
    fetch_cai_global_sources,
)

from pipeline.cai_source_registry import (
    build_cai_source_registry,
    validate_cai_source_registry,
)

from pipeline.cai_parser import (
    extract_all_entity_blocks,
)

from pipeline.cai_entity_registry import (
    build_cai_entity_registry,
    validate_cai_entity_registry,
)

from pipeline.cai_country_lexicon import (
    build_country_lexicon,
    validate_country_lexicon,
)

from pipeline.cai_relation_registry import (
    build_cai_relation_registry,
    validate_cai_relation_registry,
)

from pipeline.cai_country_registry import (
    build_cai_country_registry,
    validate_cai_country_registry,
)

from pipeline.cai_storage import (
    build_cai_sources_document,
    load_cai_sources_document,
    validate_cai_sources_document,
    write_cai_sources_document,
)

from pipeline.cai_entity_storage import (
    build_cai_entities_document,
    load_cai_entities_document,
    validate_cai_entities_document,
    write_cai_entities_document,
)

from pipeline.cai_country_storage import (
    build_cai_countries_document,
    load_cai_countries_document,
    validate_cai_countries_document,
    write_cai_countries_document,
)

from pipeline.cai_relation_storage import (
    build_cai_relations_document,
    load_cai_relations_document,
    validate_cai_relations_document,
    write_cai_relations_document,
)

from pipeline.cai_statistics_fetch import (
    fetch_latest_cai_statistics,
)

from pipeline.cai_statistics_parser import (
    parse_fetched_statistics,
)

from pipeline.cai_statistics_crosscheck import (
    build_statistics_crosscheck,
)

from pipeline.cai_statistics_resolver import (
    resolve_statistics_records,
)

from pipeline.cai_statistics_storage import (
    build_statistics_document,
    statistics_document_json_bytes,
    validate_statistics_document,
)

from pipeline.cai_snapshot import (
    build_cai_snapshot,
    load_cai_snapshot,
    validate_cai_snapshot,
    write_cai_snapshot,
)

from pipeline.cai_run_artifacts import (
    CAI_ARTIFACT_FILENAMES,
    build_cai_run_manifest,
    build_cai_validation_artifact,
    load_cai_run_manifest,
    load_cai_validation_artifact,
    validate_cai_run_manifest,
    validate_cai_validation_artifact,
    write_cai_run_manifest,
    write_cai_validation_artifact,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_REFRESH_VERSION = "1.3"

COMMIT_ORDER = (
    "fonti",
    "enti",
    "paesi",
    "ente_paese",
    "statistiche",
    "snapshot",
    "validazione",
    "run_manifest",
)


# ============================================================
# TEMPO UTC
# ============================================================

def utc_now_iso() -> str:
    return (
        datetime.now(
            timezone.utc
        )
        .replace(
            microsecond=0
        )
        .isoformat()
        .replace(
            "+00:00",
            "Z",
        )
    )


# ============================================================
# LETTURA STATISTICHE PERSISTITE
# ============================================================

def load_statistics_document_file(
    path: Path,
    *,
    entities: list[dict],
    countries: list[dict],
) -> dict:
    path = Path(
        path
    )

    if not path.exists():
        raise RuntimeError(
            "statistiche.json mancante: "
            f"{path}"
        )

    data = json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )

    validate_statistics_document(
        data,
        entities=entities,
        countries=countries,
    )

    return data


# ============================================================
# BUILD COMPLETO IN MEMORIA
# ============================================================

def build_live_cai_state(
    *,
    started_at_utc: str,
) -> dict:
    # ========================================================
    # FETCH CORE
    # ========================================================

    fetched = (
        fetch_cai_global_sources()
    )

    if (
        not isinstance(
            fetched,
            list,
        )
        or not fetched
    ):
        raise RuntimeError(
            "Fetch CAI live vuoto."
        )

    # ========================================================
    # FONTI
    # ========================================================

    sources = (
        build_cai_source_registry(
            fetched
        )
    )

    if (
        validate_cai_source_registry(
            sources
        )
        != []
    ):
        raise RuntimeError(
            "Source registry CAI non valido."
        )

    source_ids = {
        source[
            "source_id"
        ]
        for source
        in sources
    }

    # ========================================================
    # PARSER CORE
    # ========================================================

    blocks = (
        extract_all_entity_blocks(
            sources
        )
    )

    if not blocks:
        raise RuntimeError(
            "Parser CAI: nessun blocco."
        )

    # ========================================================
    # ENTI
    # ========================================================

    entities = (
        build_cai_entity_registry(
            blocks,
            sources,
        )
    )

    if (
        validate_cai_entity_registry(
            entities,
            valid_source_ids=source_ids,
        )
        != []
    ):
        raise RuntimeError(
            "Entity registry CAI non valido."
        )

    entity_ids = {
        entity[
            "entity_id"
        ]
        for entity
        in entities
    }

    # ========================================================
    # LESSICO PAESI
    # ========================================================

    lexicon = (
        build_country_lexicon()
    )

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
    # RELAZIONI
    # ========================================================

    relation_registry = (
        build_cai_relation_registry(
            blocks,
            entities,
            lexicon,
        )
    )

    if (
        validate_cai_relation_registry(
            relation_registry,
            valid_entity_ids=entity_ids,
        )
        != []
    ):
        raise RuntimeError(
            "Relation registry CAI non valido."
        )

    semantic_queue = (
        relation_registry[
            "semantic_queue"
        ]
    )

    structural_errors = (
        relation_registry[
            "structural_errors"
        ]
    )

    if semantic_queue:
        raise RuntimeError(
            "Refresh CAI bloccato: "
            f"{len(semantic_queue)} elementi "
            "nella semantic queue."
        )

    if structural_errors:
        raise RuntimeError(
            "Refresh CAI bloccato: "
            f"{len(structural_errors)} "
            "errori strutturali."
        )

    relations = (
        relation_registry[
            "relations"
        ]
    )

    if not relations:
        raise RuntimeError(
            "Relation registry CAI vuoto."
        )

    relation_ids = {
        relation[
            "relation_id"
        ]
        for relation
        in relations
    }

    if (
        len(relation_ids)
        != len(relations)
    ):
        raise RuntimeError(
            "relation_id CAI non univoci."
        )

    # ========================================================
    # PAESI
    # ========================================================

    countries = (
        build_cai_country_registry(
            relations,
            lexicon,
        )
    )

    if (
        validate_cai_country_registry(
            countries,
            lexicon=lexicon,
            valid_source_ids=source_ids,
            valid_relation_ids=relation_ids,
        )
        != []
    ):
        raise RuntimeError(
            "Country registry CAI non valido."
        )

    country_ids = {
        country[
            "country_id"
        ]
        for country
        in countries
    }

    # ========================================================
    # DOCUMENTI CORE
    # ========================================================

    sources_document = (
        build_cai_sources_document(
            sources
        )
    )

    entities_document = (
        build_cai_entities_document(
            entities,
            valid_source_ids=source_ids,
        )
    )

    countries_document = (
        build_cai_countries_document(
            countries,
            lexicon=lexicon,
            valid_source_ids=source_ids,
            valid_relation_ids=relation_ids,
        )
    )

    relations_document = (
        build_cai_relations_document(
            relation_registry,
            valid_entity_ids=entity_ids,
            valid_source_ids=source_ids,
            valid_country_ids=country_ids,
        )
    )

    # ========================================================
    # VALIDAZIONE DOCUMENTI CORE
    # ========================================================

    if (
        validate_cai_sources_document(
            sources_document
        )
        != []
    ):
        raise RuntimeError(
            "Documento FONTI CAI non valido."
        )

    if (
        validate_cai_entities_document(
            entities_document,
            valid_source_ids=source_ids,
        )
        != []
    ):
        raise RuntimeError(
            "Documento ENTI CAI non valido."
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
            "Documento PAESI CAI non valido."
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
            "Documento ENTE_PAESE CAI non valido."
        )

    # ========================================================
    # STATISTICHE — FETCH
    # ========================================================

    statistics_fetched = (
        fetch_latest_cai_statistics()
    )

    # ========================================================
    # STATISTICHE — PARSER
    # ========================================================

    statistics_parsed = (
        parse_fetched_statistics(
            statistics_fetched
        )
    )

    # ========================================================
    # STATISTICHE — CROSSCHECK GREZZO
    #
    # Può risultare ERROR per divergenze reali fra i due PDF.
    # Il report viene preservato nel documento statistico.
    # ========================================================

    statistics_crosscheck = (
        build_statistics_crosscheck(
            statistics_parsed
        )
    )

    # ========================================================
    # STATISTICHE — RESOLVER CANONICO
    # ========================================================

    statistics_resolved = (
        resolve_statistics_records(
            statistics_parsed,
            entities=entities,
            countries=countries,
        )
    )

    if (
        statistics_resolved[
            "counts"
        ][
            "unresolved_records"
        ]
        != 0
    ):
        raise RuntimeError(
            "Statistiche CAI con record "
            "non risolti."
        )

    if (
        statistics_resolved[
            "counts"
        ][
            "semantic_queue_items"
        ]
        != 0
    ):
        raise RuntimeError(
            "Statistiche CAI con semantic "
            "queue non vuota."
        )

    # ========================================================
    # STATISTICHE — DOCUMENTO PERSISTENTE
    # ========================================================

    statistics_document = (
        build_statistics_document(
            fetched=statistics_fetched,
            parsed=statistics_parsed,
            resolved=statistics_resolved,
            crosscheck=statistics_crosscheck,
            entities=entities,
            countries=countries,
        )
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
            "Documento STATISTICHE CAI "
            "non valido."
        )

    # ========================================================
    # SNAPSHOT
    # ========================================================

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

    if (
        validate_cai_snapshot(
            snapshot,
            lexicon=lexicon,
        )
        != []
    ):
        raise RuntimeError(
            "Snapshot CAI non valido."
        )

    # ========================================================
    # VALIDAZIONE.JSON
    # ========================================================

    validation_artifact = (
        build_cai_validation_artifact(
            snapshot=snapshot,
            lexicon=lexicon,
        )
    )

    if (
        validate_cai_validation_artifact(
            validation_artifact,
            snapshot=snapshot,
            lexicon=lexicon,
        )
        != []
    ):
        raise RuntimeError(
            "Artefatto validazione CAI "
            "non valido."
        )

    # ========================================================
    # RUN_MANIFEST.JSON
    # ========================================================

    validated_at_utc = (
        utc_now_iso()
    )

    run_manifest = (
        build_cai_run_manifest(
            snapshot=snapshot,
            validation_artifact=validation_artifact,
            lexicon=lexicon,
            fetched=fetched,
            refresh_version=CAI_REFRESH_VERSION,
            started_at_utc=started_at_utc,
            validated_at_utc=validated_at_utc,
        )
    )

    if (
        validate_cai_run_manifest(
            run_manifest,
            snapshot=snapshot,
            validation_artifact=validation_artifact,
            lexicon=lexicon,
            fetched=fetched,
        )
        != []
    ):
        raise RuntimeError(
            "Run manifest CAI non valido."
        )

    # ========================================================
    # STATO COMPLETO
    # ========================================================

    artifacts = {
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

        "snapshot":
            snapshot,

        "validazione":
            validation_artifact,

        "run_manifest":
            run_manifest,
    }

    return {
        "started_at_utc":
            started_at_utc,

        "validated_at_utc":
            validated_at_utc,

        "fetched":
            fetched,

        "sources":
            sources,

        "source_ids":
            source_ids,

        "blocks":
            blocks,

        "entities":
            entities,

        "entity_ids":
            entity_ids,

        "lexicon":
            lexicon,

        "relation_registry":
            relation_registry,

        "relations":
            relations,

        "relation_ids":
            relation_ids,

        "countries":
            countries,

        "country_ids":
            country_ids,

        "statistics_fetched":
            statistics_fetched,

        "statistics_parsed":
            statistics_parsed,

        "statistics_crosscheck":
            statistics_crosscheck,

        "statistics_resolved":
            statistics_resolved,

        "statistics_document":
            statistics_document,

        "snapshot":
            snapshot,

        "validation_artifact":
            validation_artifact,

        "run_manifest":
            run_manifest,

        "artifacts":
            artifacts,
    }


# ============================================================
# STAGING
# ============================================================

def create_staging_dir(
    ctx: GlobalCaiContext,
) -> Path:
    staging_dir = (
        ctx.output_dir
        / (
            ".staging_"
            + uuid.uuid4().hex
        )
    )

    staging_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    return staging_dir


def stage_documents(
    ctx: GlobalCaiContext,
    state: dict,
) -> tuple[
    Path,
    dict[str, Path],
]:
    staging_dir = (
        create_staging_dir(
            ctx
        )
    )

    paths = {
        key:
            staging_dir
            / filename

        for key, filename
        in CAI_ARTIFACT_FILENAMES.items()
    }

    source_ids = (
        state[
            "source_ids"
        ]
    )

    entity_ids = (
        state[
            "entity_ids"
        ]
    )

    country_ids = (
        state[
            "country_ids"
        ]
    )

    relation_ids = (
        state[
            "relation_ids"
        ]
    )

    lexicon = (
        state[
            "lexicon"
        ]
    )

    fetched = (
        state[
            "fetched"
        ]
    )

    artifacts = (
        state[
            "artifacts"
        ]
    )

    # ========================================================
    # SCRITTURA STAGING — CORE
    # ========================================================

    write_cai_sources_document(
        paths[
            "fonti"
        ],
        state[
            "sources"
        ],
    )

    write_cai_entities_document(
        paths[
            "enti"
        ],
        state[
            "entities"
        ],
        valid_source_ids=source_ids,
    )

    write_cai_countries_document(
        paths[
            "paesi"
        ],
        state[
            "countries"
        ],
        lexicon=lexicon,
        valid_source_ids=source_ids,
        valid_relation_ids=relation_ids,
    )

    write_cai_relations_document(
        paths[
            "ente_paese"
        ],
        state[
            "relation_registry"
        ],
        valid_entity_ids=entity_ids,
        valid_source_ids=source_ids,
        valid_country_ids=country_ids,
    )

    # ========================================================
    # SCRITTURA STAGING — STATISTICHE
    # ========================================================

    statistics_bytes = (
        statistics_document_json_bytes(
            artifacts[
                "statistiche"
            ],
            entities=state[
                "entities"
            ],
            countries=state[
                "countries"
            ],
        )
    )

    paths[
        "statistiche"
    ].write_bytes(
        statistics_bytes
    )

    # ========================================================
    # SCRITTURA STAGING — SNAPSHOT
    # ========================================================

    write_cai_snapshot(
        paths[
            "snapshot"
        ],
        sources_document=artifacts[
            "fonti"
        ],
        entities_document=artifacts[
            "enti"
        ],
        countries_document=artifacts[
            "paesi"
        ],
        relations_document=artifacts[
            "ente_paese"
        ],
        statistics_document=artifacts[
            "statistiche"
        ],
        lexicon=lexicon,
    )

    # ========================================================
    # SCRITTURA STAGING — VALIDAZIONE
    # ========================================================

    write_cai_validation_artifact(
        paths[
            "validazione"
        ],
        snapshot=state[
            "snapshot"
        ],
        lexicon=lexicon,
    )

    # ========================================================
    # SCRITTURA STAGING — MANIFEST
    # ========================================================

    write_cai_run_manifest(
        paths[
            "run_manifest"
        ],
        snapshot=state[
            "snapshot"
        ],
        validation_artifact=state[
            "validation_artifact"
        ],
        lexicon=lexicon,
        fetched=fetched,
        refresh_version=CAI_REFRESH_VERSION,
        started_at_utc=state[
            "started_at_utc"
        ],
        validated_at_utc=state[
            "validated_at_utc"
        ],
    )

    # ========================================================
    # ROUNDTRIP — CORE
    # ========================================================

    loaded_sources = (
        load_cai_sources_document(
            paths[
                "fonti"
            ]
        )
    )

    loaded_entities = (
        load_cai_entities_document(
            paths[
                "enti"
            ],
            valid_source_ids=source_ids,
        )
    )

    loaded_countries = (
        load_cai_countries_document(
            paths[
                "paesi"
            ],
            lexicon=lexicon,
            valid_source_ids=source_ids,
            valid_relation_ids=relation_ids,
        )
    )

    loaded_relations = (
        load_cai_relations_document(
            paths[
                "ente_paese"
            ],
            valid_entity_ids=entity_ids,
            valid_source_ids=source_ids,
            valid_country_ids=country_ids,
        )
    )

    # ========================================================
    # ROUNDTRIP — STATISTICHE
    # ========================================================

    loaded_statistics = (
        load_statistics_document_file(
            paths[
                "statistiche"
            ],
            entities=state[
                "entities"
            ],
            countries=state[
                "countries"
            ],
        )
    )

    # ========================================================
    # ROUNDTRIP — SNAPSHOT / VALIDAZIONE / MANIFEST
    # ========================================================

    loaded_snapshot = (
        load_cai_snapshot(
            paths[
                "snapshot"
            ],
            lexicon=lexicon,
        )
    )

    loaded_validation = (
        load_cai_validation_artifact(
            paths[
                "validazione"
            ],
            snapshot=loaded_snapshot,
            lexicon=lexicon,
        )
    )

    loaded_manifest = (
        load_cai_run_manifest(
            paths[
                "run_manifest"
            ],
            snapshot=loaded_snapshot,
            validation_artifact=loaded_validation,
            lexicon=lexicon,
            fetched=fetched,
        )
    )

    loaded = {
        "fonti":
            loaded_sources,

        "enti":
            loaded_entities,

        "paesi":
            loaded_countries,

        "ente_paese":
            loaded_relations,

        "statistiche":
            loaded_statistics,

        "snapshot":
            loaded_snapshot,

        "validazione":
            loaded_validation,

        "run_manifest":
            loaded_manifest,
    }

    # ========================================================
    # CONFRONTO ROUNDTRIP
    # ========================================================

    for key in COMMIT_ORDER:
        if (
            loaded[
                key
            ]
            != artifacts[
                key
            ]
        ):
            raise RuntimeError(
                "Roundtrip staging incoerente: "
                f"{key}."
            )

    return (
        staging_dir,
        paths,
    )


# ============================================================
# PERCORSI FINALI
# ============================================================

def final_paths(
    ctx: GlobalCaiContext,
) -> dict[str, Path]:
    return {
        "fonti":
            ctx.fonti_file,

        "enti":
            ctx.enti_file,

        "paesi":
            ctx.paesi_file,

        "ente_paese":
            ctx.ente_paese_file,

        "statistiche":
            (
                ctx.output_dir
                / CAI_ARTIFACT_FILENAMES[
                    "statistiche"
                ]
            ),

        "snapshot":
            ctx.snapshot_file,

        "validazione":
            ctx.validazione_file,

        "run_manifest":
            ctx.manifest_file,
    }


# ============================================================
# ROLLBACK
# ============================================================

def rollback_transaction(
    transaction: dict,
) -> None:
    targets = (
        transaction[
            "targets"
        ]
    )

    backups = (
        transaction[
            "backups"
        ]
    )

    committed = (
        transaction[
            "committed"
        ]
    )

    backup_dir = (
        transaction[
            "backup_dir"
        ]
    )

    rollback_errors = []

    for key in reversed(
        committed
    ):
        target = (
            targets[
                key
            ]
        )

        backup = (
            backups.get(
                key
            )
        )

        try:
            if (
                backup is not None
                and backup.exists()
            ):
                shutil.copy2(
                    backup,
                    target,
                )

            else:
                target.unlink(
                    missing_ok=True
                )

        except Exception as exc:
            rollback_errors.append(
                (
                    key,
                    str(
                        exc
                    ),
                )
            )

    if rollback_errors:
        raise RuntimeError(
            "Rollback CAI incompleto. "
            f"Backup conservato in: "
            f"{backup_dir}. "
            f"Errori: {rollback_errors}"
        )

    shutil.rmtree(
        backup_dir,
        ignore_errors=True,
    )


# ============================================================
# COMMIT TRANSAZIONALE
# ============================================================

def commit_staged_documents(
    ctx: GlobalCaiContext,
    staged_paths: dict[str, Path],
) -> dict:
    targets = (
        final_paths(
            ctx
        )
    )

    backup_dir = (
        ctx.output_dir
        / (
            ".backup_"
            + uuid.uuid4().hex
        )
    )

    backup_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    backups = {}
    committed = []

    # ========================================================
    # BACKUP
    # ========================================================

    for key, target in (
        targets.items()
    ):
        if not target.exists():
            continue

        backup_path = (
            backup_dir
            / target.name
        )

        shutil.copy2(
            target,
            backup_path,
        )

        backups[
            key
        ] = backup_path

    transaction = {
        "targets":
            targets,

        "backups":
            backups,

        "committed":
            committed,

        "backup_dir":
            backup_dir,
    }

    # ========================================================
    # COMMIT
    # ========================================================

    try:
        for key in COMMIT_ORDER:
            staged = (
                staged_paths[
                    key
                ]
            )

            target = (
                targets[
                    key
                ]
            )

            if not staged.exists():
                raise RuntimeError(
                    "File staging mancante: "
                    f"{staged}"
                )

            os.replace(
                staged,
                target,
            )

            committed.append(
                key
            )

    except Exception as commit_exc:
        try:
            rollback_transaction(
                transaction
            )

        except Exception as rollback_exc:
            raise RuntimeError(
                "Commit CAI fallito e rollback "
                "non completamente riuscito. "
                f"Errore commit: {commit_exc}. "
                f"Errore rollback: {rollback_exc}"
            ) from commit_exc

        raise RuntimeError(
            "Commit CAI fallito. "
            "Rollback completato. "
            f"Errore: {commit_exc}"
        ) from commit_exc

    return transaction


def finalize_transaction(
    transaction: dict,
) -> None:
    backup_dir = (
        transaction[
            "backup_dir"
        ]
    )

    shutil.rmtree(
        backup_dir,
        ignore_errors=True,
    )


# ============================================================
# VALIDAZIONE POST-COMMIT
# ============================================================

def validate_committed_state(
    ctx: GlobalCaiContext,
    state: dict,
) -> None:
    source_ids = (
        state[
            "source_ids"
        ]
    )

    entity_ids = (
        state[
            "entity_ids"
        ]
    )

    country_ids = (
        state[
            "country_ids"
        ]
    )

    relation_ids = (
        state[
            "relation_ids"
        ]
    )

    lexicon = (
        state[
            "lexicon"
        ]
    )

    fetched = (
        state[
            "fetched"
        ]
    )

    expected = (
        state[
            "artifacts"
        ]
    )

    paths = (
        final_paths(
            ctx
        )
    )

    # ========================================================
    # LETTURA POST-COMMIT — CORE
    # ========================================================

    sources_document = (
        load_cai_sources_document(
            paths[
                "fonti"
            ]
        )
    )

    entities_document = (
        load_cai_entities_document(
            paths[
                "enti"
            ],
            valid_source_ids=source_ids,
        )
    )

    countries_document = (
        load_cai_countries_document(
            paths[
                "paesi"
            ],
            lexicon=lexicon,
            valid_source_ids=source_ids,
            valid_relation_ids=relation_ids,
        )
    )

    relations_document = (
        load_cai_relations_document(
            paths[
                "ente_paese"
            ],
            valid_entity_ids=entity_ids,
            valid_source_ids=source_ids,
            valid_country_ids=country_ids,
        )
    )

    # ========================================================
    # LETTURA POST-COMMIT — STATISTICHE
    # ========================================================

    statistics_document = (
        load_statistics_document_file(
            paths[
                "statistiche"
            ],
            entities=state[
                "entities"
            ],
            countries=state[
                "countries"
            ],
        )
    )

    # ========================================================
    # LETTURA POST-COMMIT — SNAPSHOT / VALIDAZIONE / MANIFEST
    # ========================================================

    snapshot = (
        load_cai_snapshot(
            paths[
                "snapshot"
            ],
            lexicon=lexicon,
        )
    )

    validation_artifact = (
        load_cai_validation_artifact(
            paths[
                "validazione"
            ],
            snapshot=snapshot,
            lexicon=lexicon,
        )
    )

    run_manifest = (
        load_cai_run_manifest(
            paths[
                "run_manifest"
            ],
            snapshot=snapshot,
            validation_artifact=validation_artifact,
            lexicon=lexicon,
            fetched=fetched,
        )
    )

    actual = {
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

        "snapshot":
            snapshot,

        "validazione":
            validation_artifact,

        "run_manifest":
            run_manifest,
    }

    # ========================================================
    # CONFRONTO POST-COMMIT
    # ========================================================

    for key in COMMIT_ORDER:
        if (
            actual[
                key
            ]
            != expected[
                key
            ]
        ):
            raise RuntimeError(
                "Post-commit incoerente: "
                f"{key}."
            )


# ============================================================
# MAIN
# ============================================================

def main() -> int:
    ctx = (
        GlobalCaiContext.create()
    )

    staging_dir = None
    transaction = None

    started_at_utc = (
        utc_now_iso()
    )

    print("=" * 70)
    print("CAI LIVE REFRESH")
    print("=" * 70)

    try:
        # ====================================================
        # BUILD + VALIDAZIONE
        # ====================================================

        print()
        print("[1] BUILD LIVE + VALIDAZIONE")

        state = (
            build_live_cai_state(
                started_at_utc=started_at_utc,
            )
        )

        print(
            "FONTI:",
            len(
                state[
                    "sources"
                ]
            ),
        )

        print(
            "BLOCCHI:",
            len(
                state[
                    "blocks"
                ]
            ),
        )

        print(
            "ENTI:",
            len(
                state[
                    "entities"
                ]
            ),
        )

        print(
            "PAESI:",
            len(
                state[
                    "countries"
                ]
            ),
        )

        print(
            "RELAZIONI:",
            len(
                state[
                    "relations"
                ]
            ),
        )

        print(
            "RELATION KEYS:",
            len({
                relation[
                    "relation_key"
                ]
                for relation
                in state[
                    "relations"
                ]
            }),
        )

        print(
            "SEMANTIC QUEUE RELAZIONI:",
            len(
                state[
                    "relation_registry"
                ][
                    "semantic_queue"
                ]
            ),
        )

        print(
            "ERRORI STRUTTURALI:",
            len(
                state[
                    "relation_registry"
                ][
                    "structural_errors"
                ]
            ),
        )

        statistics_counts = (
            state[
                "statistics_document"
            ][
                "counts"
            ]
        )

        print(
            "STATISTICHE SOURCE ROWS:",
            statistics_counts[
                "source_rows"
            ],
        )

        print(
            "STATISTICHE RECORD CANONICI:",
            statistics_counts[
                "canonical_records"
            ],
        )

        print(
            "STATISTICHE DUAL SOURCE:",
            statistics_counts[
                "dual_source_records"
            ],
        )

        print(
            "STATISTICHE SINGLE SOURCE:",
            statistics_counts[
                "single_source_records"
            ],
        )

        print(
            "STATISTICHE CONFLITTI:",
            statistics_counts[
                "conflict_records"
            ],
        )

        print(
            "STATISTICHE NON INDICATO:",
            statistics_counts[
                "unassigned_country_records"
            ],
        )

        print(
            "STATISTICHE LEXICON ONLY:",
            statistics_counts[
                "lexicon_only_country_records"
            ],
        )

        print(
            "STATISTICHE MULTIROW:",
            statistics_counts[
                "multirow_dimension_attestations"
            ],
        )

        print(
            "STATISTICHE SEMANTIC QUEUE:",
            statistics_counts[
                "semantic_queue_items"
            ],
        )

        print(
            "STATISTICHE RAW CROSSCHECK:",
            state[
                "statistics_crosscheck"
            ][
                "status"
            ],
        )

        print(
            "SNAPSHOT ID:",
            state[
                "snapshot"
            ][
                "snapshot_id"
            ],
        )

        print(
            "RUN ID:",
            state[
                "run_manifest"
            ][
                "run_id"
            ],
        )

        # ====================================================
        # STAGING + ROUNDTRIP
        # ====================================================

        print()
        print("[2] STAGING + ROUNDTRIP")

        (
            staging_dir,
            staged_paths,
        ) = stage_documents(
            ctx,
            state,
        )

        print(
            "STAGING VALIDATO:",
            True,
        )

        print(
            "ARTEFATTI STAGING:",
            len(
                COMMIT_ORDER
            ),
        )

        # ====================================================
        # COMMIT
        # ====================================================

        print()
        print("[3] COMMIT")

        transaction = (
            commit_staged_documents(
                ctx,
                staged_paths,
            )
        )

        print(
            "COMMIT COMPLETATO:",
            True,
        )

        # ====================================================
        # VALIDAZIONE POST-COMMIT
        # ====================================================

        print()
        print("[4] VALIDAZIONE POST-COMMIT")

        try:
            validate_committed_state(
                ctx,
                state,
            )

        except Exception as validation_exc:
            try:
                rollback_transaction(
                    transaction
                )

                transaction = None

            except Exception as rollback_exc:
                raise RuntimeError(
                    "Validazione post-commit "
                    "fallita e rollback "
                    "non completamente riuscito. "
                    f"Errore validazione: "
                    f"{validation_exc}. "
                    f"Errore rollback: "
                    f"{rollback_exc}"
                ) from validation_exc

            raise RuntimeError(
                "Validazione post-commit "
                "fallita. Rollback completato. "
                f"Errore: {validation_exc}"
            ) from validation_exc

        print(
            "POST-COMMIT VALIDATO:",
            True,
        )

        # ====================================================
        # CHIUSURA TRANSAZIONE
        # ====================================================

        finalize_transaction(
            transaction
        )

        transaction = None

        print(
            "BACKUP TRANSAZIONALE RIMOSSO:",
            True,
        )

    except Exception as exc:
        print()
        print("=" * 70)
        print("CAI LIVE REFRESH: FAIL")
        print(str(exc))
        print("=" * 70)

        return 1

    finally:
        if (
            staging_dir is not None
            and staging_dir.exists()
        ):
            shutil.rmtree(
                staging_dir,
                ignore_errors=True,
            )

    print()
    print("=" * 70)
    print("CAI LIVE REFRESH: PASS")
    print("=" * 70)

    return 0


if __name__ == "__main__":
    sys.exit(
        main()
    )