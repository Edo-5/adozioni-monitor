"""Accesso ai fogli: Google Sheets (produzione) e file Excel (test e prima carica).

Interfaccia comune:
    read(sheet)  -> lista di righe (riga 1 = intestazioni), valori "tipizzati":
                    date come numero seriale (giorni dal 1899-12-30), formule come "".
    write(updates) -> updates = lista di (foglio, riga, colonna, valore), 1-based.
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict

EPOCH = dt.date(1899, 12, 30)


def to_serial(v):
    if isinstance(v, dt.datetime):
        d = v - dt.datetime(1899, 12, 30)
        return d.days + d.seconds / 86400 if d.seconds else d.days
    if isinstance(v, dt.date):
        return (v - EPOCH).days
    return v


def from_serial(n):
    if isinstance(n, float) and n != int(n):
        return dt.datetime(1899, 12, 30) + dt.timedelta(days=n)
    return dt.datetime(1899, 12, 30) + dt.timedelta(days=int(n))


def col_letters(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def group_updates(updates):
    """Raggruppa celle contigue della stessa riga in un unico intervallo A1.

    Ritorna lista di (foglio, "A2:C2", [[v1, v2, v3]]).
    """
    by_sheet_row = defaultdict(dict)
    for sheet, r, c, v in updates:
        by_sheet_row[(sheet, r)][c] = v
    out = []
    for (sheet, r) in sorted(by_sheet_row):
        cols = by_sheet_row[(sheet, r)]
        keys = sorted(cols)
        start = prev = keys[0]
        run = [cols[start]]
        for c in keys[1:]:
            if c == prev + 1:
                run.append(cols[c])
            else:
                out.append((sheet, _rng(r, start, prev), [run]))
                start, run = c, [cols[c]]
            prev = c
        out.append((sheet, _rng(r, start, prev), [run]))
    return out


def _rng(r, c1, c2):
    a = f"{col_letters(c1)}{r}"
    return a if c1 == c2 else f"{a}:{col_letters(c2)}{r}"


class XlsxBackend:
    def __init__(self, path: str):
        from openpyxl import load_workbook
        self.path = path
        self.wb = load_workbook(path)

    def read(self, sheet):
        ws = self.wb[sheet]
        rows = []
        for r in ws.iter_rows():
            row = []
            for c in r:
                v = c.value
                if isinstance(v, str) and v.startswith("="):
                    v = ""
                row.append("" if v is None else to_serial(v))
            rows.append(row)
        return rows

    def write(self, updates):
        for sheet, r, c, v in updates:
            cell = self.wb[sheet].cell(row=r, column=c)
            fmt = cell.number_format or ""
            if isinstance(v, (int, float)) and "yy" in fmt and not isinstance(v, bool):
                v = from_serial(v)
            cell.value = None if v == "" else v

    def save(self, path: str | None = None):
        self.wb.save(path or self.path)


class GoogleSheetsBackend:
    CHUNK = 300

    def __init__(self, spreadsheet):
        self.ss = spreadsheet

    @classmethod
    def from_service_account(cls, sheet_id: str, info: dict):
        import gspread
        gc = gspread.service_account_from_dict(info)
        return cls(gc.open_by_key(sheet_id))

    def read(self, sheet):
        ws = self.ss.worksheet(sheet)
        try:
            from gspread.utils import ValueRenderOption
            opt = ValueRenderOption.unformatted
        except Exception:  # versioni diverse di gspread
            opt = "UNFORMATTED_VALUE"
        return ws.get_all_values(value_render_option=opt)

    def write(self, updates):
        data = [{"range": f"'{s}'!{rng}", "values": vals} for s, rng, vals in group_updates(updates)]
        for i in range(0, len(data), self.CHUNK):
            self.ss.values_batch_update(
                {"valueInputOption": "RAW", "data": data[i:i + self.CHUNK]})
