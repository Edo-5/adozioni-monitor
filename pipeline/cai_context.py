from dataclasses import dataclass
from pathlib import Path


# ============================================================
# CONFIGURAZIONE
# ============================================================

CAI_CONTEXT_VERSION = "1.0"


# ============================================================
# CONTEXT GLOBALE CAI
# ============================================================

@dataclass(frozen=True)
class GlobalCaiContext:
    root_dir: Path
    output_dir: Path

    @classmethod
    def create(
        cls,
        root_dir: Path | None = None,
    ):
        root = (
            Path(root_dir)
            if root_dir
            else Path.cwd()
        ).resolve()

        # Il layer CAI è globale e non appartiene
        # a nessun singolo ente.
        #
        # Viene mantenuto separato dagli artefatti
        # per-ente presenti direttamente in output/.
        output_dir = (
            root
            / "output"
            / "_cai_global"
        )

        output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        return cls(
            root_dir=root,
            output_dir=output_dir,
        )

    # ========================================================
    # HELPER OUTPUT
    # ========================================================

    def output(
        self,
        filename: str,
    ) -> Path:
        return (
            self.output_dir
            / filename
        )

    # ========================================================
    # FONTI CAI
    # ========================================================

    @property
    def fonti_file(self) -> Path:
        """
        Registro globale delle fonti ufficiali CAI.

        Gli ID delle fonti contenuti qui dovranno essere
        stabili e indipendenti dagli ID S... usati nei
        registry temporanei dei singoli enti.
        """
        return self.output(
            "fonti.json"
        )

    # ========================================================
    # ENTI CAI
    # ========================================================

    @property
    def enti_file(self) -> Path:
        """
        Elenco degli enti rilevati dalle fonti ufficiali CAI.
        """
        return self.output(
            "enti.json"
        )

    # ========================================================
    # PAESI CAI
    # ========================================================

    @property
    def paesi_file(self) -> Path:
        """
        Registro globale dei Paesi presenti nel layer CAI.
        """
        return self.output(
            "paesi.json"
        )

    # ========================================================
    # RELAZIONE ENTE × PAESE
    # ========================================================

    @property
    def ente_paese_file(self) -> Path:
        """
        Relazioni istituzionali ente-paese:
        autorizzazione, accreditamento, operatività,
        rinnovi, sospensioni e relativi riferimenti.
        """
        return self.output(
            "ente_paese.json"
        )

    # ========================================================
    # STATISTICHE
    # ========================================================

    @property
    def statistiche_file(self) -> Path:
        """
        Statistiche ufficiali CAI mantenute separatamente
        dai fatti descrittivi ente-paese.
        """
        return self.output(
            "statistiche.json"
        )

    # ========================================================
    # SNAPSHOT CONSOLIDATO
    # ========================================================

    @property
    def snapshot_file(self) -> Path:
        """
        Snapshot consolidato del layer CAI validato.

        Sarà il principale input istituzionale del futuro
        reconciler CAI ↔ ENTI.
        """
        return self.output(
            "snapshot.json"
        )

    # ========================================================
    # VALIDAZIONE
    # ========================================================

    @property
    def validazione_file(self) -> Path:
        return self.output(
            "validazione.json"
        )

    # ========================================================
    # MANIFEST / CHECKPOINT
    # ========================================================

    @property
    def manifest_file(self) -> Path:
        """
        Manifest autonomo del layer globale CAI.

        Può essere passato direttamente a:
            CheckpointManager(ctx.manifest_file)
        """
        return self.output(
            "run_manifest.json"
        )