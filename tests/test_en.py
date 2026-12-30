"""The English module: same results, and no German message gets through."""
import ast
import inspect

import pytest

import partparam
import partparam_en as pp

# used by other layers of the application partparam.py comes from; no
# PartParam text reaches them
NOT_PARTPARAM = {"bedingt", "zahl", "punkt"}


def messages():
    """Every message partparam.py raises itself, with ``DUMMY`` for a value."""
    tree = ast.parse(inspect.getsource(partparam))
    for f in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
        if f.name in NOT_PARTPARAM:
            continue
        for n in ast.walk(f):
            if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) \
                    and n.exc.args and isinstance(
                        a := n.exc.args[0], (ast.Constant, ast.JoinedStr,
                                             ast.BinOp)):
                parts = [a.left, a.right] if isinstance(a, ast.BinOp) else [a]
                yield n.lineno, "".join(
                    v.value if isinstance(v, ast.Constant) else "DUMMY"
                    for p in parts for v in (
                        p.values if isinstance(p, ast.JoinedStr) else [p]))


def test_every_message_has_an_english_one():
    found = list(messages())
    assert len(found) > 35
    for line, m in found:
        tries = [m.replace("DUMMY", d) for d in ("7", "nichts", "")]
        assert any(pp.english(t) != t for t in tries), (line, m)


@pytest.mark.parametrize("text, inputs, message", [
    ("let a = 1 / 0", {}, "Line 1: cannot compute '1 / 0' (division by zero)"),
    ('let a = "x" * 2', {},
     "Line 1: cannot compute '\"x\" * 2' (text cannot be multiplied)"),
    ("let a = round(1, 13)", {},
     "Line 1: cannot compute 'round(1, 13)' (at most 12 digits)"),
    ("let a = b.c", {}, "Line 1: no table 'b'"),
    ("lets a = 1", {}, "Line 1: 'lets' is not a statement"),
    ("field a: size", {}, "Line 1: 'size' is not a type: length, angle, "
                          "count, text or choice(...)"),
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
])
def test_messages(text, inputs, message):
    with pytest.raises(pp.PartParamError) as e:
        pp.resolve(text, inputs)
    assert str(e.value) == message
    assert isinstance(e.value, pp.TextError) == message.startswith("Line ")
    if isinstance(e.value, pp.TextError):
        assert e.value.line == 1


def test_the_words_of_the_author_stay():
    """A ``check`` may be written in any language, also in this one."""
    with pytest.raises(pp.Refusal, match="^Die Wand fehlt.$"):
        pp.resolve('check false : "Die Wand fehlt."')


def test_fields():
    a, b = pp.fields("field a: count? = 2 in 1..<9\nfield b: choice(1, 2)")
    assert a == {"name": "a", "type": "count", "optional": True, "default": 2,
                 "label": "a", "range": {"min": 1, "max": 9,
                                         "min_excluded": False,
                                         "max_excluded": True}}
    assert b["options"] == [1, 2]
