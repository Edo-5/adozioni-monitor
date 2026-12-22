import re
from datetime import date

import fitz

from pipeline.cai_statistics_fetch import (
    DIMENSION_ENTE,
    DIMENSION_PAESE,
    normalize_text,
    validate_fetched_statistics,
)


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_STATISTICS_PARSER_VERSION = "1.2"

METRIC_PENDING = "PROCEDURE_PENDENTI"
METRIC_ADOPTIONS = "ADOZIONI"

EXPECTED_COLUMN_COUNT = 7

SUBTOTAL_MATCH = "MATCH"
SUBTOTAL_MISMATCH = "MISMATCH"


# ============================================================
# NORMALIZZAZIONE
# ============================================================

def normalize_cell(value) -> str:
    if value is None:
        return ""

    return normalize_text(
        str(value)
    )


def normalize_header_text(value) -> str:
    text = normalize_cell(
        value
    ).casefold()

    return re.sub(
        r"\s+",
        " ",
        text,
    ).strip()


# ============================================================
# DATE
# ============================================================

def build_date(
    year: int,
    month: int,
    day: int,
) -> str:
    return date(
        year,
        month,
        day,
    ).isoformat()


def expand_short_year(
    value: int,
    reference_year: int,
) -> int:
    if value >= 100:
        return value

    century = (
        reference_year
        // 100
    ) * 100

    candidate = (
        century
        + value
    )

    if candidate > (
        reference_year
        + 20
    ):
        candidate -= 100

    return candidate


# ============================================================
# HEADER METRICHE
# ============================================================

def parse_pending_header(
    text: str,
    *,
    reference_year: int,
) -> dict:
    normalized = normalize_header_text(
        text
    )

    match = re.search(
        r"\bal\s+"
        r"(\d{1,2})\."
        r"(\d{1,2})\."
        r"(\d{2,4})\b",
        normalized,
    )

    if match is None:
        raise RuntimeError(
            "Data procedure pendenti "
            f"non riconosciuta: {text!r}"
        )

    day = int(
        match.group(1)
    )

    month = int(
        match.group(2)
    )

    raw_year = int(
        match.group(3)
    )

    year = expand_short_year(
        raw_year,
        reference_year,
    )

    as_of = build_date(
        year,
        month,
        day,
    )

    return {
        "metric_id":
            "procedure_pendenti_"
            + as_of,

        "kind":
            METRIC_PENDING,

        "as_of":
            as_of,

        "period_start":
            None,

        "period_end":
            None,

        "label":
            normalize_cell(
                text
            ),
    }


def parse_adoptions_header(
    text: str,
) -> dict:
    normalized = normalize_header_text(
        text
    )

    year_match = re.search(
        r"\badozioni\s+(20\d{2})\b",
        normalized,
    )

    if year_match is None:
        raise RuntimeError(
            "Anno adozioni non riconosciuto: "
            f"{text!r}"
        )

    year = int(
        year_match.group(1)
    )

    range_match = re.search(
        r"\bdal\s+"
        r"(\d{1,2})\."
        r"(\d{1,2})"
        r"\s+al\s+"
        r"(\d{1,2})\."
        r"(\d{1,2})\b",
        normalized,
    )

    if range_match is None:
        raise RuntimeError(
            "Intervallo adozioni "
            f"non riconosciuto: {text!r}"
        )

    start_day = int(
        range_match.group(1)
    )

    start_month = int(
        range_match.group(2)
    )

    end_day = int(
        range_match.group(3)
    )

    end_month = int(
        range_match.group(4)
    )

    period_start = build_date(
        year,
        start_month,
        start_day,
    )

    period_end = build_date(
        year,
        end_month,
        end_day,
    )

    return {
        "metric_id":
            "adozioni_"
            + period_start
            + "_"
            + period_end,

        "kind":
            METRIC_ADOPTIONS,

        "as_of":
            None,

        "period_start":
            period_start,

        "period_end":
            period_end,

        "label":
            normalize_cell(
                text
            ),
    }


def parse_metric_header(
    text: str,
    *,
    reference_year: int,
) -> dict:
    normalized = normalize_header_text(
        text
    )

    if (
        "procedure" in normalized
        and "pendenti" in normalized
    ):
        return parse_pending_header(
            text,
            reference_year=reference_year,
        )

    if "adozioni" in normalized:
        return parse_adoptions_header(
            text
        )

    raise RuntimeError(
        "Header metrica statistica "
        f"non riconosciuto: {text!r}"
    )


# ============================================================
# HEADER TABELLA
# ============================================================

def expected_dimension_headers(
    dimension: str,
) -> tuple[str, str]:
    if dimension == DIMENSION_PAESE:
        return (
            "paese",
            "ente",
        )

    if dimension == DIMENSION_ENTE:
        return (
            "ente",
            "paese",
        )

    raise RuntimeError(
        "Dimensione statistica "
        f"non gestita: {dimension!r}"
    )


def is_header_row(
    row: list,
    dimension: str,
) -> bool:
    if len(row) < 2:
        return False

    first = normalize_header_text(
        row[0]
    )

    second = normalize_header_text(
        row[1]
    )

    (
        expected_first,
        expected_second,
    ) = expected_dimension_headers(
        dimension
    )

    return (
        first == expected_first
        and second == expected_second
    )


def parse_header_row(
    row: list,
    *,
    dimension: str,
    reference_year: int,
) -> list[dict]:
    if (
        len(row)
        != EXPECTED_COLUMN_COUNT
    ):
        raise RuntimeError(
            "Header statistico con numero "
            f"colonne inatteso: {len(row)}"
        )

    if not is_header_row(
        row,
        dimension,
    ):
        raise RuntimeError(
            "Riga non riconosciuta come "
            "header statistico."
        )

    metrics = []

    for column_index in range(
        2,
        EXPECTED_COLUMN_COUNT,
    ):
        descriptor = parse_metric_header(
            row[column_index],
            reference_year=reference_year,
        )

        descriptor[
            "column_index"
        ] = column_index

        metrics.append(
            descriptor
        )

    metric_ids = set()

    for metric in metrics:
        metric_id = metric[
            "metric_id"
        ]

        if metric_id in metric_ids:
            raise RuntimeError(
                "Metrica duplicata "
                f"nell'header: {metric_id}"
            )

        metric_ids.add(
            metric_id
        )

    return metrics


# ============================================================
# VALORI NUMERICI
# ============================================================

def parse_numeric_cell(
    value,
) -> tuple[int, str]:
    raw = normalize_cell(
        value
    )

    if raw in {
        "",
        "-",
        "–",
        "—",
    }:
        return (
            0,
            raw,
        )

    if not re.fullmatch(
        r"\d+",
        raw,
    ):
        raise RuntimeError(
            "Valore statistico "
            f"non numerico: {raw!r}"
        )

    return (
        int(raw),
        raw,
    )


def parse_metric_values(
    row: list,
    metric_columns: list[dict],
) -> tuple[dict, dict]:
    values = {}
    raw_values = {}

    for metric in metric_columns:
        column_index = metric[
            "column_index"
        ]

        metric_id = metric[
            "metric_id"
        ]

        (
            value,
            raw,
        ) = parse_numeric_cell(
            row[column_index]
        )

        values[
            metric_id
        ] = value

        raw_values[
            metric_id
        ] = raw

    return (
        values,
        raw_values,
    )


# ============================================================
# CLASSIFICAZIONE RIGHE
# ============================================================

def is_blank_row(
    row: list,
) -> bool:
    for value in row:
        if normalize_cell(
            value
        ):
            return False

    return True


def is_title_row(
    row: list,
) -> bool:
    if not row:
        return False

    parts = []

    for value in row:
        normalized = normalize_cell(
            value
        )

        if normalized:
            parts.append(
                normalize_header_text(
                    normalized
                )
            )

    text = " ".join(
        parts
    )

    return (
        "statistiche adozioni suddivise"
        in text
    )


def has_metric_content(
    row: list,
) -> bool:
    if (
        len(row)
        < EXPECTED_COLUMN_COUNT
    ):
        return False

    for column_index in range(
        2,
        EXPECTED_COLUMN_COUNT,
    ):
        if normalize_cell(
            row[column_index]
        ):
            return True

    return False


def is_subtotal_row(
    row: list,
) -> bool:
    if (
        len(row)
        != EXPECTED_COLUMN_COUNT
    ):
        return False

    primary = normalize_cell(
        row[0]
    )

    secondary = normalize_cell(
        row[1]
    )

    return (
        not primary
        and not secondary
        and has_metric_content(
            row
        )
    )


# ============================================================
# PRIMARY NEL BUFFER
# ============================================================

def primary_names_in_group(
    group_rows: list[dict],
) -> list[str]:
    result = []

    for row in group_rows:
        value = normalize_cell(
            row.get(
                "primary_name_raw"
            )
        )

        if (
            value
            and value not in result
        ):
            result.append(
                value
            )

    return result


# ============================================================
# DIFFERENZE SUBTOTAL
# ============================================================

def build_subtotal_differences(
    detail_values: dict,
    subtotal_values: dict,
) -> dict:
    if (
        set(detail_values)
        != set(subtotal_values)
    ):
        raise RuntimeError(
            "Metriche detail/subtotal "
            "non coincidenti."
        )

    differences = {}

    for metric_id in detail_values:
        detail_value = detail_values[
            metric_id
        ]

        subtotal_value = subtotal_values[
            metric_id
        ]

        if (
            detail_value
            == subtotal_value
        ):
            continue

        differences[
            metric_id
        ] = {
            "detail":
                detail_value,

            "subtotal":
                subtotal_value,

            "delta":
                detail_value
                - subtotal_value,
        }

    return differences


# ============================================================
# PARSER PDF
# ============================================================

def parse_statistics_pdf(
    source: dict,
    *,
    dimension: str,
) -> dict:
    pdf_bytes = source.get(
        "pdf_bytes"
    )

    if (
        not isinstance(
            pdf_bytes,
            bytes,
        )
        or not pdf_bytes.startswith(
            b"%PDF"
        )
    ):
        raise RuntimeError(
            "PDF statistico non valido."
        )

    reference_year = source.get(
        "year"
    )

    if (
        not isinstance(
            reference_year,
            int,
        )
        or isinstance(
            reference_year,
            bool,
        )
    ):
        raise RuntimeError(
            "Anno di riferimento "
            "statistiche non valido."
        )

    document = fitz.open(
        stream=pdf_bytes,
        filetype="pdf",
    )

    page_count = (
        document.page_count
    )

    metric_columns = None
    header_count = 0
    table_count = 0

    records = []
    subtotals = []
    subtotal_mismatches = []

    group_rows = []

    ignored_short_rows = 0

    # ========================================================
    # FINALIZZAZIONE GRUPPO
    # ========================================================

    def finalize_group(
        *,
        subtotal_row: dict | None = None,
        reason: str,
    ) -> None:
        nonlocal group_rows

        if not group_rows:
            if subtotal_row is not None:
                raise RuntimeError(
                    "Subtotal senza righe "
                    "di dettaglio."
                )

            return

        primary_names = (
            primary_names_in_group(
                group_rows
            )
        )

        if not primary_names:
            raise RuntimeError(
                "Gruppo statistico senza "
                "nome principale. "
                f"Prima riga: "
                f"{group_rows[0]['location']}"
            )

        if len(
            primary_names
        ) != 1:
            raise RuntimeError(
                "Gruppo statistico con "
                "più nomi principali: "
                f"{primary_names} | "
                f"prima riga "
                f"{group_rows[0]['location']}"
            )

        group_primary = (
            primary_names[0]
        )

        group_values = {}

        for metric in metric_columns:
            metric_id = metric[
                "metric_id"
            ]

            group_values[
                metric_id
            ] = 0

        for buffered in group_rows:
            for (
                metric_id,
                value,
            ) in buffered[
                "values"
            ].items():
                group_values[
                    metric_id
                ] += value

        # ====================================================
        # SUBTOTAL
        #
        # Un mismatch non viene corretto né ignorato.
        # È preservato come anomalia esplicita della fonte.
        # ====================================================

        if subtotal_row is not None:
            subtotal_values = (
                subtotal_row[
                    "values"
                ]
            )

            differences = (
                build_subtotal_differences(
                    group_values,
                    subtotal_values,
                )
            )

            if differences:
                validation = (
                    SUBTOTAL_MISMATCH
                )

            else:
                validation = (
                    SUBTOTAL_MATCH
                )

            subtotal_record = {
                "primary_name_raw":
                    group_primary,

                "detail_values":
                    dict(
                        group_values
                    ),

                "subtotal_values":
                    dict(
                        subtotal_values
                    ),

                "raw_values":
                    subtotal_row[
                        "raw_values"
                    ],

                "differences":
                    differences,

                "detail_count":
                    len(
                        group_rows
                    ),

                "location":
                    subtotal_row[
                        "location"
                    ],

                "validation":
                    validation,
            }

            subtotals.append(
                subtotal_record
            )

            if (
                validation
                == SUBTOTAL_MISMATCH
            ):
                subtotal_mismatches.append(
                    dict(
                        subtotal_record
                    )
                )

        # ====================================================
        # RECORD DETTAGLIO
        # ====================================================

        for buffered in group_rows:
            records.append({
                "primary_name_raw":
                    group_primary,

                "secondary_name_raw":
                    buffered[
                        "secondary_name_raw"
                    ],

                "values":
                    buffered[
                        "values"
                    ],

                "raw_values":
                    buffered[
                        "raw_values"
                    ],

                "location":
                    buffered[
                        "location"
                    ],

                "group_end_reason":
                    reason,
            })

        group_rows = []

    # ========================================================
    # LETTURA TABELLE
    # ========================================================

    try:
        for page_index in range(
            document.page_count
        ):
            page = document[
                page_index
            ]

            tables_result = (
                page.find_tables()
            )

            for (
                table_index,
                table,
            ) in enumerate(
                tables_result.tables,
                start=1,
            ):
                table_count += 1

                extracted = (
                    table.extract()
                )

                if not isinstance(
                    extracted,
                    list,
                ):
                    raise RuntimeError(
                        "Tabella PDF non "
                        "estraibile."
                    )

                if group_rows:
                    finalize_group(
                        subtotal_row=None,
                        reason="TABLE_BOUNDARY",
                    )

                for (
                    row_index,
                    raw_row,
                ) in enumerate(
                    extracted,
                    start=1,
                ):
                    if not isinstance(
                        raw_row,
                        list,
                    ):
                        raise RuntimeError(
                            "Riga tabella "
                            "non-lista."
                        )

                    location = {
                        "page":
                            page_index + 1,

                        "table":
                            table_index,

                        "row":
                            row_index,
                    }

                    # ==========================================
                    # TABELLE BREVI
                    # ==========================================

                    if (
                        len(raw_row)
                        < EXPECTED_COLUMN_COUNT
                    ):
                        ignored_short_rows += 1
                        continue

                    if (
                        len(raw_row)
                        > EXPECTED_COLUMN_COUNT
                    ):
                        raise RuntimeError(
                            "Riga statistica con "
                            "più di 7 colonne: "
                            f"{location}"
                        )

                    row = [
                        normalize_cell(
                            value
                        )
                        for value
                        in raw_row
                    ]

                    # ==========================================
                    # HEADER
                    # ==========================================

                    if is_header_row(
                        row,
                        dimension,
                    ):
                        if group_rows:
                            finalize_group(
                                subtotal_row=None,
                                reason="HEADER_BOUNDARY",
                            )

                        parsed_header = (
                            parse_header_row(
                                row,
                                dimension=dimension,
                                reference_year=(
                                    reference_year
                                ),
                            )
                        )

                        header_count += 1

                        if metric_columns is None:
                            metric_columns = (
                                parsed_header
                            )

                        elif (
                            metric_columns
                            != parsed_header
                        ):
                            raise RuntimeError(
                                "Header metriche "
                                "non coerente tra "
                                "le pagine."
                            )

                        continue

                    # ==========================================
                    # TITLE
                    # ==========================================

                    if is_title_row(
                        row
                    ):
                        continue

                    # ==========================================
                    # RIGA VUOTA
                    # ==========================================

                    if is_blank_row(
                        row
                    ):
                        if group_rows:
                            finalize_group(
                                subtotal_row=None,
                                reason="BLANK_ROW",
                            )

                        continue

                    if metric_columns is None:
                        raise RuntimeError(
                            "Dati statistici "
                            "incontrati prima "
                            "dell'header."
                        )

                    # ==========================================
                    # SUBTOTAL
                    # ==========================================

                    if is_subtotal_row(
                        row
                    ):
                        (
                            values,
                            raw_values,
                        ) = parse_metric_values(
                            row,
                            metric_columns,
                        )

                        finalize_group(
                            subtotal_row={
                                "values":
                                    values,

                                "raw_values":
                                    raw_values,

                                "location":
                                    location,
                            },
                            reason="SUBTOTAL",
                        )

                        continue

                    primary = normalize_cell(
                        row[0]
                    )

                    secondary = normalize_cell(
                        row[1]
                    )

                    # ==========================================
                    # RIGA NON DETTAGLIO
                    # ==========================================

                    if not secondary:
                        if has_metric_content(
                            row
                        ):
                            raise RuntimeError(
                                "Riga numerica senza "
                                "seconda dimensione: "
                                f"{location} | {row}"
                            )

                        continue

                    # ==========================================
                    # NUOVO PRIMARY
                    # ==========================================

                    if primary:
                        existing_primary_names = (
                            primary_names_in_group(
                                group_rows
                            )
                        )

                        if (
                            existing_primary_names
                            and primary
                            not in existing_primary_names
                        ):
                            finalize_group(
                                subtotal_row=None,
                                reason="NEW_PRIMARY",
                            )

                    # ==========================================
                    # DETTAGLIO
                    # ==========================================

                    (
                        values,
                        raw_values,
                    ) = parse_metric_values(
                        row,
                        metric_columns,
                    )

                    group_rows.append({
                        "primary_name_raw":
                            primary,

                        "secondary_name_raw":
                            secondary,

                        "values":
                            values,

                        "raw_values":
                            raw_values,

                        "location":
                            location,
                    })

                # ==============================================
                # FINE TABELLA
                # ==============================================

                if group_rows:
                    finalize_group(
                        subtotal_row=None,
                        reason="TABLE_END",
                    )

        if group_rows:
            finalize_group(
                subtotal_row=None,
                reason="END_DOCUMENT",
            )

    finally:
        document.close()

    # ========================================================
    # OUTPUT
    # ========================================================

    result = {
        "parser_version":
            CAI_STATISTICS_PARSER_VERSION,

        "dimension":
            dimension,

        "pdf_sha256":
            source[
                "pdf_sha256"
            ],

        "page_count":
            page_count,

        "table_count":
            table_count,

        "header_count":
            header_count,

        "metric_columns":
            metric_columns,

        "records":
            records,

        "subtotals":
            subtotals,

        "subtotal_mismatches":
            subtotal_mismatches,

        "ignored_short_rows":
            ignored_short_rows,
    }

    validate_parsed_statistics_dimension(
        result
    )

    return result


# ============================================================
# VALIDAZIONE DIMENSIONE
# ============================================================

def validate_parsed_statistics_dimension(
    data: dict,
) -> list[str]:
    if not isinstance(
        data,
        dict,
    ):
        raise RuntimeError(
            "Statistiche parsate "
            "non-oggetto."
        )

    if (
        data.get(
            "parser_version"
        )
        != CAI_STATISTICS_PARSER_VERSION
    ):
        raise RuntimeError(
            "Versione parser "
            "statistiche non valida."
        )

    if data.get(
        "dimension"
    ) not in {
        DIMENSION_PAESE,
        DIMENSION_ENTE,
    }:
        raise RuntimeError(
            "Dimensione statistiche "
            "parsate non valida."
        )

    page_count = data.get(
        "page_count"
    )

    if (
        not isinstance(
            page_count,
            int,
        )
        or isinstance(
            page_count,
            bool,
        )
        or page_count < 1
    ):
        raise RuntimeError(
            "page_count non valido."
        )

    table_count = data.get(
        "table_count"
    )

    if (
        not isinstance(
            table_count,
            int,
        )
        or isinstance(
            table_count,
            bool,
        )
        or table_count < 1
    ):
        raise RuntimeError(
            "table_count non valido."
        )

    header_count = data.get(
        "header_count"
    )

    if (
        not isinstance(
            header_count,
            int,
        )
        or isinstance(
            header_count,
            bool,
        )
        or header_count < 1
    ):
        raise RuntimeError(
            "Nessun header statistico "
            "riconosciuto."
        )

    metric_columns = data.get(
        "metric_columns"
    )

    if (
        not isinstance(
            metric_columns,
            list,
        )
        or len(
            metric_columns
        )
        != 5
    ):
        raise RuntimeError(
            "Metriche statistiche "
            "inattese."
        )

    metric_ids = []

    for metric in metric_columns:
        if not isinstance(
            metric,
            dict,
        ):
            raise RuntimeError(
                "Descrittore metrica "
                "non valido."
            )

        metric_id = metric.get(
            "metric_id"
        )

        if (
            not isinstance(
                metric_id,
                str,
            )
            or not metric_id
        ):
            raise RuntimeError(
                "metric_id mancante."
            )

        metric_ids.append(
            metric_id
        )

    if (
        len(set(metric_ids))
        != len(metric_ids)
    ):
        raise RuntimeError(
            "metric_id duplicati."
        )

    # ========================================================
    # RECORD
    # ========================================================

    records = data.get(
        "records"
    )

    if (
        not isinstance(
            records,
            list,
        )
        or not records
    ):
        raise RuntimeError(
            "Nessun record statistico "
            "estratto."
        )

    seen_locations = set()

    for (
        index,
        record,
    ) in enumerate(
        records,
        start=1,
    ):
        if not isinstance(
            record,
            dict,
        ):
            raise RuntimeError(
                f"Record statistico "
                f"{index} non-oggetto."
            )

        primary = record.get(
            "primary_name_raw"
        )

        secondary = record.get(
            "secondary_name_raw"
        )

        if (
            not isinstance(
                primary,
                str,
            )
            or not primary
        ):
            raise RuntimeError(
                f"Record {index}: "
                "primary_name_raw mancante."
            )

        if (
            not isinstance(
                secondary,
                str,
            )
            or not secondary
        ):
            raise RuntimeError(
                f"Record {index}: "
                "secondary_name_raw mancante."
            )

        values = record.get(
            "values"
        )

        raw_values = record.get(
            "raw_values"
        )

        if (
            not isinstance(
                values,
                dict,
            )
            or set(values)
            != set(metric_ids)
        ):
            raise RuntimeError(
                f"Record {index}: "
                "values incoerente."
            )

        if (
            not isinstance(
                raw_values,
                dict,
            )
            or set(raw_values)
            != set(metric_ids)
        ):
            raise RuntimeError(
                f"Record {index}: "
                "raw_values incoerente."
            )

        for (
            metric_id,
            value,
        ) in values.items():
            if (
                not isinstance(
                    value,
                    int,
                )
                or isinstance(
                    value,
                    bool,
                )
                or value < 0
            ):
                raise RuntimeError(
                    f"Record {index}: "
                    "valore non valido "
                    f"{metric_id}={value!r}"
                )

        location = record.get(
            "location"
        )

        if not isinstance(
            location,
            dict,
        ):
            raise RuntimeError(
                f"Record {index}: "
                "location mancante."
            )

        location_key = (
            location.get(
                "page"
            ),
            location.get(
                "table"
            ),
            location.get(
                "row"
            ),
        )

        if (
            location_key
            in seen_locations
        ):
            raise RuntimeError(
                "Location statistica "
                f"duplicata: {location_key}"
            )

        seen_locations.add(
            location_key
        )

    # ========================================================
    # SUBTOTAL
    # ========================================================

    subtotals = data.get(
        "subtotals"
    )

    if not isinstance(
        subtotals,
        list,
    ):
        raise RuntimeError(
            "subtotals non-lista."
        )

    calculated_mismatches = []

    for (
        index,
        subtotal,
    ) in enumerate(
        subtotals,
        start=1,
    ):
        if not isinstance(
            subtotal,
            dict,
        ):
            raise RuntimeError(
                "Subtotal non-oggetto."
            )

        validation = subtotal.get(
            "validation"
        )

        if validation not in {
            SUBTOTAL_MATCH,
            SUBTOTAL_MISMATCH,
        }:
            raise RuntimeError(
                "Stato subtotal non valido."
            )

        detail_count = subtotal.get(
            "detail_count"
        )

        if (
            not isinstance(
                detail_count,
                int,
            )
            or isinstance(
                detail_count,
                bool,
            )
            or detail_count < 1
        ):
            raise RuntimeError(
                "detail_count subtotal "
                "non valido."
            )

        detail_values = subtotal.get(
            "detail_values"
        )

        subtotal_values = subtotal.get(
            "subtotal_values"
        )

        differences = subtotal.get(
            "differences"
        )

        if (
            not isinstance(
                detail_values,
                dict,
            )
            or set(detail_values)
            != set(metric_ids)
        ):
            raise RuntimeError(
                f"Subtotal {index}: "
                "detail_values incoerente."
            )

        if (
            not isinstance(
                subtotal_values,
                dict,
            )
            or set(subtotal_values)
            != set(metric_ids)
        ):
            raise RuntimeError(
                f"Subtotal {index}: "
                "subtotal_values incoerente."
            )

        if not isinstance(
            differences,
            dict,
        ):
            raise RuntimeError(
                f"Subtotal {index}: "
                "differences non-oggetto."
            )

        expected_differences = (
            build_subtotal_differences(
                detail_values,
                subtotal_values,
            )
        )

        if (
            differences
            != expected_differences
        ):
            raise RuntimeError(
                f"Subtotal {index}: "
                "differences incoerenti."
            )

        if expected_differences:
            if (
                validation
                != SUBTOTAL_MISMATCH
            ):
                raise RuntimeError(
                    f"Subtotal {index}: "
                    "mismatch non marcato."
                )

            calculated_mismatches.append(
                subtotal
            )

        else:
            if (
                validation
                != SUBTOTAL_MATCH
            ):
                raise RuntimeError(
                    f"Subtotal {index}: "
                    "MATCH atteso."
                )

    # ========================================================
    # LISTA MISMATCH
    # ========================================================

    subtotal_mismatches = data.get(
        "subtotal_mismatches"
    )

    if not isinstance(
        subtotal_mismatches,
        list,
    ):
        raise RuntimeError(
            "subtotal_mismatches "
            "non-lista."
        )

    if (
        subtotal_mismatches
        != calculated_mismatches
    ):
        raise RuntimeError(
            "subtotal_mismatches "
            "incoerente con subtotals."
        )

    return []


# ============================================================
# PARSER COPPIA PAESE / ENTE
# ============================================================

def parse_fetched_statistics(
    fetched: dict,
) -> dict:
    validate_fetched_statistics(
        fetched
    )

    dimensions = {}

    for dimension in (
        DIMENSION_PAESE,
        DIMENSION_ENTE,
    ):
        dimensions[
            dimension
        ] = parse_statistics_pdf(
            fetched[
                "sources"
            ][
                dimension
            ],
            dimension=dimension,
        )

    paese_metrics = [
        metric[
            "metric_id"
        ]
        for metric
        in dimensions[
            DIMENSION_PAESE
        ][
            "metric_columns"
        ]
    ]

    ente_metrics = [
        metric[
            "metric_id"
        ]
        for metric
        in dimensions[
            DIMENSION_ENTE
        ][
            "metric_columns"
        ]
    ]

    if (
        paese_metrics
        != ente_metrics
    ):
        raise RuntimeError(
            "Le due dimensioni statistiche "
            "espongono metriche differenti."
        )

    return {
        "parser_version":
            CAI_STATISTICS_PARSER_VERSION,

        "period_kind":
            fetched[
                "period_kind"
            ],

        "year":
            fetched[
                "year"
            ],

        "period_start":
            fetched[
                "period_start"
            ],

        "period_end":
            fetched[
                "period_end"
            ],

        "metric_columns":
            dimensions[
                DIMENSION_PAESE
            ][
                "metric_columns"
            ],

        "dimensions":
            dimensions,

        "subtotal_mismatch_count": (
            len(
                dimensions[
                    DIMENSION_PAESE
                ][
                    "subtotal_mismatches"
                ]
            )
            +
            len(
                dimensions[
                    DIMENSION_ENTE
                ][
                    "subtotal_mismatches"
                ]
            )
        ),
    }