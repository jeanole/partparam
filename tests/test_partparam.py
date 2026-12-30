import pathlib
import random
import re

import pytest

import partparam
from partparam import SPALTE, TeilFehler, TextFehler, auswerten, felder

SLEEVE = (pathlib.Path(__file__).parent.parent / "examples"
          / "sleeve.partparam").read_text(encoding="utf-8")


def test_values_of_the_example():
    werte, warnungen = auswerten(SLEEVE, {"dn": "25"})
    assert (werte["l"], werte["wall"]) == (35, 5.0)
    assert warnungen == []
    werte, warnungen = auswerten(SLEEVE, {"dn": 15, "l": 40.0})
    assert werte["l"] == 40
    assert warnungen == ["The wall is only 4.2 mm."]


def test_fields_without_a_result():
    f = {x["name"]: x for x in felder(SLEEVE)}
    assert f["dn"]["wahl"] == [15, 20, 25] and f["dn"]["vorgabe"] == 20
    assert f["l"]["leer"] and f["l"]["label"] == "Length (mm)"


@pytest.mark.parametrize("eingaben, meldung", [
    ({"b": 99.0}, "does not fit into L 30 mm"),
    ({"dn": 32}, "steht nicht zur Wahl"),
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
    def tabelle(name, spalte, wert):
        zeilen = [{"A": 1, "B": "x"}, {"A": 2, "B": "y"}]
        if wert is SPALTE:
            return [z[spalte] for z in zeilen]
        return next((z for z in zeilen if z[spalte] == wert), None)

    text = "field a: choice(T.A) = 2\ntable z = T[A: a]\nlet b = z.B"
    assert auswerten(text, {}, tabelle)[0]["b"] == "y"
    assert felder(text, tabelle)[0]["wahl"] == [1, 2]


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
        "__future__", "ast", "math", "operator", "re"}
