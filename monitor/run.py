"""Punto di ingresso.

Produzione (GitHub Actions):
    python -m monitor.run                      # legge SHEET_ID e GOOGLE_SERVICE_ACCOUNT_JSON dall'ambiente
Prova senza scrivere nulla:
    python -m monitor.run --dry-run
Test/prima carica su file Excel con dati già salvati:
    python -m monitor.run --xlsx foglio.xlsx --artifacts-dir tests/golden
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time

from .sync import SyncAbort, sync

NAMES = {"fonti": "fonti", "enti": "enti", "paesi": "paesi", "ente_paese": "ente_paese",
         "statistiche": "statistiche", "validazione": "validazione"}


def load_artifacts(directory: str) -> dict:
    return {k: json.load(open(os.path.join(directory, f + ".json"), encoding="utf-8")) for k, f in NAMES.items()}


def fetch_live(retries: int = 3) -> dict:
    """Legge la CAI dal vivo con il motore collaudato (pipeline/). Riprova se la rete fallisce."""
    from pipeline.cai_refresh import build_live_cai_state
    last = None
    for i in range(1, retries + 1):
        try:
            started = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            return build_live_cai_state(started_at_utc=started)["artifacts"]
        except Exception as exc:  # il motore è "fail-closed": ogni anomalia solleva un errore
            last = exc
            print(f"[tentativo {i}/{retries}] lettura CAI fallita: {exc}", file=sys.stderr)
            if i < retries:
                time.sleep(30 * i)
    raise SyncAbort(f"Lettura CAI non riuscita dopo {retries} tentativi: {last}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="calcola e mostra le differenze senza scrivere")
    ap.add_argument("--xlsx", help="usa un file Excel invece di Google Sheets")
    ap.add_argument("--artifacts-dir", help="usa JSON già salvati invece di leggere la CAI")
    ap.add_argument("--report", default="data/last_run.json")
    ap.add_argument("--senza-schede", action="store_true", help="salta il livello 2 (schede Paese CAI)")
    ap.add_argument("--now", help="solo per prove offline: data/ora UTC da usare (AAAA-MM-GG HH:MM)")
    a = ap.parse_args(argv)

    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, second=0, microsecond=0)
    if a.now:
        now = dt.datetime.strptime(a.now, "%Y-%m-%d %H:%M")
    try:
        artifacts = load_artifacts(a.artifacts_dir) if a.artifacts_dir else fetch_live()
        if a.xlsx:
            from .backends import XlsxBackend
            backend = XlsxBackend(a.xlsx)
        else:
            from .backends import GoogleSheetsBackend
            info = json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"])
            backend = GoogleSheetsBackend.from_service_account(os.environ["SHEET_ID"], info)
        rep = sync(artifacts, backend, now, dry_run=a.dry_run)
        code, schede = 0, None
        if not a.artifacts_dir and not a.senza_schede:      # livello 2: schede Paese (solo con lettura live)
            try:
                from .sync_schede import run_schede
                schede = dict(esito="OK", **run_schede(backend, now, dry_run=a.dry_run))
            except Exception as exc:                        # non deve annullare il livello 1, gia' scritto
                schede = dict(esito="ERRORE", motivo=f"{type(exc).__name__}: {exc}")
                code = 3
        if a.xlsx and not a.dry_run:
            backend.save()
        out = dict(esito="OK", dry_run=a.dry_run, quando_utc=now.isoformat(), **rep.as_dict(), schede=schede)
    except SyncAbort as exc:
        out = dict(esito="ABORT", quando_utc=now.isoformat(), motivo=str(exc))
        code = 2
    except Exception as exc:  # qualunque altro errore: fallire in modo visibile
        out = dict(esito="ERRORE", quando_utc=now.isoformat(), motivo=f"{type(exc).__name__}: {exc}")
        code = 1
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if not a.dry_run and not a.xlsx:
        os.makedirs(os.path.dirname(a.report) or ".", exist_ok=True)
        json.dump(out, open(a.report, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return code


if __name__ == "__main__":
    sys.exit(main())
