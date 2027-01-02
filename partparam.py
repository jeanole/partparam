"""PartParam: inputs and tables become values.

Fields, tables, formulas and rules of a parametric part, as text. This layer
knows nothing of shape and drawing; its result are names with values for
others to compute with. :func:`resolve` runs a text, :func:`fields` names its
inputs::

    values, warnings = resolve(text, {"dn": 25})
    inputs = fields(text)

Expressions are taken apart with :mod:`ast` and computed node by node, never
with ``eval``: a text can compute and select, but calls nothing that is not in
:data:`FUNCTIONS`.

A program that has statements of its own beside these uses the same pieces
one by one; SPEC.md, section 2, lists them.
"""
from __future__ import annotations

import ast
import functools
import json
import math
import operator
import re
from contextvars import ContextVar

MAX_LINES = 600
MAX_CHARS = 20000           # of one statement
SHORT = 200                 # characters: up to here an expression stays parsed
MAX_LIST = 20_000           # entries with those of sublists, characters
MAX_LENGTH = 5000           # of a text, of a list
MAX_OPTIONS = 500
MAX_NUMBER = 1e15
MAX_STEPS = 100_000         # of one expression: nodes and values moved
ROOT_STEPS = 512            # in which root() looks for a change of sign
MAX_ROWS = 200              # of a field ``rows(...)``
MAX_RUNS = 20_000           # statements in all ``each`` together
MAX_WORK = 600_000          # everything together, see work()

TYPES = ("length", "angle", "count", "text", "choice", "rows")


# --------------------------------------------------------------- messages


def _short(x) -> str:
    return f"{x:.10g}" if isinstance(x, float) else str(x)[:40]


def _say_option(p: dict) -> str:
    offered = ", ".join(map(_short, p["options"][:12]))
    if len(p["options"]) > 12:
        offered += ", …"
    return f"{p['label']}: '{p['value']}' is not offered. " + (
        f"Choose from {offered}." if offered else "Nothing is.")


def _say_range(p: dict) -> str:
    allowed = " and ".join(
        f"{word} {x:.10g}" for x, word in (
            (p["min"], "more than" if p["min_excluded"] else "at least"),
            (p["max"], "less than" if p["max_excluded"] else "at most"))
        if x is not None)
    return (f"{p['label']}: {p['value']:.10g} is not possible, allowed is "
            f"{allowed}.")


# code -> what it says: a format string over the error's ``params``, or a
# function of them. For another language say() takes a table of its own; a
# program that speaks only that one puts its texts in here.
MESSAGES = {
    # not codes: how a message names its line, and a cell of a field rows(...)
    "line": "Line {line}: {message}",
    "cell": "{label}, row {row}, {column_label}",
    # the inputs do not fit (Refusal); also "check", with the author's words
    "required": "{label} is missing.",
    "option": _say_option,
    "value": "{label}: {value!r} does not fit.",
    "range": _say_range,
    "rows_text": "{label}: cannot read the list.",
    "rows": "{label}: these are no rows (at most {limit}).",
    "row": lambda p: (f"{p['label']}, row {p['row']}: expected are "
                      + " / ".join(p["columns"])),
    "unknown_input": lambda p: "Unknown inputs: " + ", ".join(p["names"]),
    # the text is wrong (TextError): its lines and blocks
    "text_long": "The text has more than {limit} lines.",
    "statement_long": "more than {limit} characters",
    "statement_open": "the statement does not end",
    "after_end": "after the end of the part",
    "block_expected": "expected a block, 'param {{'",
    "part_open": "The part lacks a closing brace.",
    "block_open": "A block lacks its closing brace.",
    "statement": "'{word}' is not a statement",
    "syntax": "cannot read '{text}'",
    "two_when": "more than one 'when'",
    "each": "'each ... in' goes over rows, a list or 1..n",
    "each_count": "counting is from..to in whole numbers, at most {limit}",
    "repetitions": "too many repetitions",
    "work": "the text computes too much: too many repetitions, also nested "
            "ones",
    # tables
    "table": "no table '{name}'",
    "table_expected": "'{text}' is not a table",
    "table_unreadable": "cannot read the table '{name}' ({reason})",
    "table_add": "'{name}' is not a table made by add",
    "table_full": "'{name}' has at most {limit} rows",
    "table_row": "row {row} of '{name}' does not have {count} values",
    "column": "the table has no column '{column}'",
    "key": "cannot look for {value!r} in the column '{column}'",
    "select": "a row is selected by table[Column: value, ...]",
    # expressions
    "name": "'{name}' is not known",
    "expression": "'{text}' is not an expression",
    "not_allowed": "not allowed in an expression",
    "comparison": "this comparison is not allowed",
    "compute": "cannot compute '{text}' ({reason})",
    "for": "'for ... in' goes over rows or a list",
    "entry": "there is no entry {index}",
    "list_nested": "a list is nested too deeply",
    "expression_long": "the expression takes too long",
    "number": "not a finite number up to 1e15",
    # why something cannot be computed: ``reason_code`` of "compute"
    "times_text": "text cannot be multiplied",
    "too_long": "too long",
    "digits": "at most 12 digits",
    "root": "a root is root(expression for x in [from, to]), of numbers",
    "split": "split takes a text and the characters to cut at",
    # the messages of check and warn
    "placeholder": "'{text}' is not a placeholder: {{name}}, {{name:g}} or "
                   "{{name:.1f}}",
    "placeholder_value": "'{name}' is not a single value",
    "placeholder_format": "'{text}' does not fit the value",
    "message_long": "the message is too long",
    # fields
    "type": "'{type}' is not a type: length, angle, count, text, "
            "choice(...) or rows(...)",
    "rows_nested": "a row has no rows in it",
    "range_type": "only length, angle and count take a range",
    "range_form": "a range is 'in 50..150', 'in >0..' or 'in ..150', made of "
                  "numbers",
    "choice_long": "the choice is too long",
    "choice_values": "a choice consists of numbers and texts",
    "choice_full": "a choice has at most {limit} values",
}


def _say(code: str, params: dict, messages: dict) -> str:
    p = params
    if "column_label" in p:
        p = {**p, "label": messages["cell"].format(**p)}
    if p.get("reason_code"):
        p = {**p, "reason": messages[p["reason_code"]]}
    text = messages[code]
    return text(p) if callable(text) else text.format(**p)


def say(error: "PartParamError", messages: dict) -> str:
    """``str(error)`` in the words of ``messages``, a table like
    :data:`MESSAGES`. What has no code there, as the author's own message of a
    ``check``, stays as it is."""
    out = _say(error.code, error.params, messages) \
        if error.code in messages else error.message
    return out if error.line is None else messages["line"].format(
        line=error.line, message=out)


class PartParamError(ValueError):
    """No values: see its two kinds.

    ``code`` says what is wrong and stays the same whatever the words are,
    ``params`` are the values in the message, ``line`` is the line a wrong
    text names, ``field`` the input a refusal is about; each may be ``None``.
    ``message`` is ``str(error)`` without the line.
    """

    kind = None

    def __init__(self, message: str | None = None, *, code=None, line=None,
                 field=None, **params):
        super().__init__(_say(code, params, MESSAGES) if message is None
                         else message)
        self.code, self.params = code, params
        self.line, self.field = line, field

    @property
    def message(self) -> str:
        return str(self.args[0])

    def __str__(self) -> str:
        return self.message if self.line is None else MESSAGES[
            "line"].format(line=self.line, message=self.message)

    def at(self, line: int) -> "PartParamError":
        """This error, on ``line`` unless it already has one."""
        self.line = line if self.line is None else self.line
        return self


class Refusal(PartParamError):
    """The text is sound, these inputs do not fit."""

    kind = "refusal"


class Missing(Refusal):
    """An input without a default was left empty."""


class TextError(PartParamError):
    """The text itself is wrong."""

    kind = "text"


class TooMuchWork(TextError):
    """All the text computes together is too much."""


class _Cannot(ValueError):
    """A function or operator that refuses its values."""

    def __init__(self, code: str):
        super().__init__(MESSAGES[code])
        self.code = code


# ------------------------------------------------------ how much is computed


class _Counter:
    def __init__(self):
        self.done, self.line, self.error = 0, 0, None


_COUNTER: ContextVar[_Counter | None] = ContextVar("work", default=None)


def work(n: float, line: int | None = None) -> None:
    """``n`` units of work (about microseconds, but counted and not timed: the
    same text runs everywhere or nowhere). Everything that can be repeated
    counts -- each pass of an ``each``, also an empty one, each statement, each
    step of an expression --, over all layers together. ``line`` is the one
    doing it."""
    c = _COUNTER.get()
    if c is None:
        return
    if line:
        c.line = line
    c.done += n
    if c.done > MAX_WORK:
        c.error = c.error or TooMuchWork(code="work", line=c.line or None)
        raise c.error


def limited(f):
    """``f`` and all it calls share :data:`MAX_WORK`. Once that is used up it
    is the error, whatever caught it on the way."""
    @functools.wraps(f)
    def g(*a, **k):
        if _COUNTER.get() is not None:
            return f(*a, **k)
        c = _Counter()
        token = _COUNTER.set(c)
        try:
            out = f(*a, **k)
        except PartParamError:
            if c.error is None:
                raise
        finally:
            _COUNTER.reset(token)
        if c.error is not None:
            raise TooMuchWork(code="work", line=c.error.line) from None
        return out
    return g


class Table(list):
    """Rows (``dict``) with their columns, known also when there is no row."""

    def __init__(self, rows, columns=None, kinds=None):
        super().__init__(rows)
        self.kinds = kinds or {}    # column -> length, angle, count
        self.columns = list(self[0] if columns is None and self
                            else columns or ())

    def column(self, name: str) -> list:
        if name not in self.columns and (self or self.columns):
            raise TextError(code="column", column=name)
        return [z[name] for z in self]

    def where(self, keys: dict) -> "Table":
        """The rows in which every key matches."""
        out = self
        for name, value in keys.items():
            cells = [x for x in self.column(name) if x is not None]
            if isinstance(value, (list, dict)) or value is not None and cells \
                    and not any(isinstance(x, str) == isinstance(value, str)
                                for x in cells):
                raise TextError(code="key", column=name,
                                value=str(value)[:40])
            out = [z for z in out if z[name] == value]
        return Table(out, self.columns)


# ------------------------------------------------------------- expressions


def _times(a, b):
    if isinstance(a, str) or isinstance(b, str):
        raise _Cannot("times_text")
    return float(a) * float(b)


def _in(a, b):
    return any(a is x or a == x for x in b)


def _plus(a, b):
    out = a + b
    if isinstance(out, (str, list)) and len(out) > MAX_LENGTH:
        raise _Cannot("too_long")
    return out


def _list(values) -> list:
    """Lists of lists at most: nested deeper, one could double with every
    line."""
    if any(isinstance(y, list) for x in values if isinstance(x, list)
           for y in x):
        raise TextError(code="list_nested")
    if _size(values) > MAX_LIST:
        raise _Cannot("too_long")
    return values


def _size(x) -> int:
    """How much hangs on a value: characters, entries with those of a list
    among them."""
    if isinstance(x, str):
        return len(x)
    if isinstance(x, list):
        return len(x) + sum(len(y) for y in x if isinstance(y, (list, str)))
    return 0


def _number(x):
    """``"33"`` as a number, ``none`` for a word."""
    try:
        return None if x is None else float(str(x).replace(",", "."))
    except ValueError:
        return None


def _round(x, digits=0):
    if digits != int(digits) or abs(digits) > 12:
        raise _Cannot("digits")
    # without digits a whole number, as one written in the text
    return round(x, int(digits)) if digits else round(x)


def _finite(x) -> bool:
    """A number to compute with (``nan`` is none either)."""
    return abs(x) <= MAX_NUMBER


_OPERATORS = {ast.Add: _plus, ast.Sub: operator.sub, ast.Mult: _times,
              ast.Div: operator.truediv}
_COMPARE = {ast.Lt: operator.lt, ast.LtE: operator.le,
            ast.Gt: operator.gt, ast.GtE: operator.ge,
            ast.Eq: operator.eq, ast.NotEq: operator.ne,
            ast.In: _in, ast.NotIn: lambda a, b: not _in(a, b)}
_CONSTANTS = {"none": None, "true": True, "false": False}


def _join(separator, values) -> str:
    out = str(separator).join(
        f"{x + 0.0:g}" if isinstance(x, float) else str(x) for x in values)
    if len(out) > MAX_LENGTH:
        raise _Cannot("too_long")
    return out


def _split(text, separators) -> list:
    """The pieces of ``text`` between any of the characters ``separators``,
    without blanks around them; an empty piece is left out."""
    if text is None:
        return []
    if not isinstance(text, str) or not isinstance(separators, str) \
            or not separators:
        raise _Cannot("split")
    out = [x.strip() for x in
           re.split("[" + re.escape(separators) + "]", text)]
    out = [x for x in out if x]
    if len(out) > MAX_LENGTH:
        raise _Cannot("too_long")
    return out


# what a text may call; angles in degrees
FUNCTIONS = {
    "sin": lambda w: math.sin(math.radians(w)),
    "cos": lambda w: math.cos(math.radians(w)),
    "tan": lambda w: math.tan(math.radians(w)),
    "atan": lambda x: math.degrees(math.atan(x)),
    "asin": lambda x: math.degrees(math.asin(x)),
    "acos": lambda x: math.degrees(math.acos(x)),
    "atan2": lambda y, x: math.degrees(math.atan2(y, x)),
    "sqrt": math.sqrt, "abs": abs, "min": min, "max": max, "round": _round,
    "first": lambda *a: next((x for x in a if x is not None), None),
    "floor": math.floor, "ceil": math.ceil, "len": len, "any": any, "all": all, "sum": sum,
    "join": _join, "split": _split,
    # a cell that may also hold words: "33" or "centre"
    "number": _number,
}


def _external(n, values: dict) -> str | None:
    """``a.b.c`` as the name of a table from outside; ``None`` where ``a`` is
    a value of the text."""
    names = []
    while type(n) is ast.Attribute:
        names.append(n.attr)
        n = n.value
    if type(n) is not ast.Name or n.id in values or n.id in _CONSTANTS:
        return None
    return ".".join([n.id, *reversed(names)])


def _fetch(name: str, table) -> Table:
    try:
        t = table(name)
        return t if isinstance(t, Table) else Table(t)
    except PartParamError:
        raise
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        raise TextError(code="table_unreadable", name=name,
                        reason=str(e)) from None


def evaluate(expression: str, values: dict, table=None):
    """The value of ``expression`` with the names in ``values``; with
    ``table`` also from tables outside."""

    steps, copies = 0, 0

    def r(n):
        nonlocal steps
        x = _r(n)
        steps += 1 + _size(x)
        if steps > MAX_STEPS:
            raise TextError(code="expression_long")
        if isinstance(x, (int, float)) and not _finite(x):
            raise TextError(code="number")
        return x

    def select(n):
        """``T[A: x, B: y]``: the matching rows of a table."""
        nonlocal steps
        name = table and _external(n.value, values)
        t = _fetch(name, table) if name else r(n.value)
        s = n.slice
        if not isinstance(t, Table) or type(s) in (
                ast.Constant, ast.UnaryOp) or type(s) is ast.Slice and type(
                s.lower) in (type(None), ast.Constant):
            return t, None              # taps[0], taps[:1]
        keys = {}
        for s in n.slice.elts if type(n.slice) is ast.Tuple else [n.slice]:
            if type(s) is not ast.Slice or type(s.lower) is not ast.Name \
                    or s.upper is None or s.step or s.lower.id in keys:
                raise TextError(code="select")
            keys[s.lower.id] = r(s.upper)
        steps += len(t) * len(keys)
        return t, t.where(keys)

    def over(elt, loops) -> list:
        """``cos(t.angle) for t in taps if t.nr > 1``: one value per row."""
        nonlocal values, copies
        if not loops:
            return [r(elt)]
        g, outside, out = loops[0], values, []
        if type(g.target) is not ast.Name or g.is_async:
            raise TextError(code="not_allowed")
        rows = r(g.iter)
        if not isinstance(rows, list):
            raise TextError(code="for")
        copies += len(rows) * len(outside)
        for z in rows:
            values = {**outside, g.target.id: z}
            if all(r(x) for x in g.ifs):
                out += over(elt, loops[1:])
        values = outside
        return out

    def root(args):
        """``root(f(x) for x in [a, b] if cond)``: the smallest ``x`` from a
        to b at which ``f`` is zero, ``none`` without one. Found between two
        of the :data:`ROOT_STEPS` steps, at both of which ``cond`` holds."""
        nonlocal values, copies
        g = args[0].generators[0] if len(args) == 1 and type(
            args[0]) is ast.GeneratorExp else None
        if g is None or len(args[0].generators) > 1 \
                or type(g.target) is not ast.Name or g.is_async:
            raise TextError(code="root")
        ends = r(g.iter)
        if not isinstance(ends, list) or len(ends) != 2 or any(
                isinstance(x, bool) or not isinstance(x, (int, float))
                for x in ends) or ends[0] > ends[1]:
            raise TextError(code="root")
        outside, (a, b) = values, ends

        def f(x):
            nonlocal values, copies
            copies += len(outside)
            values = {**outside, g.target.id: x}
            if not all(r(c) for c in g.ifs):
                return None
            y = r(args[0].elt)
            if isinstance(y, bool) or not isinstance(y, (int, float)):
                raise TextError(code="root")
            return y

        def zero(x):
            """``f`` alone: between two steps the condition is not asked."""
            nonlocal values
            values = {**outside, g.target.id: x}
            return r(args[0].elt)

        try:
            left = None
            for i in range(ROOT_STEPS + 1):
                x = a + (b - a) * i / ROOT_STEPS
                y = f(x)
                if y == 0:
                    return float(x)
                if y is not None and left and (left[1] < 0) != (y < 0):
                    lo, hi = left[0], x
                    while lo < (m := (lo + hi) / 2) < hi:
                        v = zero(m)
                        if v == 0:
                            return m
                        lo, hi = (m, hi) if (v < 0) == (left[1] < 0) \
                            else (lo, m)
                    return m
                left = None if y is None else (x, y)
                if a == b:
                    break
            return None
        finally:
            values = outside

    def _r(n):
        k = type(n)
        if k is ast.Constant and isinstance(n.value, (int, float, str)):
            return n.value
        if k is ast.Name:
            if n.id in _CONSTANTS:
                return _CONSTANTS[n.id]
            if n.id not in values:
                if n.id == "pi":        # unless the text has its own
                    return math.pi
                raise TextError(code="name", name=n.id)
            return values[n.id]
        if k is ast.Attribute:
            name = table and _external(n.value, values)
            z = _fetch(name, table) if name else r(n.value)
            if z is None:
                return None
            if isinstance(z, Table):
                return z.column(n.attr)
            if not isinstance(z, dict) or n.attr not in z:
                raise TextError(code="column", column=n.attr)
            return z[n.attr]
        if k is ast.List:
            return _list([r(x) for x in n.elts])
        if k is ast.BinOp and type(n.op) in _OPERATORS:
            return _OPERATORS[type(n.op)](r(n.left), r(n.right))
        if k is ast.UnaryOp and isinstance(n.op, ast.Not):
            return not r(n.operand)
        if k is ast.UnaryOp and isinstance(n.op, ast.USub):
            return -r(n.operand)
        if k is ast.BoolOp:
            is_or = isinstance(n.op, ast.Or)
            v = None
            for x in n.values:
                v = r(x)
                if bool(v) == is_or:
                    break
            return v
        if k is ast.IfExp:
            return r(n.body) if r(n.test) else r(n.orelse)
        if k is ast.Compare:
            left = r(n.left)
            for op, c in zip(n.ops, n.comparators):
                right = r(c)
                if type(op) not in _COMPARE:
                    raise TextError(code="comparison")
                if not _COMPARE[type(op)](left, right):
                    return False
                left = right
            return True
        if k is ast.Subscript:
            value, rows = select(n)
            s = n.slice
            if rows is not None:
                return rows
            if type(s) is not ast.Slice:
                if not isinstance(value, list):
                    raise TextError(code="not_allowed")
                if not -len(value) <= (i := r(s)) < len(value):
                    raise TextError(code="entry", index=i)
                return value[i]
            if s.step:
                raise TextError(code="not_allowed")
            out = value[r(s.lower) if s.lower else None:
                        r(s.upper) if s.upper else None]
            return (Table(out, value.columns, value.kinds)
                    if isinstance(value, Table) else out)
        if k in (ast.GeneratorExp, ast.ListComp):
            out, g = _list(over(n.elt, n.generators)), n.generators[0]
            # only selected: the rows stay rows of a table
            if len(n.generators) == 1 and type(n.elt) is ast.Name \
                    and n.elt.id == g.target.id and isinstance(
                        t := r(g.iter), Table):
                return Table(out, t.columns, t.kinds)
            return out
        if k is ast.Call and isinstance(n.func, ast.Name) \
                and n.func.id == "root" and not n.keywords:
            return root(n.args)
        if k is ast.Call and isinstance(n.func, ast.Name) \
                and n.func.id in FUNCTIONS and not n.keywords:
            return FUNCTIONS[n.func.id](*map(r, n.args))
        raise TextError(code="not_allowed")

    work(10 + len(expression) / 4)
    try:
        value = r(_parsed(expression.strip()))
    except PartParamError:
        raise
    except (SyntaxError, RecursionError, MemoryError):
        raise TextError(code="expression",
                        text=expression.strip()) from None
    except (TypeError, ValueError, ArithmeticError, KeyError) as e:
        raise TextError(code="compute", text=expression.strip(),
                        reason=str(e),
                        reason_code=getattr(e, "code", None)) from None
    finally:
        # what an error cut short was done all the same
        c = _COUNTER.get()
        if c is not None:
            c.done += steps + copies / 50
    return value


def _parsed(expression: str):
    # a parsed expression takes about a hundred times its text: only a short
    # one is kept, as those of a real part are
    return (_kept if len(expression) <= SHORT else _kept.__wrapped__)(
        expression)


@functools.lru_cache(1024)
def _kept(expression: str):
    return ast.parse(expression, mode="eval").body


def fill_in(text: str, values: dict) -> str:
    """``{name}`` and ``{name:.1f}`` replaced by the values."""

    def value(m):
        x = values
        for n in m[1].split("."):       # also {t.angle:g} of a row
            if not isinstance(x, dict) or n not in x:
                raise TextError(code="name", name=m[1])
            x = x[n]
        if isinstance(x, (list, dict)):
            raise TextError(code="placeholder_value", name=m[1])
        try:
            return format(0.0 if isinstance(x, float) and x == 0 else x,
                          m[2] or "")
        except (TypeError, ValueError):
            raise TextError(code="placeholder_format", text=m[0]) from None

    work(5 + len(text) / 20)
    place = r"\{(\w+(?:\.\w+)?)(?::(\.?\d?[gf]))?\}"
    if m := re.search(r"\{[^}]*\}?|\}", re.sub(place, "", text)):
        raise TextError(code="placeholder", text=m[0])
    out = re.sub(place, value, text)
    if len(out) > MAX_LENGTH:
        raise TextError(code="message_long")
    return out


# --------------------------------------------------------------- statements


def split(line: str, separator: str) -> list:
    """``line`` cut at each ``separator`` that stands neither in brackets nor
    in quotes."""
    out, depth, quoted, start, i = [], 0, False, 0, 0
    while i < len(line):
        c = line[i]
        if c == '"':
            quoted = not quoted
        elif not quoted and c in "([{":
            depth += 1
        elif not quoted and c in ")]}":
            depth -= 1
        if not quoted and not depth and line.startswith(separator, i):
            out.append(line[start:i])
            i += len(separator)
            start = i
            continue
        i += 1
    return out + [line[start:]]


def split_when(rest: str, values: dict) -> tuple:
    """``(statement, whether it holds)`` of ``... when <condition>``."""
    parts = split(rest, " when ")
    if len(parts) > 2:
        raise TextError(code="two_when")
    return parts[0].strip(), (len(parts) == 1
                              or bool(evaluate(parts[1], values)))


def read(pattern: str, word: str, rest: str):
    """``rest`` taken apart by the pattern of its statement."""
    m = re.fullmatch(pattern, rest)
    if not m:
        raise TextError(code="syntax", text=f"{word} {rest}")
    return m


NAME = r"[A-Za-z_][A-Za-z0-9_]*"
STATEMENTS = {
    "field": (rf"({NAME}): (\w+)(?:\((.+?)\))?(\?)?(?: = (.+?))?"
              r'(?: "([^"]*)")?'),
    "rows": rf"({NAME}) \(([\w, ]+)\) = (.+)",
    "let": rf"({NAME})(?:: (length|angle|count))? = (.+)",
    "add": rf"({NAME}) \((.*)\)",
    "table": rf"({NAME}) = ([\w.]+\[.+\])",
    "check": r'(.+) : "([^"]*)"',
    "warn": r'(.+) : "([^"]*)"',
}
# blocks in a block: their statements once per row, or only if it holds
BLOCKS = {
    "each": rf"({NAME}) in (.+) \{{",
    "when": r"(.+) \{",
}


def field(rest: str, values: dict, table) -> dict:
    """What :func:`fields` says of one ``field``."""
    head = rest.find(": rows(")
    if '"' not in rest[:head] and head > 0:     # has brackets of its own
        start = head + len(": rows")
        end, depth = start, 0
        for t in re.finditer(r'"[^"]*"|[()]', rest[start:]):
            depth += {"(": 1, ")": -1}.get(t[0], 0)
            if not depth:
                end = start + t.start()
                break
        columns = rest[start + 1:end]
        rest, limits = f"{rest[:start]}(){rest[end + 1:]}", None
        m = read(STATEMENTS["field"].replace("(.+?)", "()", 1), "field", rest)
        name, type_, _options, optional, default, label = m.groups()
        options = columns
    else:
        rest, limits = _range(rest, values, table)
        m = read(STATEMENTS["field"], "field", rest)
        name, type_, options, optional, default, label = m.groups()
    if type_ not in TYPES or (type_ in ("choice", "rows")) != bool(options):
        raise TextError(code="type", type=type_)
    if limits and type_ in ("text", "choice", "rows"):
        raise TextError(code="range_type")
    f = {"name": name, "type": type_, "optional": bool(optional),
         "default": evaluate(default, values, table) if default else None,
         "label": label or name}
    if type_ == "rows":
        f["optional"] = False
        f["columns"] = [field(x.strip(), values, table)
                        for x in split(options, ",")]
        if any(x["type"] == "rows" for x in f["columns"]):
            raise TextError(code="rows_nested")
    elif options:
        f["options"] = _options_of(options, values, table)
    if limits:
        f["range"] = limits
    return f


def _range(rest: str, values: dict, table) -> tuple:
    """``(rest without it, range)`` of ``... in 50..150``; with ``>`` or ``<``
    the end itself is excluded, one side may be missing::

        {min, max, min_excluded, max_excluded}
    """
    front, *back = split(rest, " in ")
    m = back and re.fullmatch(
        r'(>?)([^"]*?)\.\.(<?)([^"]*?)( "[^"]*")?', back[-1])
    if not m:
        return rest, None
    ends = [evaluate(x, values, table) if x.strip() else None
            for x in (m[2], m[4])]
    if not (m[2].strip() or m[4].strip()) or any(
            x is not None and (isinstance(x, bool)
                               or not isinstance(x, (int, float)))
            for x in ends):
        raise TextError(code="range_form")
    return (" in ".join([front, *back[:-1]]) + (m[5] or ""),
            {"min": ends[0], "max": ends[1],
             "min_excluded": bool(m[1]), "max_excluded": bool(m[3])})


def _in_range(limits: dict, value) -> bool:
    lo, hi = limits["min"], limits["max"]
    return (lo is None or value > lo
            or value == lo and not limits["min_excluded"]) and (
        hi is None or value < hi
        or value == hi and not limits["max_excluded"])


def _options_of(options: str, values: dict, table) -> list:
    """The values of a choice, each once: single ones, whole columns among
    them. Empty where no row matches the inputs before."""
    out = []
    for part in split(options, ","):
        x = evaluate(part, values, table)
        out += x if isinstance(x, list) else [x]
        if len(out) > MAX_LIST:
            raise TextError(code="choice_long")
    if not all(isinstance(x, (int, float, str)) for x in out):
        raise TextError(code="choice_values")
    out = list(dict.fromkeys(out))
    if len(out) > MAX_OPTIONS:
        raise TextError(code="choice_full", limit=MAX_OPTIONS)
    return out


def _own_table(m, values: dict) -> Table:
    """The table of a ``rows``."""
    columns = [c.strip() for c in m[2].split(",")]
    rows = evaluate(f"[{m[3]}]", values)
    for i, z in enumerate(rows, 1):
        if not isinstance(z, list) or len(z) != len(columns):
            raise TextError(code="table_row", row=i, name=m[1],
                            count=len(columns))
    return Table((dict(zip(columns, z)) for z in rows), columns)


def _value(f: dict, inputs: dict, cell: dict | None = None):
    """The value of a field: the input, else its default. ``cell`` says where
    it stands, for a column of a field ``rows(...)``."""
    where = cell or {"field": f["name"], "label": f["label"]}
    value = inputs.get(f["name"])
    if value is None:
        value = f["default"]
    if value is None:
        if not f["optional"]:
            raise Missing(code="required", **where)
        return None
    if f["type"] == "rows":
        return _input_rows(f, value)
    if f["type"] == "choice":
        # a form gives text, a table a number
        for x in f["options"]:
            if x == value or str(x) == str(value) or same_number(x, value):
                return x
        raise Refusal(code="option", value=_short(value),
                      options=f["options"], **where)
    if f["type"] == "text":
        fits = isinstance(value, str)
    else:
        fits = isinstance(value, (int, float)) \
            and not isinstance(value, bool) and _finite(value) \
            and (f["type"] != "count" or value == int(value))
    if not fits:
        raise Refusal(code="value", value=str(value)[:40], **where)
    if "range" in f and not _in_range(f["range"], value):
        raise Refusal(code="range", value=value, **f["range"], **where)
    return value


def _input_rows(f: dict, value) -> Table:
    """The rows of a field ``rows(...)``: ``[{column: value}, ...]``, lists in
    the order of the columns, or text, "0/45; 90/30" or a list as JSON. Each
    gets its number as ``nr``."""
    where = {"field": f["name"], "label": f["label"]}
    if isinstance(value, str) and value.lstrip().startswith("["):
        try:
            value = json.loads(value)
        except ValueError:
            raise Refusal(code="rows_text", **where) from None
    if isinstance(value, str):
        value = [[z.strip() for z in x.split("/")]
                 for x in value.split(";") if x.strip()]
    if not isinstance(value, list) or len(value) > MAX_ROWS:
        raise Refusal(code="rows", limit=MAX_ROWS, **where)
    columns, out = f["columns"], []
    for nr, z in enumerate(value, 1):
        if isinstance(z, list):
            z = dict(zip((c["name"] for c in columns), z)) \
                if len(z) <= len(columns) else None
        if not isinstance(z, dict) or \
                set(z) - {c["name"] for c in columns} - {"nr"}:
            raise Refusal(code="row", row=nr,
                          columns=[c["label"] for c in columns], **where)
        row = {"nr": nr}
        for c in columns:
            x = z.get(c["name"])
            if isinstance(x, str) and c["type"] in ("length", "angle",
                                                    "count"):
                try:
                    x = float(x.replace(",", ".")) if x else None
                    if c["type"] == "count" and x is not None and _finite(
                            x) and x == int(x):
                        x = int(x)
                except ValueError:
                    pass                # _value says so in a moment
            row[c["name"]] = _value(
                c, {c["name"]: None if x == "" else x},
                {**where, "row": nr, "column": c["name"],
                 "column_label": c["label"]})
        out.append(row)
    return Table(out, ["nr", *(c["name"] for c in columns)],
                 {c["name"]: c["type"] for c in columns})


def same_number(x, text) -> bool:
    """Whether ``"25"`` from a form is the 25.0 of a table."""
    try:
        return isinstance(x, (int, float)) and isinstance(text, str) \
            and x == float(text)
    except ValueError:
        return False


def statement(word: str, rest: str, values: dict, inputs: dict, table,
              warnings: list) -> None:
    """Run one statement; what it gives goes into ``values``."""
    if word == "field":
        f = field(rest, values, table)
        values[f["name"]] = _value(f, inputs)
        return
    m = read(STATEMENTS[word], word, rest)
    if word == "rows":
        values[m[1]] = _own_table(m, values)
    elif word == "let":
        values[m[1]] = evaluate(m[3], values, table)
    elif word == "add":
        _add(m, values, table)
    elif word == "table":
        rows = evaluate(m[2], values, table)
        if not isinstance(rows, Table):
            raise TextError(code="table_expected", text=m[2])
        values[m[1]] = rows[0] if rows else None
    elif not evaluate(m[1], values, table):
        message = fill_in(m[2], values)
        if word == "check":
            raise Refusal(message, code="check")
        warnings.append(message)


def _add(m, values: dict, table) -> None:
    """``add taps (angle: angle = w, depth: d)``: one row more."""
    work(sum(map(len, values.get(m[1]) or ())) / 10
         if isinstance(values.get(m[1]), Table) else 0)
    row, kinds = {}, {}
    for part in split(m[2], ","):
        name, _, expression = part.partition(":")
        if kind := re.match(r" *(length|angle|count) = ", expression):
            kinds[name.strip()] = kind[1]
            expression = expression[kind.end():]
        x = evaluate(expression, values, table)
        row[name.strip()] = fill_in(x, values) if isinstance(x, str) else x
    t = values.setdefault(m[1], Table([], ["nr"]))
    if not isinstance(t, Table) or t.columns[:1] != ["nr"]:
        raise TextError(code="table_add", name=m[1])
    columns = list(dict.fromkeys([*t.columns, *row]))
    if len(t) >= MAX_ROWS:
        raise TextError(code="table_full", name=m[1], limit=MAX_ROWS)
    # a new list: what read the table before does not change
    values[m[1]] = Table([{**dict.fromkeys(columns), **z}
                          for z in (*t, {"nr": len(t) + 1, **row})],
                         columns,
                         {**t.kinds, **kinds})


# ------------------------------------------------------- blocks in a block


def tree(statements_) -> list:
    """``[(line, word, rest, statements inside or None), ...]`` from the flat
    sequence in which "}" closes a block ``each`` or ``when``."""
    top: list = []
    open_ = [top]
    for nr, word, rest in statements_:
        if word == "}":
            open_.pop()
        elif word in BLOCKS:
            inside: list = []
            open_[-1].append((nr, word, rest, inside))
            open_.append(inside)
        else:
            open_[-1].append((nr, word, rest, None))
    return top


def each_over(expression: str, values: dict, table=None) -> list:
    """What an ``each`` goes over: rows, a list or ``1..n``."""
    first, *last = split(expression, "..")
    if last:
        a, b = (evaluate(x, values, table) for x in (first, last[0]))
        if len(last) > 1 or not all(isinstance(x, (int, float))
                                    and x == int(x) for x in (a, b)) \
                or b - a >= MAX_ROWS:
            raise TextError(code="each_count", limit=MAX_ROWS)
        return list(range(int(a), int(b) + 1))
    out = evaluate(expression, values, table)
    if not isinstance(out, list):
        raise TextError(code="each")
    return out


def run(nodes: list, values: dict, do, table=None, _count=None) -> None:
    """Give each statement of a :func:`tree` to ``do(line, word, rest)``, one
    inside ``each`` once per row. There ``name#`` is the name with the number
    of the row; a ``let`` inside holds only there, an ``add`` stays."""
    _count = _count if _count is not None else [0]
    for nr, word, rest, inside in nodes:
        work(5 + len(rest) / 20, nr)
        if inside is None:
            _count[0] += 1
            if _count[0] > MAX_RUNS:
                raise TextError(code="repetitions", line=nr)
            do(nr, word, rest)
            continue
        stays = {r.partition(" ")[0] for _n, w, r, _i in _all(inside)
                 if w == "add"}
        for n in stays:                 # also where no row is added
            values.setdefault(n, Table([], ["nr"]))
        try:
            m = read(BLOCKS[word], word, rest)
            passes = (each_over(m[2], values, table) if word == "each"
                      else [None] * bool(evaluate(m[1], values, table)))
        except TextError as e:
            raise e.at(nr) from None
        if word == "when":
            if passes:
                run(inside, values, do, table, _count)
            continue
        before, cost = dict(values), pass_work(inside)
        work(len(before) / 10)
        for i, row in enumerate(passes, 1):
            work(cost, nr)
            values[m[1]] = row
            run(numbered(inside, number_of(row, i)), values, do, table,
                _count)
        for n in set(values) - stays:
            if n in before:
                values[n] = before[n]
            else:
                del values[n]


def pass_work(inside: list) -> float:
    """The work of one pass over these statements before any of them runs:
    their names get the number."""
    return 5 + sum(2 + len(k[2]) / 20 for k in _all(inside))


def _all(nodes):
    for k in nodes:
        yield k
        yield from _all(k[3] or ())


def number_of(row, i: int) -> int:
    """What "#" stands for: the number of the row (also of a selected one),
    the number counted, else ``i``, the how manieth it is."""
    if isinstance(row, dict) and "nr" in row:
        return row["nr"]
    return row if type(row) is int and row >= 0 else i


def numbered(nodes: list, i: int) -> list:
    """"#" after a name as the number; that of an inner ``each`` is its
    own."""
    return [(nr, w, rest if w == "each" else
             re.sub(r"(?<=\w)#", str(i), rest),
             inside if w == "each" else inside and numbered(inside, i))
            for nr, w, rest, inside in nodes]


# ------------------------------------------------------------ a whole text


def lines(text: str):
    """``(line number, statement)``; an open bracket, or a ``=`` or ``,`` at
    the end, takes the next line along."""
    all_ = text.splitlines()
    if len(all_) > MAX_LINES:
        raise TextError(code="text_long", limit=MAX_LINES)
    pending, start = "", 0
    for nr, raw in enumerate(all_, 1):
        # a comment starts anywhere but in quotes
        line = re.match(r'(?:"[^"]*"|(?!//).)*', raw)[0].strip()
        if not line:
            continue
        start = start if pending else nr
        pending = f"{pending} {line}".strip()
        if len(pending) > MAX_CHARS:
            raise TextError(code="statement_long", line=start,
                            limit=MAX_CHARS)
        bare = re.sub(r'"[^"]*"', "", pending)
        if not bare.endswith(("=", ",")) and \
                sum(map(bare.count, "([")) <= sum(map(bare.count, ")]")):
            yield start, pending
            pending = ""
    if pending:
        raise TextError(code="statement_open", line=start)


_HEAD = re.compile(r'part "[^"]+" \{')


def statements(text: str):
    """``(line number, word, rest)``: the statements alone, or those of the
    block ``param { ... }`` of a whole description ``part "..." { ... }`` (the
    blocks of other layers are not read)."""
    all_ = list(lines(text))
    if all_ and _HEAD.fullmatch(all_[0][1]):
        block, own, closed, depth = None, [], False, 0
        for nr, line in all_[1:]:
            if closed and line == "build {":    # not part of the shape
                break
            if closed:
                raise TextError(code="after_end", line=nr)
            if depth or block and opens_block(line):
                depth += -1 if line == "}" else opens_block(line)
                if block == "param":
                    own.append((nr, line))
            elif line == "}":
                closed, block = block is None, None
            elif block is None:
                if not (m := re.fullmatch(rf"({NAME}) \{{", line)):
                    raise TextError(code="block_expected", line=nr)
                block = m[1]
            elif block == "param":
                own.append((nr, line))
        if not closed:
            raise TextError(code="part_open")
        all_ = own
    depth = 0
    for nr, line in all_:
        word, _, rest = line.partition(" ")
        depth += -1 if line == "}" else opens_block(line)
        if word not in STATEMENTS and not opens_block(line) \
                and (line != "}" or depth < 0):
            raise TextError(code="statement", line=nr, word=word)
        yield nr, word, rest
    if depth:
        raise TextError(code="block_open")


def opens_block(line: str) -> bool:
    """Whether the line opens a block ``each ... {`` or ``when ... {``."""
    return line.partition(" ")[0] in BLOCKS and line.endswith("{")


def no_table(name):
    raise TextError(code="table", name=name)


@limited
def resolve(text: str, inputs: dict | None = None, table=None) -> tuple:
    """``(values, warnings)`` of a text with these inputs.

    ``table(name)`` returns the rows of a table from outside, each a ``dict``
    with the same columns. Raises :class:`Refusal` or :class:`TextError`.
    """
    values, warnings, known = {}, [], set()
    inputs, table = inputs or {}, table or no_table

    def do(nr, word, rest):
        try:
            statement(word, rest, values, inputs, table, warnings)
        except TextError as e:
            raise e.at(nr) from None
        if word == "field":
            known.add(rest.partition(":")[0])

    run(tree(statements(text)), values, do, table)
    if unknown := sorted(set(inputs) - known):
        raise Refusal(code="unknown_input", names=unknown)
    return values, warnings


@limited
def fields(text, inputs: dict | None = None, table=None) -> list:
    """The inputs a text asks for, in its order, also where it gives no
    values yet::

        {name, type, optional, default, label[, options][, range]
         [, columns]}
        range: {min, max, min_excluded, max_excluded}

    Options, default and range fit the ``inputs`` given so far; what cannot be
    computed (yet) is empty. Rules are not checked. ``text`` may also be its
    ``(line, word, rest)``.
    """
    statements_ = statements(text) if isinstance(text, str) else text
    inputs, table = inputs or {}, table or no_table
    out, values, unsettled = [], {}, False
    for nr, word, rest, inside in tree(statements_):
        if word in ("check", "warn"):
            continue
        work(5 + len(rest) / 20, nr)
        if inside is not None:          # fields do not stand in it
            try:
                run([(nr, word, rest, [k for k in inside
                                       if k[1] not in ("check", "warn")])],
                    values, lambda _n, w, r: statement(
                        w, r, values, {}, table, []), table)
            except PartParamError:
                unsettled = True
            continue
        if word != "field":
            m = re.match(NAME, rest)
            try:
                statement(word, rest, values, {}, table, [])
            except TextError as e:
                if word == "rows":
                    raise e.at(nr) from None
                unsettled = True
                values[m[0] if m else ""] = None
            continue
        try:
            f = field(rest, values, table)
        except TextError as e:
            m = re.match(STATEMENTS["field"], rest)
            if not unsettled or not m or m[2] not in TYPES:
                raise e.at(nr) from None
            label = re.search(r'"([^"]*)"$', rest)
            f = {"name": m[1], "type": m[2], "optional": bool(m[4]),
                 "default": None, "label": label[1] if label else m[1]}
            if m[2] in ("choice", "rows"):
                f["options" if m[2] == "choice" else "columns"] = []
        out.append(f)
        try:
            values[f["name"]] = _value(f, inputs)
        except PartParamError:
            values[f["name"]] = None
        unsettled = unsettled or values[f["name"]] is None
    return out
