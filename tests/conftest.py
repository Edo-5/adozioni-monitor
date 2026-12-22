import copy, datetime as dt, json, os, subprocess, sys
import pytest

ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, ROOT)
GOLDEN = os.path.join(ROOT, "tests", "golden")
NOW = dt.datetime(2026, 12, 22, 4, 0)


@pytest.fixture(scope="session")
def artifacts():
    names = ["enti", "paesi", "ente_paese", "statistiche", "fonti", "validazione"]
    return {n: json.load(open(os.path.join(GOLDEN, n + ".json"), encoding="utf-8")) for n in names}


@pytest.fixture(scope="session")
def template(tmp_path_factory):
    p = tmp_path_factory.mktemp("t") / "vuoto.xlsx"
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "build_template.py"), str(p)], check=True,
                   capture_output=True)
    return str(p)


@pytest.fixture()
def loaded(template, artifacts, tmp_path):
    """Foglio con la prima carica già fatta (come dopo il primo avvio)."""
    from monitor.backends import XlsxBackend
    from monitor.sync import sync
    p = tmp_path / "foglio.xlsx"
    b = XlsxBackend(template)
    sync(copy.deepcopy(artifacts), b, NOW)
    b.save(str(p))
    return str(p)


def run(path, arts, now=NOW, dry=False):
    from monitor.backends import XlsxBackend
    from monitor.sync import sync
    b = XlsxBackend(path)
    rep = sync(arts, b, now, dry_run=dry)
    if not dry:
        b.save(path)
    return rep


def table(path, sheet):
    from monitor.backends import XlsxBackend
    from monitor.schema import SHEETS
    keys = [c["k"] for c in SHEETS[sheet]["cols"]]
    grid = XlsxBackend(path).read(sheet)
    return [dict(zip(keys, r)) for r in grid[1:] if any(x not in ("", None) for x in r[:3])]
