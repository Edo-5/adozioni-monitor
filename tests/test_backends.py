import copy
from monitor.backends import GoogleSheetsBackend, group_updates, to_serial, from_serial
import datetime as dt
from conftest import NOW
from monitor.sync import sync


class FakeWS:
    def __init__(self, grid): self.grid = grid; self.opt = None
    def get_all_values(self, value_render_option=None):
        self.opt = value_render_option; return self.grid


class FakeSS:
    def __init__(self, sheets): self.sheets = {k: FakeWS(v) for k, v in sheets.items()}; self.bodies = []
    def worksheet(self, n): return self.sheets[n]
    def values_batch_update(self, body): self.bodies.append(body)


def test_date_seriali():
    assert to_serial(dt.date(2026, 9, 21)) == 46286
    assert from_serial(46286).date() == dt.date(2026, 9, 21)


def test_raggruppo_celle_contigue():
    out = group_updates([("S", 2, 3, "c"), ("S", 2, 1, "a"), ("S", 2, 2, "b"), ("S", 4, 1, 1)])
    assert out == [("S", "A2:C2", [["a", "b", "c"]]), ("S", "A4", [[1]])]


def test_google_backend_scrive_in_blocchi(artifacts, template):
    from monitor.backends import XlsxBackend
    x = XlsxBackend(template)
    grids = {n: x.read(n) for n in ("ENTI", "PAESI", "ENTE_PAESE", "STATISTICHE", "FONTI", "MODIFICHE")}
    ss = FakeSS(grids)
    be = GoogleSheetsBackend(ss)
    rep = sync(copy.deepcopy(artifacts), be, NOW)
    assert rep.nuove["ENTE_PAESE"] == 413
    assert ss.bodies and all(b["valueInputOption"] == "RAW" for b in ss.bodies)
    assert all(len(b["data"]) <= GoogleSheetsBackend.CHUNK for b in ss.bodies)
    ranges = [d["range"] for b in ss.bodies for d in b["data"]]
    assert all(r.startswith("'") and "'!" in r for r in ranges)
    assert any(r.startswith("'STATO'!") for r in ranges)
    # il valore 'tel' con zero iniziale viaggia come testo, non come numero
    vals = [v for b in ss.bodies for d in b["data"] for row in d["values"] for v in row]
    assert "072153796" in vals
    assert all(g.opt is not None for g in ss.sheets.values())
