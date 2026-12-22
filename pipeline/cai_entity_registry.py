import hashlib
import unicodedata
from collections import defaultdict
from urllib.parse import parse_qs, urlsplit


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_ENTITY_REGISTRY_VERSION = "1.0"
CAI_ENTITY_ID_VERSION = "1.0"

ENTITY_ID_PREFIX = "CAI-E-"


# ============================================================
# NORMALIZZAZIONE IDENTITÀ ENTE
# ============================================================

def canonical_entity_key(
    nome: str,
) -> str:
    if not isinstance(
        nome,
        str,
    ):
        raise ValueError(
            "Nome ente non-stringa."
        )

    normalized = (
        unicodedata.normalize(
            "NFKC",
            nome,
        )
        .casefold()
        .strip()
    )

    key = "".join(
        char
        for char in normalized
        if char.isalnum()
    )

    if not key:
        raise ValueError(
            "Nome ente privo di "
            "caratteri identificativi."
        )

    return key


# ============================================================
# ID STABILE
# ============================================================

def stable_cai_entity_id(
    nome: str,
) -> str:
    key = canonical_entity_key(
        nome
    )

    digest = hashlib.sha256(
        key.encode(
            "utf-8"
        )
    ).hexdigest().upper()

    return (
        ENTITY_ID_PREFIX
        + digest[:20]
    )


# ============================================================
# ID ISTITUZIONALI OPZIONALI
# ============================================================

def extract_institutional_ids(
    source: dict,
) -> dict:
    result = {
        "uid": [],
        "id_ente": [],
    }

    if not isinstance(
        source,
        dict,
    ):
        return result

    url = (
        source.get(
            "canonical_url"
        )
        or source.get(
            "url"
        )
        or ""
    )

    if not isinstance(
        url,
        str,
    ):
        return result

    try:
        query = parse_qs(
            urlsplit(
                url
            ).query,
            keep_blank_values=False,
        )

    except Exception:
        return result

    for key, values in query.items():
        normalized_key = (
            str(key)
            .strip()
            .casefold()
        )

        clean_values = sorted({
            str(value).strip()
            for value in values
            if str(value).strip()
        })

        if normalized_key == "uid":
            result[
                "uid"
            ].extend(
                clean_values
            )

        elif normalized_key == "idente":
            result[
                "id_ente"
            ].extend(
                clean_values
            )

    result["uid"] = sorted(
        set(
            result["uid"]
        )
    )

    result["id_ente"] = sorted(
        set(
            result["id_ente"]
        )
    )

    return result


# ============================================================
# COSTRUZIONE REGISTRY
# ============================================================

def build_cai_entity_registry(
    blocks: list[dict],
    sources: list[dict] | None = None,
) -> list[dict]:
    if not isinstance(
        blocks,
        list,
    ):
        raise RuntimeError(
            "blocks CAI non è una lista."
        )

    if (
        sources is not None
        and not isinstance(
            sources,
            list,
        )
    ):
        raise RuntimeError(
            "sources CAI non è una lista."
        )

    source_by_id = {}

    if sources is not None:
        for source in sources:
            if not isinstance(
                source,
                dict,
            ):
                raise RuntimeError(
                    "Fonte CAI non-oggetto."
                )

            source_id = source.get(
                "source_id"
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
                    "source_id CAI non valido."
                )

            if source_id in source_by_id:
                raise RuntimeError(
                    "source_id CAI duplicato: "
                    f"{source_id}"
                )

            source_by_id[
                source_id
            ] = source

    grouped = defaultdict(
        list
    )

    for block in blocks:
        if not isinstance(
            block,
            dict,
        ):
            raise RuntimeError(
                "Blocco CAI non-oggetto."
            )

        nome = block.get(
            "ente_nome"
        )

        source_id = block.get(
            "source_id"
        )

        source_role = block.get(
            "source_role"
        )

        if (
            not isinstance(
                nome,
                str,
            )
            or not nome.strip()
        ):
            raise RuntimeError(
                "Blocco CAI senza ente_nome."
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
                "Blocco CAI con "
                "source_id non valido."
            )

        if (
            sources is not None
            and source_id
            not in source_by_id
        ):
            raise RuntimeError(
                "Blocco CAI riferisce "
                "una fonte inesistente: "
                f"{source_id}"
            )

        if (
            not isinstance(
                source_role,
                str,
            )
            or not source_role.strip()
        ):
            raise RuntimeError(
                "Blocco CAI senza "
                "source_role."
            )

        grouped[
            canonical_entity_key(
                nome
            )
        ].append(
            block
        )

    registry = []

    for entity_key in sorted(
        grouped
    ):
        entity_blocks = (
            grouped[
                entity_key
            ]
        )

        aliases = sorted(
            {
                str(
                    block.get(
                        "ente_nome"
                    )
                ).strip()
                for block
                in entity_blocks
                if str(
                    block.get(
                        "ente_nome"
                    )
                    or ""
                ).strip()
            },
            key=lambda value: (
                value.casefold(),
                value,
            ),
        )

        if not aliases:
            raise RuntimeError(
                "Gruppo ente senza alias."
            )

        # Il nome canonico è una scelta
        # deterministica fra gli alias.
        # Non entra nel calcolo dell'ID:
        # l'ID dipende dalla chiave canonica.
        nome_canonico = aliases[0]

        expected_id = (
            ENTITY_ID_PREFIX
            + hashlib.sha256(
                entity_key.encode(
                    "utf-8"
                )
            ).hexdigest().upper()[:20]
        )

        source_ids = sorted({
            block.get(
                "source_id"
            )
            for block in entity_blocks
        })

        source_roles = sorted({
            block.get(
                "source_role"
            )
            for block in entity_blocks
        })

        institutional_uid = set()
        institutional_id_ente = set()

        if sources is not None:
            for source_id in source_ids:
                institutional = (
                    extract_institutional_ids(
                        source_by_id[
                            source_id
                        ]
                    )
                )

                institutional_uid.update(
                    institutional[
                        "uid"
                    ]
                )

                institutional_id_ente.update(
                    institutional[
                        "id_ente"
                    ]
                )

        source_records = []

        for block in sorted(
            entity_blocks,
            key=lambda item: (
                str(
                    item.get(
                        "source_id"
                    )
                ),
                str(
                    item.get(
                        "source_role"
                    )
                ),
                str(
                    item.get(
                        "ente_nome"
                    )
                ).casefold(),
            ),
        ):
            source_records.append({
                "source_id":
                    block.get(
                        "source_id"
                    ),

                "source_role":
                    block.get(
                        "source_role"
                    ),

                "nome_fonte":
                    str(
                        block.get(
                            "ente_nome"
                        )
                        or ""
                    ).strip(),

                "sede_raw":
                    (
                        str(
                            block.get(
                                "sede_raw"
                            )
                            or ""
                        ).strip()
                    ),

                "ambito_nazionale_raw":
                    (
                        str(
                            block.get(
                                "ambito_nazionale_raw"
                            )
                            or ""
                        ).strip()
                        or None
                    ),
            })

        entity = {
            "entity_id":
                expected_id,

            "entity_key":
                entity_key,

            "nome_canonico":
                nome_canonico,

            "aliases":
                aliases,

            "institutional_ids": {
                "uid":
                    sorted(
                        institutional_uid
                    ),

                "id_ente":
                    sorted(
                        institutional_id_ente
                    ),
            },

            "source_ids":
                source_ids,

            "source_roles":
                source_roles,

            "source_records":
                source_records,
        }

        registry.append(
            entity
        )

    validate_cai_entity_registry(
        registry,
        valid_source_ids=(
            set(
                source_by_id
            )
            if sources is not None
            else None
        ),
    )

    return registry


# ============================================================
# VALIDAZIONE REGISTRY
# ============================================================

def validate_cai_entity_registry(
    registry: list[dict],
    valid_source_ids: set[str] | None = None,
) -> list[str]:
    if not isinstance(
        registry,
        list,
    ):
        raise RuntimeError(
            "Registry ENTI_CAI "
            "non è una lista."
        )

    seen_entity_ids = set()
    seen_entity_keys = set()

    for index, entity in enumerate(
        registry,
        start=1,
    ):
        errors = []

        if not isinstance(
            entity,
            dict,
        ):
            raise RuntimeError(
                "ENTE_CAI non-oggetto "
                f"alla posizione {index}."
            )

        entity_id = entity.get(
            "entity_id"
        )

        entity_key = entity.get(
            "entity_key"
        )

        nome_canonico = entity.get(
            "nome_canonico"
        )

        aliases = entity.get(
            "aliases"
        )

        institutional_ids = (
            entity.get(
                "institutional_ids"
            )
        )

        source_ids = entity.get(
            "source_ids"
        )

        source_roles = entity.get(
            "source_roles"
        )

        source_records = entity.get(
            "source_records"
        )

        if (
            not isinstance(
                entity_key,
                str,
            )
            or not entity_key
        ):
            errors.append(
                "entity_key mancante."
            )

        if (
            not isinstance(
                nome_canonico,
                str,
            )
            or not nome_canonico.strip()
        ):
            errors.append(
                "nome_canonico mancante."
            )

        if (
            not isinstance(
                aliases,
                list,
            )
            or not aliases
            or not all(
                isinstance(
                    alias,
                    str,
                )
                and alias.strip()
                for alias in aliases
            )
        ):
            errors.append(
                "aliases non valido."
            )

        if (
            isinstance(
                entity_key,
                str,
            )
            and entity_key
            and isinstance(
                nome_canonico,
                str,
            )
            and nome_canonico.strip()
        ):
            try:
                canonical_from_name = (
                    canonical_entity_key(
                        nome_canonico
                    )
                )

            except Exception as exc:
                errors.append(
                    "nome_canonico non "
                    f"normalizzabile: {exc}"
                )

            else:
                if (
                    canonical_from_name
                    != entity_key
                ):
                    errors.append(
                        "nome_canonico non "
                        "coerente con entity_key."
                    )

        if (
            isinstance(
                entity_key,
                str,
            )
            and entity_key
        ):
            expected_id = (
                ENTITY_ID_PREFIX
                + hashlib.sha256(
                    entity_key.encode(
                        "utf-8"
                    )
                ).hexdigest().upper()[:20]
            )

            if (
                entity_id
                != expected_id
            ):
                errors.append(
                    "entity_id non coerente "
                    "con entity_key."
                )

        else:
            expected_id = None

        if (
            not isinstance(
                entity_id,
                str,
            )
            or not entity_id.startswith(
                ENTITY_ID_PREFIX
            )
        ):
            errors.append(
                "entity_id non valido."
            )

        if (
            not isinstance(
                institutional_ids,
                dict,
            )
        ):
            errors.append(
                "institutional_ids "
                "non valido."
            )

        else:
            for field in (
                "uid",
                "id_ente",
            ):
                values = (
                    institutional_ids.get(
                        field
                    )
                )

                if (
                    not isinstance(
                        values,
                        list,
                    )
                    or not all(
                        isinstance(
                            value,
                            str,
                        )
                        and value.strip()
                        for value in values
                    )
                ):
                    errors.append(
                        "institutional_ids."
                        f"{field} non valido."
                    )

        if (
            not isinstance(
                source_ids,
                list,
            )
            or not source_ids
            or not all(
                isinstance(
                    source_id,
                    str,
                )
                and source_id.startswith(
                    "CAI-S-"
                )
                for source_id
                in source_ids
            )
        ):
            errors.append(
                "source_ids non valido."
            )

        if (
            valid_source_ids is not None
            and isinstance(
                source_ids,
                list,
            )
        ):
            missing_sources = sorted(
                set(
                    source_ids
                )
                - valid_source_ids
            )

            if missing_sources:
                errors.append(
                    "source_ids inesistenti: "
                    + ", ".join(
                        missing_sources
                    )
                )

        if (
            not isinstance(
                source_roles,
                list,
            )
            or not source_roles
            or not all(
                isinstance(
                    role,
                    str,
                )
                and role.strip()
                for role
                in source_roles
            )
        ):
            errors.append(
                "source_roles non valido."
            )

        if (
            not isinstance(
                source_records,
                list,
            )
            or not source_records
        ):
            errors.append(
                "source_records non valido."
            )

        else:
            record_source_ids = set()

            for record_index, record in enumerate(
                source_records,
                start=1,
            ):
                if not isinstance(
                    record,
                    dict,
                ):
                    errors.append(
                        "source_record "
                        f"{record_index} "
                        "non-oggetto."
                    )
                    continue

                record_source_id = (
                    record.get(
                        "source_id"
                    )
                )

                record_source_role = (
                    record.get(
                        "source_role"
                    )
                )

                record_name = (
                    record.get(
                        "nome_fonte"
                    )
                )

                if (
                    not isinstance(
                        record_source_id,
                        str,
                    )
                    or not record_source_id.startswith(
                        "CAI-S-"
                    )
                ):
                    errors.append(
                        "source_record "
                        f"{record_index}: "
                        "source_id non valido."
                    )

                else:
                    record_source_ids.add(
                        record_source_id
                    )

                if (
                    not isinstance(
                        record_source_role,
                        str,
                    )
                    or not record_source_role.strip()
                ):
                    errors.append(
                        "source_record "
                        f"{record_index}: "
                        "source_role non valido."
                    )

                if (
                    not isinstance(
                        record_name,
                        str,
                    )
                    or not record_name.strip()
                ):
                    errors.append(
                        "source_record "
                        f"{record_index}: "
                        "nome_fonte mancante."
                    )

                else:
                    try:
                        record_key = (
                            canonical_entity_key(
                                record_name
                            )
                        )

                    except Exception as exc:
                        errors.append(
                            "source_record "
                            f"{record_index}: "
                            f"nome non valido: {exc}"
                        )

                    else:
                        if (
                            isinstance(
                                entity_key,
                                str,
                            )
                            and entity_key
                            and record_key
                            != entity_key
                        ):
                            errors.append(
                                "source_record "
                                f"{record_index}: "
                                "nome appartiene "
                                "a un altro ente."
                            )

            if (
                isinstance(
                    source_ids,
                    list,
                )
                and set(
                    source_ids
                )
                != record_source_ids
            ):
                errors.append(
                    "source_ids non coerente "
                    "con source_records."
                )

        if (
            entity_id
            in seen_entity_ids
        ):
            errors.append(
                "entity_id duplicato."
            )

        if (
            entity_key
            in seen_entity_keys
        ):
            errors.append(
                "entity_key duplicata."
            )

        if errors:
            raise RuntimeError(
                "ENTE_CAI non valido "
                f"alla posizione {index}:\n- "
                + "\n- ".join(
                    errors
                )
            )

        seen_entity_ids.add(
            entity_id
        )

        seen_entity_keys.add(
            entity_key
        )

    return []


# ============================================================
# UTILITÀ
# ============================================================

def cai_entity_ids(
    registry: list[dict],
) -> set[str]:
    validate_cai_entity_registry(
        registry
    )

    return {
        entity[
            "entity_id"
        ]
        for entity
        in registry
    }