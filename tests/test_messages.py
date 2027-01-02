"""What an error says, and what it carries for a program."""
import inspect
import pickle
import re

import pytest

import partparam as pp

# not codes of an error: parts of a message
PARTS = {"line", "cell", "times_text", "too_long", "digits", "split"}


def test_every_code_has_a_message():
    source = inspect.getsource(pp)
    used = set(re.findall(r'code="(\w+)"', source))
    assert used - {"check"} == set(pp.MESSAGES) - PARTS
    assert set(re.findall(r'_Cannot\("(\w+)"\)', source)) == PARTS - {
        "line", "cell"}


@pytest.mark.parametrize("text, inputs, message", [
    ("let a = 1 / 0", {}, "Line 1: cannot compute '1 / 0' (division by zero)"),
    ('let a = "x" * 2', {},
     "Line 1: cannot compute '\"x\" * 2' (text cannot be multiplied)"),
    ("let a = round(1, 13)", {},
     "Line 1: cannot compute 'round(1, 13)' (at most 12 digits)"),
    ("let a = b.c", {}, "Line 1: no table 'b'"),
    ("let a = root(x for x in [3, 1])", {}, "Line 1: a root is "
     "root(expression for x in [from, to]), of numbers"),
    ("let a = root(1, 2)", {}, "Line 1: a root is "
     "root(expression for x in [from, to]), of numbers"),
    ('let a = split(3, ",")', {}, "Line 1: cannot compute 'split(3, \",\")' "
     "(split takes a text and the characters to cut at)"),
    ("lets a = 1", {}, "Line 1: 'lets' is not a statement"),
    ("field a: size", {}, "Line 1: 'size' is not a type: length, angle, "
                          "count, text, choice(...) or rows(...)"),
    ('check 1 > 2 : "{a:d}"', {}, "Line 1: '{a:d}' is not a placeholder: "
                                  "{name}, {name:g} or {name:.1f}"),
    ("field a: choice(1)", {"a": 2, "b": 1},
     "a: '2' is not offered. Choose from 1."),
    ("rows t (A, B) = [1, 2]\nfield a: choice(t[A: 9].B)", {"a": 1},
     "a: '1' is not offered. Nothing is."),
    ("field a: length", {}, "a is missing."),
    ("field a: length in ..5", {"a": 6},
     "a: 6 is not possible, allowed is at most 5."),
    ("let a = 1", {"x": 1, "y": 2}, "Unknown inputs: x, y"),
    ("let a = (1", {}, "Line 1: the statement does not end"),
    ("each i in 5 {\n}", {},
     "Line 1: 'each ... in' goes over rows, a list or 1..n"),
    ("each i in 1..201 {\n}", {},
     "Line 1: counting is from..to in whole numbers, at most 200"),
    ("let a = [1, 2][5]", {}, "Line 1: there is no entry 5"),
    ("let a = [x for x in 5]", {},
     "Line 1: 'for ... in' goes over rows or a list"),
    ("field t: rows(a: length)", {"t": "x"},
     "t, row 1, a: 'x' does not fit."),
    ("field t: rows(a: length)", {"t": [{}]}, "t, row 1, a is missing."),
    ("field t: rows(a: length)", {"t": "1 / 2"},
     "t, row 1: expected are a"),
    ("field t: rows(a: length)", {"t": "[{"}, "t: cannot read the list."),
    ("field t: rows(a: length)", {"t": 5},
     "t: these are no rows (at most 200)."),
])
def test_messages(text, inputs, message):
    with pytest.raises(pp.PartParamError) as e:
        pp.resolve(text, inputs)
    assert str(e.value) == message
    assert isinstance(e.value, pp.TextError) == message.startswith("Line ")
    if isinstance(e.value, pp.TextError):
        assert e.value.line == 1


@pytest.mark.parametrize("text, inputs, cls, code, line, field, params", [
    ("let a = 1\nlet a = b", {}, pp.TextError, "name", 2, None,
     {"name": "b"}),
    ("let a = round(1, 13)", {}, pp.TextError, "compute", 1, None,
     {"text": "round(1, 13)", "reason": "at most 12 digits",
      "reason_code": "digits"}),
    ('field a: length "Length"', {}, pp.Missing, "required", None, "a",
     {"label": "Length"}),
    ('field a: length in >0..5 "Length"', {"a": 6}, pp.Refusal, "range", None,
     "a", {"label": "Length", "value": 6, "min": 0, "max": 5,
           "min_excluded": True, "max_excluded": False}),
    ("field a: choice(1, 2)", {"a": 3}, pp.Refusal, "option", None, "a",
     {"label": "a", "value": "3", "options": [1, 2]}),
    ('field t: rows(a: length "A") "Taps"', {"t": "1; x"}, pp.Refusal,
     "value", None, "t", {"label": "Taps", "row": 2, "column": "a",
                          "column_label": "A", "value": "x"}),
    ("let a = 1", {"y": 1, "x": 1}, pp.Refusal, "unknown_input", None, None,
     {"names": ["x", "y"]}),
    ("check false : \"No.\"", {}, pp.Refusal, "check", None, None, {}),
    ("each i in 1..200 {\n" * 5 + "}\n" * 5, {}, pp.TooMuchWork, "work", 5,
     None, {}),
])
def test_what_an_error_carries(text, inputs, cls, code, line, field, params):
    with pytest.raises(pp.PartParamError) as e:
        pp.resolve(text, inputs)
    e = e.value
    assert (type(e), e.code, e.line, e.field, e.params) == (
        cls, code, line, field, params)
    assert e.kind == ("text" if isinstance(e, pp.TextError) else "refusal")
    assert str(e) == (f"Line {line}: " if line else "") + e.message
    copy = pickle.loads(pickle.dumps(e))
    assert (str(copy), vars(copy)) == (str(e), vars(e))


def test_another_language():
    """A table of one's own; what it lacks keeps its words."""
    french = {"line": "Ligne {line} : {message}",
              "cell": "{label}, rang {row}, {column_label}",
              "name": "« {name} » est inconnu",
              "required": "{label} manque.",
              "compute": "« {text} » ne se calcule pas ({reason})",
              "digits": "12 chiffres au plus",
              "unknown_input": lambda p: "Inconnu : " + ", ".join(p["names"])}
    for text, inputs, message in [
            ("let a = b", {}, "Ligne 1 : « b » est inconnu"),
            ("field t: rows(a: length)", {"t": [{}]}, "t, rang 1, a manque."),
            ("let a = round(1, 13)", {}, "Ligne 1 : « round(1, 13) » ne se "
             "calcule pas (12 chiffres au plus)"),
            ("let a = 1", {"x": 1}, "Inconnu : x"),
            ("let a = [1][2]", {}, "Ligne 1 : there is no entry 2"),
            ('check false : "No {x."', {}, None),
            ('check false : "As written."', {}, "As written.")]:
        with pytest.raises(pp.PartParamError) as e:
            pp.resolve(text, inputs)
        if message:
            assert pp.say(e.value, french) == message
        assert pp.say(e.value, pp.MESSAGES) == str(e.value)


def test_an_error_of_the_host():
    """Its table function speaks for itself; the line is added."""
    def table(name):
        raise pp.TextError(f"{name} {{is}} closed")

    with pytest.raises(pp.TextError) as e:
        pp.resolve("let a = 1\nlet b = T.A", {}, table)
    assert (str(e.value), e.value.code) == ("Line 2: T {is} closed", None)


def test_fields():
    a, b = pp.fields("field a: count? = 2 in 1..<9\nfield b: choice(1, 2)")
    assert a == {"name": "a", "type": "count", "optional": True, "default": 2,
                 "label": "a", "range": {"min": 1, "max": 9,
                                         "min_excluded": False,
                                         "max_excluded": True}}
    assert b["options"] == [1, 2]


def test_a_table_as_input():
    f, = pp.fields('field t: rows(a: angle "A", d: length?) "Taps"')
    assert (f["type"], f["label"]) == ("rows", "Taps")
    assert [(c["name"], c["type"], c["optional"]) for c in f["columns"]] == [
        ("a", "angle", False), ("d", "length", True)]


def test_an_open_block():
    with pytest.raises(pp.TextError, match="^A block lacks"):
        pp.resolve("when true {\nlet a = 1")
