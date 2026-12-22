import re

from pipeline.cai_contract import (
    SOURCE_ROLE_ALBO_OPERATIVITA,
    SOURCE_ROLE_AUTORIZZAZIONI_NON_OPERATIVE,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_PARSER_VERSION = "1.0"


# ============================================================
# HEADER CAI RICONOSCIUTI
# ============================================================

HEADER_SEDE = (
    "SEDE LEGALE, ATTO COSTITUTIVO E LEGALE RAPPRESENTANTE"
)

HEADER_AMBITO_NAZIONALE = (
    "AMBITO NAZIONALE AUTORIZZATO"
)

HEADER_PAESI_ALBO = (
    "PAESI NEI QUALI L'ENTE RISULTA ESSERE ACCREDITATO O OPERATIVO"
)

HEADER_PAESI_AUTORIZZATI = (
    "PAESI ESTERI AUTORIZZATI"
)


# ============================================================
# UTILITÀ TESTO
# ============================================================

def normalize_space(
    value: str | None,
) -> str:
    return re.sub(
        r"\s+",
        " ",
        str(value or ""),
    ).strip()


def parse_markdown_row(
    line: str,
) -> list[str]:
    text = str(
        line or ""
    ).strip()

    if (
        not text.startswith("|")
        or not text.endswith("|")
    ):
        raise ValueError(
            "Riga markdown non valida."
        )

    return [
        cell.strip()
        for cell in text[1:-1].split("|")
    ]


def is_separator_row(
    cells: list[str],
) -> bool:
    if not cells:
        return False

    for cell in cells:
        value = cell.strip()

        if not re.fullmatch(
            r":?-{3,}:?",
            value,
        ):
            return False

    return True


# ============================================================
# CLASSIFICAZIONE TABELLA
# ============================================================

def classify_table(
    headers: list[str],
) -> tuple[str, int]:
    normalized = [
        normalize_space(
            header
        ).upper()
        for header in headers
    ]

    if HEADER_SEDE not in normalized:
        raise ValueError(
            "Tabella CAI senza header sede."
        )

    if HEADER_PAESI_ALBO in normalized:
        return (
            SOURCE_ROLE_ALBO_OPERATIVITA,
            normalized.index(
                HEADER_PAESI_ALBO
            ),
        )

    if HEADER_PAESI_AUTORIZZATI in normalized:
        return (
            SOURCE_ROLE_AUTORIZZAZIONI_NON_OPERATIVE,
            normalized.index(
                HEADER_PAESI_AUTORIZZATI
            ),
        )

    raise ValueError(
        "Tabella non riconosciuta come "
        "tabella ENTE/PAESE CAI."
    )


# ============================================================
# ESTRAZIONE TABELLA DA SEZIONE
# ============================================================

def extract_table_from_section(
    section: str,
) -> tuple[list[str], list[str]] | None:
    lines = section.splitlines()

    for index, line in enumerate(
        lines
    ):
        stripped = line.strip()

        if not stripped.startswith("|"):
            continue

        try:
            headers = parse_markdown_row(
                stripped
            )

        except ValueError:
            continue

        if (
            index + 2
            >= len(lines)
        ):
            continue

        separator_line = (
            lines[
                index + 1
            ].strip()
        )

        data_line = (
            lines[
                index + 2
            ].strip()
        )

        if (
            not separator_line.startswith("|")
            or not data_line.startswith("|")
        ):
            continue

        try:
            separator_cells = (
                parse_markdown_row(
                    separator_line
                )
            )

            data_cells = (
                parse_markdown_row(
                    data_line
                )
            )

        except ValueError:
            continue

        if not is_separator_row(
            separator_cells
        ):
            continue

        if (
            len(headers)
            != len(
                separator_cells
            )
            or len(headers)
            != len(
                data_cells
            )
        ):
            raise RuntimeError(
                "Tabella CAI con numero "
                "di colonne incoerente."
            )

        try:
            classify_table(
                headers
            )

        except ValueError:
            continue

        return (
            headers,
            data_cells,
        )

    return None


# ============================================================
# ESTRAZIONE BLOCCHI ENTE
# ============================================================

def extract_entity_blocks(
    source: dict,
) -> list[dict]:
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

    raw_content = source.get(
        "raw_content"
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

    if not isinstance(
        raw_content,
        str,
    ):
        raise RuntimeError(
            "raw_content CAI non valido."
        )

    headings = list(
        re.finditer(
            r"(?m)^###\s+(.+?)\s*$",
            raw_content,
        )
    )

    blocks = []

    for position, match in enumerate(
        headings
    ):
        ente_nome = normalize_space(
            match.group(1)
        )

        section_start = (
            match.end()
        )

        if (
            position + 1
            < len(headings)
        ):
            section_end = (
                headings[
                    position + 1
                ].start()
            )

        else:
            section_end = len(
                raw_content
            )

        section = raw_content[
            section_start:
            section_end
        ]

        parsed_table = (
            extract_table_from_section(
                section
            )
        )

        if parsed_table is None:
            continue

        headers, data_cells = (
            parsed_table
        )

        source_role, paesi_index = (
            classify_table(
                headers
            )
        )

        normalized_headers = [
            normalize_space(
                header
            ).upper()
            for header in headers
        ]

        sede_index = (
            normalized_headers.index(
                HEADER_SEDE
            )
        )

        ambito_nazionale_raw = None

        if (
            HEADER_AMBITO_NAZIONALE
            in normalized_headers
        ):
            ambito_index = (
                normalized_headers.index(
                    HEADER_AMBITO_NAZIONALE
                )
            )

            ambito_nazionale_raw = (
                data_cells[
                    ambito_index
                ].strip()
            )

        block = {
            "ente_nome":
                ente_nome,

            "source_id":
                source_id,

            "source_role":
                source_role,

            "sede_raw":
                data_cells[
                    sede_index
                ].strip(),

            "ambito_nazionale_raw":
                ambito_nazionale_raw,

            "paesi_raw":
                data_cells[
                    paesi_index
                ].strip(),

            "table_headers":
                headers,
        }

        validate_entity_block(
            block
        )

        blocks.append(
            block
        )

    return blocks


# ============================================================
# VALIDAZIONE BLOCCO
# ============================================================

def validate_entity_block(
    block: dict,
) -> list[str]:
    errors = []

    if not isinstance(
        block,
        dict,
    ):
        raise RuntimeError(
            "Blocco CAI non-oggetto."
        )

    ente_nome = block.get(
        "ente_nome"
    )

    source_id = block.get(
        "source_id"
    )

    source_role = block.get(
        "source_role"
    )

    sede_raw = block.get(
        "sede_raw"
    )

    paesi_raw = block.get(
        "paesi_raw"
    )

    table_headers = block.get(
        "table_headers"
    )

    if (
        not isinstance(
            ente_nome,
            str,
        )
        or not ente_nome.strip()
    ):
        errors.append(
            "ente_nome mancante."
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
        errors.append(
            "source_id non valido."
        )

    if source_role not in {
        SOURCE_ROLE_ALBO_OPERATIVITA,
        SOURCE_ROLE_AUTORIZZAZIONI_NON_OPERATIVE,
    }:
        errors.append(
            "source_role non valido."
        )

    if not isinstance(
        sede_raw,
        str,
    ):
        errors.append(
            "sede_raw non valido."
        )

    if not isinstance(
        paesi_raw,
        str,
    ):
        errors.append(
            "paesi_raw non valido."
        )

    if (
        not isinstance(
            table_headers,
            list,
        )
        or not table_headers
    ):
        errors.append(
            "table_headers non valido."
        )

    if errors:
        raise RuntimeError(
            "Blocco CAI non valido:\n- "
            + "\n- ".join(
                errors
            )
        )

    return []


# ============================================================
# ESTRAZIONE GLOBALE
# ============================================================

def extract_all_entity_blocks(
    sources: list[dict],
) -> list[dict]:
    if not isinstance(
        sources,
        list,
    ):
        raise RuntimeError(
            "sources CAI non è una lista."
        )

    blocks = []

    for source in sources:
        blocks.extend(
            extract_entity_blocks(
                source
            )
        )

    validate_entity_blocks(
        blocks
    )

    return blocks


# ============================================================
# VALIDAZIONE COLLEZIONE
# ============================================================

def validate_entity_blocks(
    blocks: list[dict],
) -> list[str]:
    if not isinstance(
        blocks,
        list,
    ):
        raise RuntimeError(
            "blocks CAI non è una lista."
        )

    seen = set()

    for index, block in enumerate(
        blocks,
        start=1,
    ):
        validate_entity_block(
            block
        )

        key = (
            block.get(
                "source_id"
            ),

            normalize_space(
                block.get(
                    "ente_nome"
                )
            ).casefold(),

            block.get(
                "source_role"
            ),
        )

        if key in seen:
            raise RuntimeError(
                "Blocco CAI duplicato "
                f"alla posizione {index}: "
                f"{key!r}"
            )

        seen.add(
            key
        )

    return []