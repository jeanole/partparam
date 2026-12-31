"""PartParam with English names and messages.

``partparam`` itself speaks German. This module only wraps it: the same
results, English keys, and every message translated from a table of patterns.

    values, warnings = resolve(text, {"dn": 25})
    inputs = fields(text)
"""
from __future__ import annotations

import re

import partparam


class PartParamError(ValueError):
    """No values: see its two kinds."""


class Refusal(PartParamError):
    """The text is sound, these inputs do not fit."""


class TextError(PartParamError):
    """The text itself is wrong. ``line`` is the line it names, or ``None``."""

    line = None


# what partparam says, as patterns; the first that fits the whole message wins
MESSAGES = [
    (r"Zeile (\d+): (.*)", "Line {0}: {1}"),
    # the text
    (r"Der Text hat mehr als (\d+) Zeilen\.",
     "The text has more than {0} lines."),
    (r"mehr als (\d+) Zeichen", "more than {0} characters"),
    (r"die Anweisung hört nicht auf", "the statement does not end"),
    (r"nach dem Ende des Teils", "after the end of the part"),
    (r"hier steht ein Block, „param \{“", "expected a block, 'param {{'"),
    (r"Dem Teil fehlt eine schließende Klammer\.",
     "The part lacks a closing brace."),
    (r"„(.*)“ ist keine Anweisung", "'{0}' is not a statement"),
    (r"„(.*)“ ist nicht zu lesen", "cannot read '{0}'"),
    # blocks
    (r"Einem Block fehlt seine „\}“\.", "A block lacks its closing brace."),
    (r"„each … in“ geht über .*",
     "'each ... in' goes over rows, a list or 1..n"),
    (r"gezählt wird von\.\.bis in ganzen Zahlen, höchstens (\d+)",
     "counting is from..to in whole numbers, at most {0}"),
    (r"das sind zu viele Wiederholungen", "too many repetitions"),
    (r"der Text rechnet zu viel – .*",
     "the text computes too much: too many repetitions, also nested ones"),
    (r"„(.*)“ ist keine Tabelle aus add", "'{0}' is not a table made by add"),
    (r"„(.*)“ hat höchstens (\d+) Zeilen", "'{0}' has at most {1} rows"),
    # tables
    (r"keine Tabelle „(.*)“", "no table '{0}'"),
    (r"„(.*)“ ist keine Tabelle", "'{0}' is not a table"),
    (r"die Tabelle „(.*)“ ist nicht lesbar \((.*)\)",
     "cannot read the table '{0}' ({1})"),
    (r"die Tabelle hat keine Spalte „(.*)“", "the table has no column '{0}'"),
    (r"in der Spalte „(.*)“ lässt sich (.*) nicht suchen",
     "cannot look for {1} in the column '{0}'"),
    (r"eine Zeile sucht man mit Tabelle\[Spalte: Wert, …\]",
     "a row is selected by table[Column: value, ...]"),
    (r"Reihe (\d+) von „(.*)“ hat nicht (\d+) Werte",
     "row {0} of '{1}' does not have {2} values"),
    # expressions
    (r"eine Liste ist zu tief verschachtelt", "a list is nested too deeply"),
    (r"der Ausdruck rechnet zu lange", "the expression takes too long"),
    (r"das ist keine endliche Zahl bis 1e15",
     "not a finite number up to 1e15"),
    (r"dieser Vergleich ist nicht erlaubt", "this comparison is not allowed"),
    (r"das ist in einem Ausdruck nicht erlaubt",
     "not allowed in an expression"),
    (r"„for … in“ geht über Zeilen oder eine Liste",
     "'for ... in' goes over rows or a list"),
    (r"einen Eintrag (.*) gibt es nicht", "there is no entry {0}"),
    (r"„(.*)“ ist kein Ausdruck", "'{0}' is not an expression"),
    (r"„(.*)“ lässt sich nicht rechnen \((.*)\)",
     "cannot compute '{0}' ({1})"),
    (r"Text lässt sich nicht malnehmen", "text cannot be multiplied"),
    (r"zu lang", "too long"),
    (r"höchstens 12 Stellen", "at most 12 digits"),
    (r"„(.*)“ ist nicht bekannt", "'{0}' is not known"),
    # messages of check and warn
    (r"„(.*)“ ist kein einzelner Wert", "'{0}' is not a single value"),
    (r"„(.*)“ passt nicht zum Wert", "'{0}' does not fit the value"),
    (r"„(.*)“ ist kein Platzhalter: .*",
     "'{0}' is not a placeholder: {{name}}, {{name:g}} or {{name:.1f}}"),
    (r"die Meldung ist zu lang", "the message is too long"),
    # fields
    (r"„(.*)“ ist keine Art: .*",
     "'{0}' is not a type: length, angle, count, text, choice(...) "
     "or rows(...)"),
    (r"eine Reihe hat keine Reihen in sich", "a row has no rows in it"),
    (r"einen Bereich hat nur length, angle oder count",
     "only length, angle and count take a range"),
    (r"ein Bereich ist „in 50\.\.150“, .*",
     "a range is 'in 50..150', 'in >0..' or 'in ..150', made of numbers"),
    (r"die Auswahl ist zu lang", "the choice is too long"),
    (r"eine Auswahl besteht aus Zahlen und Texten",
     "a choice consists of numbers and texts"),
    (r"eine Auswahl hat höchstens (\d+) Werte",
     "a choice has at most {0} values"),
    # inputs that do not fit; the rows of a table first
    (r"(.*): die Liste ist nicht zu lesen\.", "{0}: cannot read the list."),
    (r"(.*): das sind keine Zeilen \(höchstens (\d+)\)\.",
     "{0}: these are no rows (at most {1})."),
    (r"(.*), Zeile (\d+): erwartet werden (.*)",
     "{0}, row {1}: expected are {2}"),
    (r"(.*), Zeile (\d+), (.*)", "{0}, row {1}, {2}"),
    (r"Unbekannte Eingaben: (.*)", "Unknown inputs: {0}"),
    (r"(.*): „(.*)“ steht nicht zur Wahl\. Es gibt nichts\.",
     "{0}: '{1}' is not offered. Nothing is."),
    (r"(.*): „(.*)“ steht nicht zur Wahl\. Es gibt (.*)\.",
     "{0}: '{1}' is not offered. Choose from {2}."),
    (r"(.*): (.*) passt nicht\.", "{0}: {1} does not fit."),
    (r"(.*): (.*) geht nicht, erlaubt ist (.*)\.",
     "{0}: {1} is not possible, allowed is {2}."),
    (r"(.*) fehlt\.", "{0} is missing."),
]
# the parts of a message that are messages, or words, of their own
_INNER = {r"Zeile (\d+): (.*)": 1,
          r"„(.*)“ lässt sich nicht rechnen \((.*)\)": 1,
          r"(.*), Zeile (\d+), (.*)": 2}
_RANGE = {"mindestens": "at least", "höchstens": "at most",
          "über": "more than", "unter": "less than", "und": "and"}


def english(message: str) -> str:
    """``message`` of partparam in English; one it does not know stays."""
    for pattern, out in MESSAGES:
        if not (m := re.fullmatch(pattern, message, re.S)):
            continue
        parts = list(m.groups())
        if (i := _INNER.get(pattern)) is not None:
            parts[i] = english(parts[i])
        if "erlaubt ist" in pattern:
            parts[2] = " ".join(_RANGE.get(w, w) for w in parts[2].split(" "))
        return out.format(*parts)
    return message


def _written_by_author(e: BaseException) -> bool:
    """Whether the message is the one of a ``check``: never translated."""
    tb = e.__traceback__
    while tb.tb_next:
        tb = tb.tb_next
    return tb.tb_frame.f_code is partparam.anweisung.__code__


def _call(function, *args):
    try:
        return function(*args)
    except partparam.TextFehler as e:
        error = TextError(english(str(e)))
        if m := re.match(r"Zeile (\d+): ", str(e)):
            error.line = int(m[1])
    except partparam.TeilFehler as e:
        error = Refusal(str(e) if _written_by_author(e) else english(str(e)))
    raise error


def resolve(text: str, inputs: dict | None = None, table=None) -> tuple:
    """``(values, warnings)`` of a text with these inputs.

    ``table(name)`` returns the rows of a table from outside, each a ``dict``
    with the same columns. Raises :class:`Refusal` or :class:`TextError`.
    """
    return _call(partparam.auswerten, text, inputs,
                 table or partparam._keine_tabelle)


def fields(text: str, inputs: dict | None = None, table=None) -> list:
    """The inputs a text asks for, in its order::

        {name, type, optional, default, label[, options][, range]
         [, columns]}
        range: {min, max, min_excluded, max_excluded}

    Options, default and range fit the ``inputs`` given so far.
    """
    return _fields(_call(partparam.felder, text,
                         table or partparam._keine_tabelle, inputs))


def _fields(found: list) -> list:
    out = []
    for f in found:
        g = {"name": f["name"], "type": f["art"], "optional": f["leer"],
             "default": f["vorgabe"], "label": f["label"]}
        if "wahl" in f:
            g["options"] = f["wahl"]
        if b := f.get("bereich"):
            g["range"] = {"min": b["min"], "max": b["max"],
                          "min_excluded": b["ohne_min"],
                          "max_excluded": b["ohne_max"]}
        if "spalten" in f:              # of rows(...): fields themselves
            g["columns"] = _fields(f["spalten"])
        out.append(g)
    return out
