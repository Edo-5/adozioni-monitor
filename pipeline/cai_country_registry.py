from collections import defaultdict

from pipeline.cai_country_lexicon import (
    build_country_lexicon,
    stable_cai_country_id,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_COUNTRY_REGISTRY_VERSION = "1.0"
CAI_COUNTRY_ID_VERSION = "1.0"


# ============================================================
# COSTRUZIONE REGISTRY
# ============================================================

def build_cai_country_registry(
    relations: list[dict],
    lexicon: dict | None = None,
) -> list[dict]:
    if not isinstance(
        relations,
        list,
    ):
        raise RuntimeError(
            "relations non è una lista."
        )

    if lexicon is None:
        lexicon = build_country_lexicon()

    by_code = lexicon.get(
        "by_code"
    )

    if not isinstance(
        by_code,
        dict,
    ):
        raise RuntimeError(
            "Lessico privo di by_code."
        )

    grouped = defaultdict(
        list
    )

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

        country_code = str(
            relation.get(
                "country_code"
            )
            or ""
        ).strip().upper()

        country_id = str(
            relation.get(
                "country_id"
            )
            or ""
        ).strip()

        if (
            len(country_code) != 2
            or not country_code.isalpha()
        ):
            raise RuntimeError(
                f"Relazione {index}: "
                "country_code non valido."
            )

        if country_code not in by_code:
            raise RuntimeError(
                f"Relazione {index}: "
                f"country_code {country_code} "
                "non presente nel lessico."
            )

        expected_country_id = (
            stable_cai_country_id(
                country_code
            )
        )

        if country_id != expected_country_id:
            raise RuntimeError(
                f"Relazione {index}: "
                "country_id incoerente."
            )

        grouped[
            country_code
        ].append(
            relation
        )

    registry = []

    for country_code in sorted(
        grouped
    ):
        country_relations = (
            grouped[
                country_code
            ]
        )

        lexicon_country = (
            by_code[
                country_code
            ]
        )

        country_id = (
            stable_cai_country_id(
                country_code
            )
        )

        nomi_fonte = sorted({
            str(
                relation.get(
                    "nome_paese_fonte"
                )
                or ""
            ).strip()
            for relation
            in country_relations
            if str(
                relation.get(
                    "nome_paese_fonte"
                )
                or ""
            ).strip()
        })

        continenti = sorted({
            str(
                relation.get(
                    "continente"
                )
                or ""
            ).strip().upper()
            for relation
            in country_relations
            if str(
                relation.get(
                    "continente"
                )
                or ""
            ).strip()
        })

        source_ids = sorted({
            str(
                relation.get(
                    "source_id"
                )
                or ""
            ).strip()
            for relation
            in country_relations
            if str(
                relation.get(
                    "source_id"
                )
                or ""
            ).strip()
        })

        relation_ids = sorted({
            str(
                relation.get(
                    "relation_id"
                )
                or ""
            ).strip()
            for relation
            in country_relations
            if str(
                relation.get(
                    "relation_id"
                )
                or ""
            ).strip()
        })

        country = {
            "country_id":
                country_id,

            "country_code":
                country_code,

            "nome_canonico":
                lexicon_country[
                    "nome_canonico"
                ],

            "nomi_fonte":
                nomi_fonte,

            "continenti":
                continenti,

            "source_ids":
                source_ids,

            "relation_ids":
                relation_ids,
        }

        registry.append(
            country
        )

    validate_cai_country_registry(
        registry,
        lexicon=lexicon,
    )

    return registry


# ============================================================
# VALIDAZIONE
# ============================================================

def validate_cai_country_registry(
    registry: list[dict],
    *,
    lexicon: dict | None = None,
    valid_source_ids: set[str] | None = None,
    valid_relation_ids: set[str] | None = None,
) -> list[str]:
    if not isinstance(
        registry,
        list,
    ):
        raise RuntimeError(
            "Registry PAESI_CAI "
            "non è una lista."
        )

    if lexicon is None:
        lexicon = build_country_lexicon()

    by_code = lexicon.get(
        "by_code"
    )

    if not isinstance(
        by_code,
        dict,
    ):
        raise RuntimeError(
            "Lessico privo di by_code."
        )

    seen_country_ids = set()
    seen_country_codes = set()

    for index, country in enumerate(
        registry,
        start=1,
    ):
        errors = []

        if not isinstance(
            country,
            dict,
        ):
            raise RuntimeError(
                f"PAESE_CAI {index} "
                "non-oggetto."
            )

        country_id = country.get(
            "country_id"
        )

        country_code = country.get(
            "country_code"
        )

        nome_canonico = country.get(
            "nome_canonico"
        )

        nomi_fonte = country.get(
            "nomi_fonte"
        )

        continenti = country.get(
            "continenti"
        )

        source_ids = country.get(
            "source_ids"
        )

        relation_ids = country.get(
            "relation_ids"
        )

        if (
            not isinstance(
                country_code,
                str,
            )
            or len(country_code) != 2
            or not country_code.isalpha()
            or country_code
            != country_code.upper()
        ):
            errors.append(
                "country_code non valido."
            )

        if (
            isinstance(
                country_code,
                str,
            )
            and country_code in by_code
        ):
            expected_country_id = (
                stable_cai_country_id(
                    country_code
                )
            )

            if (
                country_id
                != expected_country_id
            ):
                errors.append(
                    "country_id incoerente."
                )

            expected_name = (
                by_code[
                    country_code
                ][
                    "nome_canonico"
                ]
            )

            if (
                nome_canonico
                != expected_name
            ):
                errors.append(
                    "nome_canonico "
                    "non coerente con lessico."
                )

        else:
            errors.append(
                "country_code non presente "
                "nel lessico."
            )

        if (
            not isinstance(
                country_id,
                str,
            )
            or not country_id.startswith(
                "CAI-P-"
            )
        ):
            errors.append(
                "country_id non valido."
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
                nomi_fonte,
                list,
            )
            or not nomi_fonte
            or not all(
                isinstance(
                    value,
                    str,
                )
                and value.strip()
                for value
                in nomi_fonte
            )
        ):
            errors.append(
                "nomi_fonte non valido."
            )

        if (
            not isinstance(
                continenti,
                list,
            )
            or not continenti
            or not all(
                isinstance(
                    value,
                    str,
                )
                and value.strip()
                for value
                in continenti
            )
        ):
            errors.append(
                "continenti non valido."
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
            missing = sorted(
                set(source_ids)
                - valid_source_ids
            )

            if missing:
                errors.append(
                    "source_ids inesistenti: "
                    + ", ".join(
                        missing
                    )
                )

        if (
            not isinstance(
                relation_ids,
                list,
            )
            or not relation_ids
            or not all(
                isinstance(
                    relation_id,
                    str,
                )
                and relation_id.startswith(
                    "CAI-R-"
                )
                for relation_id
                in relation_ids
            )
        ):
            errors.append(
                "relation_ids non valido."
            )

        if (
            valid_relation_ids is not None
            and isinstance(
                relation_ids,
                list,
            )
        ):
            missing = sorted(
                set(relation_ids)
                - valid_relation_ids
            )

            if missing:
                errors.append(
                    "relation_ids inesistenti: "
                    + ", ".join(
                        missing
                    )
                )

        if (
            country_id
            in seen_country_ids
        ):
            errors.append(
                "country_id duplicato."
            )

        if (
            country_code
            in seen_country_codes
        ):
            errors.append(
                "country_code duplicato."
            )

        if errors:
            raise RuntimeError(
                "PAESE_CAI non valido "
                f"alla posizione {index}:\n- "
                + "\n- ".join(
                    errors
                )
            )

        seen_country_ids.add(
            country_id
        )

        seen_country_codes.add(
            country_code
        )

    return []


# ============================================================
# UTILITÀ
# ============================================================

def cai_country_ids(
    registry: list[dict],
) -> set[str]:
    validate_cai_country_registry(
        registry
    )

    return {
        country[
            "country_id"
        ]
        for country
        in registry
    }