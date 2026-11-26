"""Safety Factors Summary table: every row carries a hover tooltip (data-tip)
describing where the factor is used, and the hover script is wired up."""
import html
import re
from pathlib import Path

INDEX = Path(__file__).resolve().parents[1] / "index.html"


def _factors_table():
    src = INDEX.read_text(encoding="utf-8")
    m = re.search(r'<table[^>]*id="factorsTable".*?</table>', src, re.S)
    assert m, "factorsTable not found"
    return src, m.group(0)


def test_every_factor_row_has_tooltip():
    _, tbl = _factors_table()
    body = tbl.split("<tbody>", 1)[1]
    rows = re.findall(r"<tr\b[^>]*>", body)
    assert len(rows) == 12
    assert all("data-tip=" in r for r in rows), "a factor row is missing data-tip"


def test_tooltips_name_their_calculation():
    _, tbl = _factors_table()
    tips = [html.unescape(t) for t in re.findall(r'data-tip="([^"]*)"', tbl)]
    expected = ["Vr = φv·Vn", "Mr = φf·Mn", "0.5·Nu/φc", "700·γe", "fr = 0.24·λ·√f'c",
                "Vs", "Mcr = γ3·(γ1·fr", "fcpe", "ASTM", "α1·f'c", "Pn,max", "a = β1·c"]
    for tip, key in zip(tips, expected):
        assert key in tip, f"tooltip missing {key!r}: {tip[:60]}"
    # φc / φf overrides drive the whole φ–εt line (P-M, per-row Mr, flexure)
    assert "COMPRESSION-controlled" in tips[2] and "Pn,max" in tips[2]
    assert "TENSION-controlled" in tips[1] and "P–M diagram" in tips[1]
    assert all("5.11.4.1.2" in t for t in tips[1:3])


def test_tooltip_script_present():
    src, _ = _factors_table()
    assert 'id="factorTip"' in src
    assert "getElementById('factorsTable')" in src


def test_k1_and_exposure_labels_have_tooltips():
    src = INDEX.read_text(encoding="utf-8")
    labels = {html.unescape(m.group(2)): html.unescape(m.group(1)) for m in re.finditer(
        r'<label class="tip-label" data-tip="([^"]*)">(.*?)</label>', src, re.S)}
    k1 = labels["K<sub>1</sub>"]
    assert "Ec = 120000·K1·wc²·f'c^0.33" in k1 and "Eci" in k1
    ge = labels["Exposure factor, γ<sub>e</sub>"]
    assert "700·γe/(βs·fss)" in ge and "Class 1" in ge and "Class 2" in ge
