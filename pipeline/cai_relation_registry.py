import hashlib

from pipeline.cai_contract import (
    build_ente_paese_record,
    decode_cai_relation_status,
)

from pipeline.cai_country_lexicon import (
    build_country_lexicon,
)

from pipeline.cai_country_segmenter import (
    DA_RISOLVERE_SEMANTICAMENTE,
    RISOLTO_DETERMINISTICAMENTE,
    segment_country_cell,
)

from pipeline.cai_entity_registry import (
    canonical_entity_key,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_RELATION_REGISTRY_VERSION = "2.0"
CAI_RELATION_ID_VERSION = "2.0"

RELATION_ID_PREFIX = "CAI-R-"
RELATION_KEY_PREFIX = "CAI-RK-"


# ============================================================
# IDENTITÀ RELAZIONE
# ============================================================

def _relation_identity_parts(
    entity_id: str,
    country_id: str,
    source_id: str,
) -> tuple[str, str, str]:
    parts = (
        str(entity_id or "").strip(),
        str(country_id or "").strip(),
        str(source_id or "").strip(),
    )

    if not parts[0].startswith(
        "CAI-E-"
    ):
        raise ValueError(
            "entity_id non valido."
        )

    if not parts[1].startswith(
        "CAI-P-"
    ):
        raise ValueError(
            "country_id non valido."
        )

    if not parts[2].startswith(
        "CAI-S-"
    ):
        raise ValueError(
            "source_id non valido."
        )

    return parts


def stable_cai_relation_key(
    entity_id: str,
    country_id: str,
    source_id: str,
) -> str:
    parts = _relation_identity_parts(
        entity_id,
        country_id,
        source_id,
    )

    payload = "|".join(
        parts
    )

    digest = hashlib.sha256(
        payload.encode(
            "utf-8"
        )
    ).hexdigest().upper()

    return (
        RELATION_KEY_PREFIX
        + digest[:20]
    )


def stable_cai_relation_id(
    entity_id: str,
    country_id: str,
    source_id: str,
    attestation_index: int = 1,
) -> str:
    parts = _relation_identity_parts(
        entity_id,
        country_id,
        source_id,
    )

    if (
        not isinstance(
            attestation_index,
            int,
        )
        or isinstance(
            attestation_index,
            bool,
        )
        or attestation_index < 1
    ):
        raise ValueError(
            "attestation_index non valido."
        )

    # ========================================================
    # COMPATIBILITÀ CON ID V1
    # ========================================================
    #
    # La prima attestazione mantiene esattamente il payload
    # storico:
    #
    #   entity_id | country_id | source_id
    #
    # quindi gli ID già prodotti per le relazioni singole
    # rimangono invariati.
    #
    # Solo le attestazioni aggiuntive introducono l'indice.
    # ========================================================

    payload = "|".join(
        parts
    )

    if attestation_index > 1:
        payload += (
            "|ATTESTATION:"
            + str(
                attestation_index
            )
        )

    digest = hashlib.sha256(
        payload.encode(
            "utf-8"
        )
    ).hexdigest().upper()

    return (
        RELATION_ID_PREFIX
        + digest[:20]
    )


# ============================================================
# MAPPA ENTI
# ============================================================

def build_entity_map(
    entities: list[dict],
) -> dict[str, dict]:
    if not isinstance(
        entities,
        list,
    ):
        raise RuntimeError(
            "entities non è una lista."
        )

    result = {}

    for entity in entities:
        if not isinstance(
            entity,
            dict,
        ):
            raise RuntimeError(
                "ENTE_CAI non-oggetto."
            )

        entity_key = entity.get(
            "entity_key"
        )

        entity_id = entity.get(
            "entity_id"
        )

        if (
            not isinstance(
                entity_key,
                str,
            )
            or not entity_key
        ):
            raise RuntimeError(
                "entity_key mancante."
            )

        if (
            not isinstance(
                entity_id,
                str,
            )
            or not entity_id.startswith(
                "CAI-E-"
            )
        ):
            raise RuntimeError(
                "entity_id non valido."
            )

        if entity_key in result:
            raise RuntimeError(
                "entity_key duplicata: "
                f"{entity_key}"
            )

        result[
            entity_key
        ] = entity

    return result


# ============================================================
# COSTRUZIONE REGISTRY RELAZIONI
# ============================================================

def build_cai_relation_registry(
    blocks: list[dict],
    entities: list[dict],
    lexicon: dict | None = None,
) -> dict:
    if not isinstance(
        blocks,
        list,
    ):
        raise RuntimeError(
            "blocks non è una lista."
        )

    if lexicon is None:
        lexicon = (
            build_country_lexicon()
        )

    entity_map = (
        build_entity_map(
            entities
        )
    )

    relations = []
    semantic_queue = []
    structural_errors = []

    # Numero progressivo delle attestazioni all'interno dello
    # stesso rapporto ente + paese + fonte.
    attestation_counters = {}

    # Protezione fail-closed contro duplicati esatti prodotti
    # accidentalmente dal parsing.
    seen_exact_attestations = set()

    for block in blocks:
        if not isinstance(
            block,
            dict,
        ):
            raise RuntimeError(
                "Blocco CAI non-oggetto."
            )

        ente_nome = str(
            block.get(
                "ente_nome"
            )
            or ""
        ).strip()

        source_id = str(
            block.get(
                "source_id"
            )
            or ""
        ).strip()

        source_role = str(
            block.get(
                "source_role"
            )
            or ""
        ).strip()

        paesi_raw = str(
            block.get(
                "paesi_raw"
            )
            or ""
        ).strip()

        if not paesi_raw:
            continue

        entity_key = (
            canonical_entity_key(
                ente_nome
            )
        )

        entity = entity_map.get(
            entity_key
        )

        if entity is None:
            raise RuntimeError(
                "Ente del blocco non presente "
                "nel registry ENTI_CAI: "
                f"{ente_nome}"
            )

        entity_id = entity[
            "entity_id"
        ]

        segmented = (
            segment_country_cell(
                paesi_raw,
                lexicon,
            )
        )

        for error in segmented.get(
            "structural_errors",
            [],
        ):
            structural_errors.append({
                "entity_id":
                    entity_id,

                "ente_nome":
                    ente_nome,

                "source_id":
                    source_id,

                "source_role":
                    source_role,

                "error":
                    error,
            })

        for segment in segmented.get(
            "segments",
            [],
        ):
            outcome = segment.get(
                "esito"
            )

            # =================================================
            # CODA PER RISOLUZIONE AI
            # =================================================

            if (
                outcome
                == DA_RISOLVERE_SEMANTICAMENTE
            ):
                semantic_queue.append({
                    "entity_id":
                        entity_id,

                    "ente_nome":
                        ente_nome,

                    "source_id":
                        source_id,

                    "source_role":
                        source_role,

                    "continente":
                        segment.get(
                            "continente"
                        ),

                    "testo_raw":
                        segment.get(
                            "evidence_text"
                        ),

                    "paesi_raw":
                        paesi_raw,
                })

                continue

            # =================================================
            # RISOLUZIONE DETERMINISTICA
            # =================================================

            if (
                outcome
                != RISOLTO_DETERMINISTICAMENTE
            ):
                raise RuntimeError(
                    "Esito segmentatore "
                    f"non gestito: {outcome!r}"
                )

            country_id = str(
                segment.get(
                    "country_id"
                )
                or ""
            ).strip()

            country_code = str(
                segment.get(
                    "country_code"
                )
                or ""
            ).strip().upper()

            country_name = str(
                segment.get(
                    "nome_canonico"
                )
                or ""
            ).strip()

            marker = segment.get(
                "marker"
            )

            evidence_text = str(
                segment.get(
                    "evidence_text"
                )
                or ""
            ).strip()

            accreditamento_obbligatorio = (
                segment.get(
                    "accreditamento_obbligatorio"
                )
            )

            continente = segment.get(
                "continente"
            )

            # =================================================
            # DUPLICATO ESATTO
            # =================================================

            exact_attestation_key = (
                entity_id,
                country_id,
                source_id,
                str(
                    marker
                    or ""
                ).strip().upper(),
                accreditamento_obbligatorio,
                evidence_text,
            )

            if (
                exact_attestation_key
                in seen_exact_attestations
            ):
                raise RuntimeError(
                    "Attestazione CAI duplicata "
                    "esattamente nel parsing: "
                    f"{ente_nome} | "
                    f"{country_name} | "
                    f"{source_id} | "
                    f"{evidence_text}"
                )

            seen_exact_attestations.add(
                exact_attestation_key
            )

            # =================================================
            # RELATION KEY + ATTESTATION INDEX
            # =================================================

            relation_group = (
                entity_id,
                country_id,
                source_id,
            )

            attestation_index = (
                attestation_counters.get(
                    relation_group,
                    0,
                )
                + 1
            )

            attestation_counters[
                relation_group
            ] = attestation_index

            relation_key = (
                stable_cai_relation_key(
                    entity_id,
                    country_id,
                    source_id,
                )
            )

            relation_id = (
                stable_cai_relation_id(
                    entity_id,
                    country_id,
                    source_id,
                    attestation_index,
                )
            )

            stato = (
                decode_cai_relation_status(
                    marker,
                    source_role,
                )
            )

            base_record = (
                build_ente_paese_record(
                    ente_nome=ente_nome,
                    paese=country_name,
                    stato=stato,
                    accreditamento_obbligatorio=(
                        accreditamento_obbligatorio
                    ),
                    source_id=source_id,
                    source_role=source_role,
                    evidence_text=evidence_text,
                    marker=marker,
                    continente=continente,
                )
            )

            relation = {
                "relation_id":
                    relation_id,

                "relation_key":
                    relation_key,

                "attestation_index":
                    attestation_index,

                "entity_id":
                    entity_id,

                "country_id":
                    country_id,

                "country_code":
                    country_code,

                "nome_ente_fonte":
                    ente_nome,

                "nome_paese_fonte":
                    segment.get(
                        "nome_fonte"
                    ),
            }

            relation.update(
                base_record
            )

            relations.append(
                relation
            )

    relations.sort(
        key=lambda item: (
            item.get(
                "entity_id"
            ),
            item.get(
                "country_id"
            ),
            item.get(
                "source_id"
            ),
            item.get(
                "attestation_index"
            ),
        )
    )

    semantic_queue.sort(
        key=lambda item: (
            item.get(
                "entity_id"
            ),
            item.get(
                "source_id"
            ),
            item.get(
                "continente"
            )
            or "",
            item.get(
                "testo_raw"
            )
            or "",
        )
    )

    registry = {
        "registry_version":
            CAI_RELATION_REGISTRY_VERSION,

        "relation_id_version":
            CAI_RELATION_ID_VERSION,

        "relations":
            relations,

        "semantic_queue":
            semantic_queue,

        "structural_errors":
            structural_errors,
    }

    validate_cai_relation_registry(
        registry,
        valid_entity_ids={
            entity[
                "entity_id"
            ]
            for entity
            in entities
        },
    )

    return registry


# ============================================================
# VALIDAZIONE
# ============================================================

def validate_cai_relation_registry(
    registry: dict,
    valid_entity_ids: set[str] | None = None,
) -> list[str]:
    if not isinstance(
        registry,
        dict,
    ):
        raise RuntimeError(
            "Registry relazioni CAI "
            "non-oggetto."
        )

    if (
        registry.get(
            "registry_version"
        )
        != CAI_RELATION_REGISTRY_VERSION
    ):
        raise RuntimeError(
            "registry_version relazioni "
            "non valida."
        )

    if (
        registry.get(
            "relation_id_version"
        )
        != CAI_RELATION_ID_VERSION
    ):
        raise RuntimeError(
            "relation_id_version "
            "non valida."
        )

    relations = registry.get(
        "relations"
    )

    semantic_queue = registry.get(
        "semantic_queue"
    )

    structural_errors = registry.get(
        "structural_errors"
    )

    if not isinstance(
        relations,
        list,
    ):
        raise RuntimeError(
            "relations non è una lista."
        )

    if not isinstance(
        semantic_queue,
        list,
    ):
        raise RuntimeError(
            "semantic_queue non è una lista."
        )

    if not isinstance(
        structural_errors,
        list,
    ):
        raise RuntimeError(
            "structural_errors "
            "non è una lista."
        )

    seen_relation_ids = set()
    seen_exact_attestations = set()

    group_indexes = {}

    for index, relation in enumerate(
        relations,
        start=1,
    ):
        if not isinstance(
            relation,
            dict,
        ):
            raise RuntimeError(
                f"Relazione {index} non-oggetto."
            )

        relation_id = relation.get(
            "relation_id"
        )

        relation_key = relation.get(
            "relation_key"
        )

        attestation_index = relation.get(
            "attestation_index"
        )

        entity_id = relation.get(
            "entity_id"
        )

        country_id = relation.get(
            "country_id"
        )

        country_code = relation.get(
            "country_code"
        )

        source_id = relation.get(
            "source_id"
        )

        if (
            not isinstance(
                entity_id,
                str,
            )
            or not entity_id.startswith(
                "CAI-E-"
            )
        ):
            raise RuntimeError(
                f"Relazione {index}: "
                "entity_id non valido."
            )

        if (
            valid_entity_ids is not None
            and entity_id
            not in valid_entity_ids
        ):
            raise RuntimeError(
                f"Relazione {index}: "
                "entity_id inesistente."
            )

        if (
            not isinstance(
                country_code,
                str,
            )
            or len(
                country_code
            ) != 2
            or not country_code.isalpha()
        ):
            raise RuntimeError(
                f"Relazione {index}: "
                "country_code non valido."
            )

        country_code = (
            country_code.upper()
        )

        if (
            country_id
            != "CAI-P-"
            + country_code
        ):
            raise RuntimeError(
                f"Relazione {index}: "
                "country_id incoerente."
            )

        if (
            not isinstance(
                source_id,
                str,
            )
            or not source_id.startswith(
                "CAI-S-"
            )
        ):
            raise RuntimeError(
                f"Relazione {index}: "
                "source_id non valido."
            )

        if (
            not isinstance(
                attestation_index,
                int,
            )
            or isinstance(
                attestation_index,
                bool,
            )
            or attestation_index < 1
        ):
            raise RuntimeError(
                f"Relazione {index}: "
                "attestation_index non valido."
            )

        expected_relation_key = (
            stable_cai_relation_key(
                entity_id,
                country_id,
                source_id,
            )
        )

        if (
            relation_key
            != expected_relation_key
        ):
            raise RuntimeError(
                f"Relazione {index}: "
                "relation_key incoerente."
            )

        expected_relation_id = (
            stable_cai_relation_id(
                entity_id,
                country_id,
                source_id,
                attestation_index,
            )
        )

        if (
            relation_id
            != expected_relation_id
        ):
            raise RuntimeError(
                f"Relazione {index}: "
                "relation_id incoerente."
            )

        if (
            relation_id
            in seen_relation_ids
        ):
            raise RuntimeError(
                f"Relazione {index}: "
                "relation_id duplicato."
            )

        seen_relation_ids.add(
            relation_id
        )

        group_key = (
            entity_id,
            country_id,
            source_id,
        )

        indexes = (
            group_indexes.setdefault(
                group_key,
                set(),
            )
        )

        if attestation_index in indexes:
            raise RuntimeError(
                f"Relazione {index}: "
                "attestation_index duplicato "
                "nel medesimo relation_key."
            )

        indexes.add(
            attestation_index
        )

        exact_attestation_key = (
            entity_id,
            country_id,
            source_id,
            str(
                relation.get(
                    "marker"
                )
                or ""
            ).strip().upper(),
            relation.get(
                "accreditamento_obbligatorio"
            ),
            str(
                relation.get(
                    "evidence_text"
                )
                or ""
            ).strip(),
        )

        if (
            exact_attestation_key
            in seen_exact_attestations
        ):
            raise RuntimeError(
                f"Relazione {index}: "
                "attestazione esatta duplicata."
            )

        seen_exact_attestations.add(
            exact_attestation_key
        )

    # ========================================================
    # INDICI CONTIGUI PER OGNI RELATION KEY
    # ========================================================

    for group_key, indexes in (
        group_indexes.items()
    ):
        expected = set(
            range(
                1,
                len(indexes) + 1,
            )
        )

        if indexes != expected:
            raise RuntimeError(
                "attestation_index non contigui "
                "per relazione "
                f"{group_key}: "
                f"{sorted(indexes)}"
            )

    # ========================================================
    # SEMANTIC QUEUE
    # ========================================================

    for index, item in enumerate(
        semantic_queue,
        start=1,
    ):
        if not isinstance(
            item,
            dict,
        ):
            raise RuntimeError(
                f"Semantic queue {index} "
                "non-oggetto."
            )

        entity_id = item.get(
            "entity_id"
        )

        if (
            not isinstance(
                entity_id,
                str,
            )
            or not entity_id.startswith(
                "CAI-E-"
            )
        ):
            raise RuntimeError(
                f"Semantic queue {index}: "
                "entity_id non valido."
            )

        if (
            valid_entity_ids is not None
            and entity_id
            not in valid_entity_ids
        ):
            raise RuntimeError(
                f"Semantic queue {index}: "
                "entity_id inesistente."
            )

        testo_raw = item.get(
            "testo_raw"
        )

        if (
            not isinstance(
                testo_raw,
                str,
            )
            or not testo_raw.strip()
        ):
            raise RuntimeError(
                f"Semantic queue {index}: "
                "testo_raw mancante."
            )

    return []