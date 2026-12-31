import pathlib
import random
import re
import subprocess
import sys
import time

import pytest

import partparam
from partparam import PartParamError, Refusal, TextError, fields, resolve

SLEEVE = (pathlib.Path(__file__).parent.parent / "examples"
          / "sleeve.partparam").read_text(encoding="utf-8")


def test_values_of_the_example():
    values, warnings = resolve(SLEEVE, {"dn": "25"})
    assert (values["l"], values["collar"]) == (35, 48)
    assert warnings == []
    values, warnings = resolve(SLEEVE, {"dn": 25, "series": "light", "l": 40.0})
    assert values["l"] == 40
    assert warnings == ["The wall of DN 25 light is thinner than 4 mm."]


def test_fields_without_a_result():
    f = {x["name"]: x for x in fields(SLEEVE)}
    assert f["dn"]["options"] == [20, 25, 32] and f["dn"]["default"] == 20
    assert f["l"]["optional"] and f["l"]["label"] == "Length (mm)"


@pytest.mark.parametrize("inputs, message", [
    ({"b": 15.0}, "too thick for a length of 30 mm"),
    ({"dn": 40}, "is not offered"),
    ({"b": "x"}, "does not fit"),
    ({"zz": 1}, "Unknown inputs: zz"),
])
def test_refusals(inputs, message):
    with pytest.raises(Refusal, match=message):
        resolve(SLEEVE, inputs)


@pytest.mark.parametrize("line, message", [
    ('let a = __import__("os")', "not allowed"),
    ("let a = b", "is not known"),
    ("let a = 1 / 0", "cannot compute"),
    ('let a = "x" * 9', "cannot compute"),
    ("let a = 2 ** 9", "not allowed"),
    ("point A = [1, 2]", "is not a statement"),
    ("table z = nowhere[A: 1]", "no table"),
    ('let a = "xy"' + "\nlet a = a + a" * 60, "too long"),
    ("let a = [1]" + "\nlet a = [a, a]" * 60, "nested"),
])
def test_errors_name_their_line(line, message):
    with pytest.raises(TextError, match=message) as e:
        resolve("\n" + line)
    assert re.match(r"Line \d+: ", str(e.value))


def test_a_table_from_outside():
    rows = [{"A": 1, "B": "x"}, {"A": 2, "B": "y"}]
    table = {"T": rows, "x.T": rows}.__getitem__
    for t in ("T", "x.T"):
        text = f"field a: choice({t}.A) = 2\ntable z = {t}[A: a]\nlet b = z.B"
        assert resolve(text, {}, table)[0]["b"] == "y"
        assert fields(text, {}, table)[0]["options"] == [1, 2]
    # an empty table gives nothing, but does not break
    assert resolve("table z = T[A: 1]\nlet b = z.B", {},
                   lambda _: [])[0]["b"] is None
    with pytest.raises(TextError, match="Line 1: .*U"):
        resolve("let b = U.A", {}, table)


FLANGE = """rows f (DN, PN, K) = [50, 16, 110], [50, 40, 111], [80, 25, 150]
field dn: choice(f.DN) = 50 "DN"
field pn: choice(f[DN: dn].PN) = 16 "PN"
table z = f[DN: dn, PN: pn]
let k = z.K
field l: length = k in >0..2*k "Length"
field w: angle? in ..90"""


@pytest.mark.parametrize("inputs, k", [
    ({}, 110), ({"pn": "40"}, 111), ({"dn": 80, "pn": 25, "l": 300}, 150),
    ({"dn": 80}, "PN: '16' is not offered. Choose from 25."),
    ({"l": 0}, "Length: 0 is not possible, allowed is more than 0 and "
               "at most 220."),
    ({"l": 220.1}, "220.1 is not possible"), ({"w": 91}, "at most 90"),
    ({"w": 90}, 110),
])
def test_ranges_and_dependent_choices(inputs, k):
    if isinstance(k, int):
        assert resolve(FLANGE, inputs)[0]["k"] == k
    else:
        with pytest.raises(Refusal, match=re.escape(k)):
            resolve(FLANGE, inputs)


def test_fields_follow_the_inputs():
    def options(**e):
        return [f.get("options") or f.get("range")
                for f in fields(FLANGE, e)]

    assert options()[:3] == [[50, 80], [16, 40], {
        "min": 0, "max": 220, "min_excluded": True, "max_excluded": False}]
    assert options(dn=80)[1] == [25]
    assert options(dn=80, pn=25)[2]["max"] == 300
    # what cannot be computed is empty; the field itself stays
    assert options(dn=99)[:3] == [[50, 80], None, None]
    required = FLANGE.replace(" = 50 ", " ")
    assert [f["name"] for f in fields(required)] == ["dn", "pn", "l", "w"]


@pytest.mark.parametrize("line, message", [
    ("field q: text in 1..2", "take a range"),
    ("field q: length in ..", "a range is"),
    ('field q: length in "a"..3', "cannot read"), ("let a = f[dn:2]", "column"),
    ("let a = f[DN: 50, DN: 50]", "selected"), ("let a = f[dn]", "selected"),
    ('let a = f[DN: "50"]', "cannot look"), ("let a = f[X: 1]", "column"),
    ("field q: length in w..3", None), ("let a = [f.DN, f[DN: 50].K]", None),
])
def test_the_text_itself(line, message):
    text = FLANGE + "\n" + line
    if message is None:
        fields(text), resolve(text, {"q": 1} if " q:" in line else {})
        return
    with pytest.raises(TextError, match=f"Line 8: .*{message}"):
        resolve(text)


def test_a_mangled_text_never_crashes():
    bits = ["0", "1e308*10", "none", "[]", '"', "(", ")", ",", "=", "if",
            "sizes", "row", "first()", "tan(90)", "{b}", "field", " "]
    dice = random.Random(5)
    words = [m.span() for m in re.finditer(r"[\w.]+|[^\w\s]", SLEEVE)]
    for _ in range(3000):
        text = SLEEVE
        for a, b in sorted(dice.sample(words, 2), reverse=True):
            text = text[:a] + dice.choice(bits) + text[b:]
        try:
            fields(text)
            resolve(text)
        except PartParamError:
            pass


def test_only_the_standard_library():
    source = pathlib.Path(partparam.__file__).read_text(encoding="utf-8")
    assert set(re.findall(r"^(?:import|from) (\w+)", source, re.M)) == {
        "__future__", "ast", "contextvars", "functools", "json", "math",
        "operator", "re"}


def test_a_block_of_a_larger_text():
    text = 'part "P" {\n  param {\n    let a = 2\n  }\n  other {\n    x\n  }\n}'
    assert resolve(text)[0] == {"a": 2}
    with pytest.raises(TextError, match="brace"):
        resolve(text[:-1])
    with pytest.raises(TextError, match="Line 3: "):
        resolve(text.replace("2", "b"))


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
    start = time.monotonic()
    with pytest.raises(TextError):
        resolve(text)
    assert time.monotonic() - start < 2


@pytest.mark.parametrize("kind, value, fits", [
    ("length", 10 ** 400, False), ("length", float("nan"), False),
    ("length", True, False), ("length", 2.5, True), ("count", 2.5, False),
    ("count", 2.0, True), ("text", [1], False), ("text", "x", True),
    ("choice(25.0, 32)", "25", True), ("choice(25.0, 32)", "x", False),
])
def test_what_a_field_takes(kind, value, fits):
    text = f"field a: {kind}"
    if fits:
        resolve(text, {"a": value})
    else:
        with pytest.raises(Refusal):
            resolve(text, {"a": value})


def test_conformance():
    folder = pathlib.Path(partparam.__file__).parent / "conformance"
    r = subprocess.run([sys.executable, folder / "run.py"],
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
    values = partparam.resolve(text)[0]
    assert (list(values["b"]), values["c"]) == (["x//y"], 2)


def test_a_field_of_rows_that_cannot_be_read_yet():
    """Its columns are empty; a value given for it is no crash."""
    text = "let a = b\nfield t: rows(b: length in 0..a*2)"
    for inputs in ({}, {"t": [1]}, {"t": [[1]]}):
        f, = fields(text, inputs)
        assert (f["name"], f["type"], f["columns"]) == ("t", "rows", [])


def test_a_program_that_runs_line_by_line():
    """The pieces of SPEC.md, section 2."""
    text = "let n = 2\neach i in 1..n {\nput p# = i * 2 when i > 1\n}"
    nodes = partparam.tree([(nr, *line.partition(" ")[::2])
                            for nr, line in partparam.lines(text)])
    values, seen = {}, []

    def do(nr, word, rest):
        if word in partparam.STATEMENTS:
            partparam.statement(word, rest, values, {}, partparam.no_table, [])
            return
        rest, holds = partparam.split_when(rest, values)
        if holds:
            m = partparam.read(rf"({partparam.NAME}) = (.+)", word, rest)
            seen.append((nr, m[1], partparam.evaluate(m[2], values)))
    partparam.run(nodes, values, do)
    assert seen == [(3, "p2", 4)] and values == {"n": 2}
    with pytest.raises(TextError, match="more than one 'when'") as e:
        partparam.split_when("a when 1 when 2", {})
    assert e.value.line is None and e.value.at(4).line == 4


def test_the_work_of_all_layers_is_one_limit():
    @partparam.limited
    def swallows():
        try:
            partparam.work(partparam.MAX_WORK + 1, 7)
        except TextError:
            return "goes on"
    with pytest.raises(partparam.TooMuchWork, match="^Line 7: the text"):
        swallows()
    assert resolve("let a = 1")[0] == {"a": 1}      # the next starts at zero
