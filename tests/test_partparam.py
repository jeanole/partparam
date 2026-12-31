import pathlib
import random
import re
import subprocess
import sys
import time

import pytest

import partparam
from partparam import TeilFehler, TextFehler, auswerten, felder

SLEEVE = (pathlib.Path(__file__).parent.parent / "examples"
          / "sleeve.partparam").read_text(encoding="utf-8")


def test_values_of_the_example():
    werte, warnungen = auswerten(SLEEVE, {"dn": "25"})
    assert (werte["l"], werte["collar"]) == (35, 48)
    assert warnungen == []
    werte, warnungen = auswerten(SLEEVE, {"dn": 25, "series": "light", "l": 40.0})
    assert werte["l"] == 40
    assert warnungen == ["The wall of DN 25 light is thinner than 4 mm."]


def test_fields_without_a_result():
    f = {x["name"]: x for x in felder(SLEEVE)}
    assert f["dn"]["wahl"] == [20, 25, 32] and f["dn"]["vorgabe"] == 20
    assert f["l"]["leer"] and f["l"]["label"] == "Length (mm)"


@pytest.mark.parametrize("eingaben, meldung", [
    ({"b": 15.0}, "too thick for a length of 30 mm"),
    ({"dn": 40}, "steht nicht zur Wahl"),
    ({"b": "x"}, "passt nicht"),
    ({"zz": 1}, "Unbekannte Eingaben: zz"),
])
def test_refusals(eingaben, meldung):
    with pytest.raises(TeilFehler, match=meldung) as e:
        auswerten(SLEEVE, eingaben)
    assert not isinstance(e.value, TextFehler)


@pytest.mark.parametrize("zeile, meldung", [
    ('let a = __import__("os")', "nicht erlaubt"),
    ("let a = b", "nicht bekannt"),
    ("let a = 1 / 0", "rechnen"),
    ('let a = "x" * 9', "rechnen"),
    ("let a = 2 ** 9", "nicht erlaubt"),
    ("point A = [1, 2]", "keine Anweisung"),
    ("table z = nowhere[A: 1]", "keine Tabelle"),
    ('let a = "xy"' + "\nlet a = a + a" * 60, "zu lang|rechnen"),
    ("let a = [1]" + "\nlet a = [a, a]" * 60, "verschachtelt"),
])
def test_errors_name_their_line(zeile, meldung):
    with pytest.raises(TextFehler, match=meldung) as e:
        auswerten("\n" + zeile)
    assert re.match(r"Zeile \d+: ", str(e.value))


def test_a_table_from_outside():
    zeilen = [{"A": 1, "B": "x"}, {"A": 2, "B": "y"}]
    tabelle = {"T": zeilen, "x.T": zeilen}.__getitem__
    for t in ("T", "x.T"):
        text = f"field a: choice({t}.A) = 2\ntable z = {t}[A: a]\nlet b = z.B"
        assert auswerten(text, {}, tabelle)[0]["b"] == "y"
        assert felder(text, tabelle)[0]["wahl"] == [1, 2]
    # an empty table gives nothing, but does not break
    assert auswerten("table z = T[A: 1]\nlet b = z.B", {},
                     lambda _: [])[0]["b"] is None
    with pytest.raises(TextFehler, match="Zeile 1: .*U"):
        auswerten("let b = U.A", {}, tabelle)


FLANGE = """rows f (DN, PN, K) = [50, 16, 110], [50, 40, 111], [80, 25, 150]
field dn: choice(f.DN) = 50 "DN"
field pn: choice(f[DN: dn].PN) = 16 "PN"
table z = f[DN: dn, PN: pn]
let k = z.K
field l: length = k in >0..2*k "Length"
field w: angle? in ..90"""


@pytest.mark.parametrize("eingaben, k", [
    ({}, 110), ({"pn": "40"}, 111), ({"dn": 80, "pn": 25, "l": 300}, 150),
    ({"dn": 80}, "PN: „16“ steht nicht zur Wahl. Es gibt 25."),
    ({"l": 0}, "Length: 0 geht nicht, erlaubt ist über 0 und "
               "höchstens 220."),
    ({"l": 220.1}, "220.1 geht nicht"), ({"w": 91}, "höchstens 90"),
    ({"w": 90}, 110),
])
def test_ranges_and_dependent_choices(eingaben, k):
    if isinstance(k, int):
        assert auswerten(FLANGE, eingaben)[0]["k"] == k
    else:
        with pytest.raises(TeilFehler, match=re.escape(k)):
            auswerten(FLANGE, eingaben)


def test_fields_follow_the_inputs():
    def wahl(**e):
        return [f.get("wahl") or f.get("bereich")
                for f in felder(FLANGE, eingaben=e)]

    assert wahl()[:3] == [[50, 80], [16, 40], {
        "min": 0, "max": 220, "ohne_min": True, "ohne_max": False}]
    assert wahl(dn=80)[1] == [25]
    assert wahl(dn=80, pn=25)[2]["max"] == 300
    # what cannot be computed is empty; the field itself stays
    assert wahl(dn=99)[:3] == [[50, 80], None, None]
    pflicht = FLANGE.replace(" = 50 ", " ")
    assert [f["name"] for f in felder(pflicht)] == ["dn", "pn", "l", "w"]


@pytest.mark.parametrize("zeile, meldung", [
    ("field q: text in 1..2", "Bereich"), ("field q: length in ..", "Bereich"),
    ('field q: length in "a"..3', "zu lesen"), ("let a = f[dn:2]", "Spalte"),
    ("let a = f[DN: 50, DN: 50]", "sucht"), ("let a = f[dn]", "sucht"),
    ('let a = f[DN: "50"]', "nicht suchen"), ("let a = f[X: 1]", "Spalte"),
    ("field q: length in w..3", None), ("let a = [f.DN, f[DN: 50].K]", None),
])
def test_the_text_itself(zeile, meldung):
    text = FLANGE + "\n" + zeile
    if meldung is None:
        felder(text), auswerten(text, {"q": 1} if " q:" in zeile else {})
        return
    with pytest.raises(TextFehler, match=f"Zeile 8: .*{meldung}"):
        auswerten(text)


def test_a_mangled_text_never_crashes():
    stuecke = ["0", "1e308*10", "none", "[]", '"', "(", ")", ",", "=", "if",
               "sizes", "row", "first()", "tan(90)", "{b}", "field", " "]
    wuerfel = random.Random(5)
    worte = [m.span() for m in re.finditer(r"[\w.]+|[^\w\s]", SLEEVE)]
    for _ in range(3000):
        neu = SLEEVE
        for a, b in sorted(wuerfel.sample(worte, 2), reverse=True):
            neu = neu[:a] + wuerfel.choice(stuecke) + neu[b:]
        try:
            felder(neu)
            auswerten(neu)
        except TeilFehler:
            pass


def test_only_the_standard_library():
    quelle = pathlib.Path(partparam.__file__).read_text(encoding="utf-8")
    assert set(re.findall(r"^(?:import|from) (\w+)", quelle, re.M)) == {
        "__future__", "ast", "contextvars", "functools", "json", "math",
        "operator", "re"}


def test_a_block_of_a_larger_text():
    text = 'part "P" {\n  param {\n    let a = 2\n  }\n  other {\n    x\n  }\n}'
    assert auswerten(text)[0] == {"a": 2}
    with pytest.raises(TextFehler, match="Klammer"):
        auswerten(text[:-1])
    with pytest.raises(TextFehler, match="Zeile 3: "):
        auswerten(text.replace("2", "b"))


LARGE = "rows m (A) = " + ",".join(["[1]"] * 4500)


@pytest.mark.parametrize("text", [
    "let a = round(5, -99999999)", "let a = round(1e308)",
    "let a = 9" + "\nlet a = a + a" * 390,
    LARGE + "\nlet b = [" + ",".join(["m.A"] * 4900) + "]",
    LARGE + "\nlet b = " + " == ".join(["m.A"] * 4900),
    LARGE + "\nfield b: choice(" + ",".join(["m.A"] * 4900) + ") = 1",
    "let a = \"" + "x" * 4000 + "\"\ncheck false : \"" + "{a}" * 6000 + "\"",
    "each i in 1..200 {\n" * 5 + "}\n" * 5,
    "each i in 1..200 {\neach j in 1..200 {\nlet a = 1\n}\n}",
    "let t = [1, 2, 3, 4, 5, 6, 7, 8, 9]\nlet a = len([1 "
    + "for x in t " * 9 + "])",
    "let a = " + "-" * 15000 + "1", "let a = " + "9" * 5000,
])
def test_no_text_keeps_the_machine_busy(text):
    ab = time.monotonic()
    with pytest.raises(TextFehler):
        auswerten(text)
    assert time.monotonic() - ab < 2


@pytest.mark.parametrize("art, wert, geht", [
    ("length", 10 ** 400, False), ("length", float("nan"), False),
    ("length", True, False), ("length", 2.5, True), ("count", 2.5, False),
    ("count", 2.0, True), ("text", [1], False), ("text", "x", True),
    ("choice(25.0, 32)", "25", True), ("choice(25.0, 32)", "x", False),
])
def test_what_a_field_takes(art, wert, geht):
    text = f"field a: {art}"
    if geht:
        auswerten(text, {"a": wert})
    else:
        with pytest.raises(TeilFehler):
            auswerten(text, {"a": wert})


def test_conformance():
    ordner = pathlib.Path(partparam.__file__).parent / "conformance"
    r = subprocess.run([sys.executable, ordner / "run.py"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_comment_after_an_open_bracket():
    text = """part "x" { // the part
      param { // its values, all of them
        rows t (a, b) = [1, "x//y"], // first (row
                        [2, "z"]     // second
        let b = t[a: 1].b
        let c = max(1, // one
                    2)
      }
    }"""
    werte = partparam.auswerten(text)[0]
    assert (list(werte["b"]), werte["c"]) == (["x//y"], 2)
