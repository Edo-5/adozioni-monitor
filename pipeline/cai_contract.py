# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_CONTRACT_VERSION = "1.3"

CAI_ENTE_PAESE_SCHEMA_VERSION = "1.0"

CAI_SCOPE = "CAI_GLOBAL"


# ============================================================
# RUOLO DELLA FONTE
# ============================================================

SOURCE_ROLE_ALBO_OPERATIVITA = (
    "ALBO_ACCREDITATI_OPERATIVI"
)

SOURCE_ROLE_AUTORIZZAZIONI_NON_OPERATIVE = (
    "AUTORIZZAZIONI_NON_ACCREDITATE_O_NON_OPERATIVE"
)

VALID_SOURCE_ROLES = {
    SOURCE_ROLE_ALBO_OPERATIVITA,
    SOURCE_ROLE_AUTORIZZAZIONI_NON_OPERATIVE,
}


# ============================================================
# STATI ISTITUZIONALI CAI
# ============================================================

ACCREDITATO_OPERATIVO = (
    "ACCREDITATO_OPERATIVO"
)

OPERATIVO_DOCUMENTATO = (
    "OPERATIVO_DOCUMENTATO"
)

# Alias mantenuto esclusivamente per compatibilità con eventuale
# codice precedente che importava il vecchio nome.
#
# Importante:
# il valore non significa più che sia dimostrata l'assenza di una
# procedura formale di accreditamento. Il marker O documenta
# l'operatività; l'indicatore (*) viene conservato separatamente.
OPERATIVO_SENZA_ACCREDITAMENTO_FORMALE = (
    OPERATIVO_DOCUMENTATO
)

ACCREDITAMENTO_IN_RINNOVO = (
    "ACCREDITAMENTO_IN_RINNOVO"
)

AUTORIZZATO_NON_ACCREDITATO_O_NON_OPERATIVO_DOCUMENTATO = (
    "AUTORIZZATO_NON_ACCREDITATO_O_NON_OPERATIVO_DOCUMENTATO"
)

ACCREDITAMENTO_SOSPESO = (
    "ACCREDITAMENTO_SOSPESO"
)

MARKER_NON_DOCUMENTATO = (
    "MARKER_NON_DOCUMENTATO"
)

VALID_RELATION_STATUSES = {
    ACCREDITATO_OPERATIVO,
    OPERATIVO_DOCUMENTATO,
    ACCREDITAMENTO_IN_RINNOVO,
    AUTORIZZATO_NON_ACCREDITATO_O_NON_OPERATIVO_DOCUMENTATO,
    ACCREDITAMENTO_SOSPESO,
    MARKER_NON_DOCUMENTATO,
}


# ============================================================
# MARKER
# ============================================================

KNOWN_MARKERS = {
    "",
    "A",
    "O",
    "R",
    "S",
    "X",
}


def normalize_marker(
    marker: str | None,
) -> str:
    return (
        str(marker or "")
        .strip()
        .upper()
    )


# ============================================================
# DECODIFICA MARKER CAI
# ============================================================

def decode_cai_relation_status(
    marker: str | None,
    source_role: str,
) -> str:
    if source_role not in VALID_SOURCE_ROLES:
        raise ValueError(
            f"source_role CAI non valido: "
            f"{source_role!r}"
        )

    normalized_marker = (
        normalize_marker(
            marker
        )
    )

    if normalized_marker not in KNOWN_MARKERS:
        raise ValueError(
            f"Marker CAI sconosciuto: "
            f"{marker!r}"
        )

    # ========================================================
    # ALBO: PAESI ACCREDITATI / OPERATIVI
    # ========================================================
    #
    # Il marker e l'indicatore (*) vengono trattati come due
    # evidenze distinte.
    #
    # A = ente indicato come accreditato e operativo.
    # O = ente indicato come operativo.
    # R = accreditamento in corso di rinnovo.
    #
    # Non imponiamo una relazione logica tra O e (*) perché
    # i dati CAI pubblicati contengono realmente combinazioni
    # O + (*). Entrambi i dati vengono conservati senza
    # reinterpretazione.
    # ========================================================

    if (
        source_role
        == SOURCE_ROLE_ALBO_OPERATIVITA
    ):
        mapping = {
            "A":
                ACCREDITATO_OPERATIVO,

            "O":
                OPERATIVO_DOCUMENTATO,

            "R":
                ACCREDITAMENTO_IN_RINNOVO,
        }

        if normalized_marker not in mapping:
            raise ValueError(
                "Marker non valido per "
                "l'albo accreditati/operativi: "
                f"{marker!r}"
            )

        return mapping[
            normalized_marker
        ]

    # ========================================================
    # ELENCO AUTORIZZAZIONI NON OPERATIVE
    # ========================================================
    #
    # La legenda della pagina documenta esplicitamente:
    #
    #   S = accreditamento sospeso
    #
    # Il marker R è documentato dalla CAI nell'Albo generale
    # come "Accreditamento in corso di rinnovo".
    #
    # Il marker X compare realmente nella tabella ma non è
    # definito dalla legenda disponibile. Viene quindi
    # conservato senza inferirne il significato.
    # ========================================================

    if normalized_marker == "S":
        return (
            ACCREDITAMENTO_SOSPESO
        )

    if normalized_marker == "R":
        return (
            ACCREDITAMENTO_IN_RINNOVO
        )

    if normalized_marker == "X":
        return (
            MARKER_NON_DOCUMENTATO
        )

    if normalized_marker == "":
        return (
            AUTORIZZATO_NON_ACCREDITATO_O_NON_OPERATIVO_DOCUMENTATO
        )

    raise ValueError(
        "Marker non valido per l'elenco "
        "delle autorizzazioni non operative: "
        f"{marker!r}"
    )


# ============================================================
# UTILIZZABILITÀ NEL RECONCILER
# ============================================================

def status_usable_for_reconciliation(
    stato: str,
) -> bool:
    if stato not in VALID_RELATION_STATUSES:
        raise ValueError(
            f"Stato CAI non valido: "
            f"{stato!r}"
        )

    return (
        stato
        != MARKER_NON_DOCUMENTATO
    )


# ============================================================
# COSTRUZIONE RECORD
# ============================================================

def build_ente_paese_record(
    *,
    ente_nome: str,
    paese: str,
    stato: str,
    accreditamento_obbligatorio: bool | None,
    source_id: str,
    source_role: str,
    evidence_text: str,
    marker: str | None = None,
    continente: str | None = None,
    data_riferimento: str | None = None,
) -> dict:
    normalized_marker = (
        normalize_marker(
            marker
        )
    )

    record = {
        "ente_nome":
            str(
                ente_nome or ""
            ).strip(),

        "paese":
            str(
                paese or ""
            ).strip(),

        "continente":
            (
                str(
                    continente
                ).strip()
                if continente
                else None
            ),

        "stato":
            stato,

        "marker":
            normalized_marker,

        "accreditamento_obbligatorio":
            accreditamento_obbligatorio,

        "utilizzabile_per_reconciliation":
            status_usable_for_reconciliation(
                stato
            ),

        "source_id":
            str(
                source_id or ""
            ).strip(),

        "source_role":
            source_role,

        "evidence_text":
            str(
                evidence_text or ""
            ).strip(),

        "data_riferimento":
            data_riferimento,
    }

    validate_ente_paese_record(
        record
    )

    return record


# ============================================================
# VALIDAZIONE RECORD
# ============================================================

def validate_ente_paese_record(
    record: dict,
) -> list[str]:
    errors = []

    if not isinstance(
        record,
        dict,
    ):
        raise RuntimeError(
            "Record ENTE_PAESE_CAI non-oggetto."
        )

    ente_nome = record.get(
        "ente_nome"
    )

    paese = record.get(
        "paese"
    )

    stato = record.get(
        "stato"
    )

    marker = normalize_marker(
        record.get(
            "marker"
        )
    )

    accreditamento_obbligatorio = (
        record.get(
            "accreditamento_obbligatorio"
        )
    )

    usable = record.get(
        "utilizzabile_per_reconciliation"
    )

    source_id = record.get(
        "source_id"
    )

    source_role = record.get(
        "source_role"
    )

    evidence_text = record.get(
        "evidence_text"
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
            paese,
            str,
        )
        or not paese.strip()
    ):
        errors.append(
            "paese mancante."
        )

    if stato not in VALID_RELATION_STATUSES:
        errors.append(
            f"stato non valido: "
            f"{stato!r}."
        )

    if marker not in KNOWN_MARKERS:
        errors.append(
            f"marker non valido: "
            f"{marker!r}."
        )

    if (
        accreditamento_obbligatorio
        not in {
            True,
            False,
            None,
        }
    ):
        errors.append(
            "accreditamento_obbligatorio "
            "deve essere true/false/null."
        )

    if not isinstance(
        usable,
        bool,
    ):
        errors.append(
            "utilizzabile_per_reconciliation "
            "deve essere booleano."
        )

    elif (
        stato in VALID_RELATION_STATUSES
        and usable
        != status_usable_for_reconciliation(
            stato
        )
    ):
        errors.append(
            "utilizzabile_per_reconciliation "
            "non coerente con stato."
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
            "source_id CAI non valido."
        )

    if source_role not in VALID_SOURCE_ROLES:
        errors.append(
            f"source_role non valido: "
            f"{source_role!r}."
        )

    if (
        not isinstance(
            evidence_text,
            str,
        )
        or not evidence_text.strip()
    ):
        errors.append(
            "evidence_text mancante."
        )

    # ========================================================
    # COERENZA SEMANTICA FONTE ↔ STATO
    # ========================================================

    if (
        source_role
        == SOURCE_ROLE_ALBO_OPERATIVITA
        and stato
        not in {
            ACCREDITATO_OPERATIVO,
            OPERATIVO_DOCUMENTATO,
            ACCREDITAMENTO_IN_RINNOVO,
        }
    ):
        errors.append(
            "Stato incompatibile con "
            "ALBO_ACCREDITATI_OPERATIVI."
        )

    if (
        source_role
        == SOURCE_ROLE_AUTORIZZAZIONI_NON_OPERATIVE
        and stato
        not in {
            AUTORIZZATO_NON_ACCREDITATO_O_NON_OPERATIVO_DOCUMENTATO,
            ACCREDITAMENTO_SOSPESO,
            ACCREDITAMENTO_IN_RINNOVO,
            MARKER_NON_DOCUMENTATO,
        }
    ):
        errors.append(
            "Stato incompatibile con "
            "AUTORIZZAZIONI_NON_ACCREDITATE_O_NON_OPERATIVE."
        )

    # ========================================================
    # COERENZA MARKER ↔ STATO
    # ========================================================

    if source_role in VALID_SOURCE_ROLES:
        try:
            expected_status = (
                decode_cai_relation_status(
                    marker,
                    source_role,
                )
            )

        except Exception as exc:
            errors.append(
                f"marker non decodificabile: "
                f"{exc}"
            )

        else:
            if expected_status != stato:
                errors.append(
                    "stato non coerente "
                    "con marker/source_role."
                )

    # ========================================================
    # INDICATORE (*)
    # ========================================================
    #
    # L'indicatore di obbligo di accreditamento viene
    # deliberatamente conservato come evidenza indipendente.
    #
    # Non imponiamo:
    #   A -> (*) obbligatorio
    #   O -> (*) vietato
    #
    # perché entrambe le combinazioni non perfettamente
    # aderenti alla legenda compaiono nei dati CAI reali.
    # Nessuna delle due evidenze viene quindi cancellata o
    # reinterpretata dal validatore.
    # ========================================================

    # ========================================================
    # MARKER NON DOCUMENTATO
    # ========================================================

    if (
        stato
        == MARKER_NON_DOCUMENTATO
    ):
        if marker != "X":
            errors.append(
                "MARKER_NON_DOCUMENTATO "
                "ammesso solo per marker X."
            )

        if usable is True:
            errors.append(
                "Marker X non può essere usato "
                "nel reconciliation."
            )

    if errors:
        raise RuntimeError(
            "Record ENTE_PAESE_CAI non valido:\n- "
            + "\n- ".join(
                errors
            )
        )

    return []


# ============================================================
# DOCUMENTO ENTE × PAESE
# ============================================================

def build_ente_paese_document(
    records: list[dict],
) -> dict:
    if not isinstance(
        records,
        list,
    ):
        raise RuntimeError(
            "records ENTE_PAESE_CAI "
            "non è una lista."
        )

    for record in records:
        validate_ente_paese_record(
            record
        )

    return {
        "schema_version":
            CAI_ENTE_PAESE_SCHEMA_VERSION,

        "contract_version":
            CAI_CONTRACT_VERSION,

        "scope":
            CAI_SCOPE,

        "records":
            records,
    }


# ============================================================
# VALIDAZIONE DOCUMENTO
# ============================================================

def validate_ente_paese_document(
    data: dict,
) -> list[str]:
    errors = []

    if not isinstance(
        data,
        dict,
    ):
        raise RuntimeError(
            "Documento ENTE_PAESE_CAI "
            "non-oggetto."
        )

    if (
        data.get(
            "schema_version"
        )
        != CAI_ENTE_PAESE_SCHEMA_VERSION
    ):
        errors.append(
            "schema_version non valida."
        )

    if (
        data.get(
            "contract_version"
        )
        != CAI_CONTRACT_VERSION
    ):
        errors.append(
            "contract_version non valida."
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

    records = data.get(
        "records"
    )

    if not isinstance(
        records,
        list,
    ):
        errors.append(
            "records non è una lista."
        )

    else:
        seen = set()

        for index, record in enumerate(
            records,
            start=1,
        ):
            try:
                validate_ente_paese_record(
                    record
                )

            except Exception as exc:
                errors.append(
                    f"Record {index}: {exc}"
                )
                continue

            key = (
                str(
                    record.get(
                        "ente_nome"
                    )
                ).casefold(),

                str(
                    record.get(
                        "paese"
                    )
                ).casefold(),

                record.get(
                    "source_id"
                ),

                record.get(
                    "source_role"
                ),

                record.get(
                    "marker"
                ),
            )

            if key in seen:
                errors.append(
                    f"Record {index}: "
                    "duplicato esatto "
                    "ente/paese/fonte/ruolo/marker."
                )

            seen.add(
                key
            )

    if errors:
        raise RuntimeError(
            "Documento ENTE_PAESE_CAI "
            "non valido:\n- "
            + "\n- ".join(
                errors
            )
        )

    return []