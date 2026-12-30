"""PartParam: aus Eingaben und Tabellen werden Werte.

Felder, Tabellen, Formeln und Regeln eines parametrischen Bauteils als
Text. Diese Schicht weiß nichts von Form und Zeichnung; ihr Ergebnis sind
Namen mit Werten, mit denen andere rechnen (Partdown die Form, PartDim die
Bemaßung). :func:`auswerten` rechnet einen Text aus, :func:`felder` nennt
seine Eingaben.

Ausdrücke werden mit :mod:`ast` zerlegt und Knoten für Knoten gerechnet --
nie ``eval``: ein Text kann rechnen und auswählen, aber nichts aufrufen, was
nicht in :data:`FUNKTIONEN` steht.
"""
from __future__ import annotations

import ast
import math
import operator
import re

MAX_ZEILEN = 400
MAX_ZEICHEN = 20000         # je Anweisung
MAX_LISTE = 20_000          # Einträge samt Unterlisten, Zeichen
MAX_LAENGE = 5000           # eines Textes, einer Liste
MAX_WAHL = 500
MAX_ZAHL = 1e15
MAX_SCHRITTE = 100_000      # je Ausdruck: Knoten und bewegte Werte
MAX_MASS = 100_000.0        # mm

ARTEN = ("length", "angle", "count", "text", "choice")


class TeilFehler(ValueError):
    """Eine Absage: die Eingaben passen nicht (``check``)."""


class TextFehler(TeilFehler):
    """Der Text selbst ist falsch; nennt seine Zeile."""


class Tabelle(list):
    """Zeilen (``dict``) mit ihren Spalten -- die kennt sie auch leer."""

    def __init__(self, zeilen, spalten=None):
        super().__init__(zeilen)
        self.spalten = list(self[0] if spalten is None and self
                            else spalten or ())

    def spalte(self, name: str) -> list:
        if name not in self.spalten and (self or self.spalten):
            raise TextFehler(f"die Tabelle hat keine Spalte „{name}“")
        return [z[name] for z in self]

    def wo(self, schluessel: dict) -> "Tabelle":
        """Die Zeilen, in denen jeder Schlüssel passt."""
        out = self
        for name, wert in schluessel.items():
            zellen = [x for x in self.spalte(name) if x is not None]
            if isinstance(wert, (list, dict)) or wert is not None and zellen \
                    and not any(isinstance(x, str) == isinstance(wert, str)
                                for x in zellen):
                raise TextFehler(f"in der Spalte „{name}“ lässt sich "
                                 f"{str(wert)[:40]!r} nicht suchen")
            out = [z for z in out if z[name] == wert]
        return Tabelle(out, self.spalten)


# ------------------------------------------------------------- Ausdrücke


def _mal(a, b):
    if isinstance(a, str) or isinstance(b, str):
        raise TypeError("Text lässt sich nicht malnehmen")
    return float(a) * float(b)


def _in(a, b):
    return any(a is x or a == x for x in b)


def _plus(a, b):
    out = a + b
    if isinstance(out, (str, list)) and len(out) > MAX_LAENGE:
        raise ValueError("zu lang")
    return out


def _liste(werte) -> list:
    """Höchstens Listen von Listen: tiefer verschachtelt wüchse sie mit
    jeder Zeile aufs Doppelte."""
    if any(isinstance(y, list) for x in werte if isinstance(x, list)
           for y in x):
        raise TextFehler("eine Liste ist zu tief verschachtelt")
    if _groesse(werte) > MAX_LISTE:
        raise ValueError("zu lang")
    return werte


def _groesse(x) -> int:
    """Wie viel an einem Wert hängt: Zeichen, Einträge samt denen einer
    Liste darin."""
    if isinstance(x, str):
        return len(x)
    if isinstance(x, list):
        return len(x) + sum(len(y) for y in x if isinstance(y, (list, str)))
    return 0


def _runden(x, stellen=0):
    if stellen != int(stellen) or abs(stellen) > 12:
        raise ValueError("höchstens 12 Stellen")
    # ohne Stellen eine ganze Zahl, wie sie im Text steht
    return round(x, int(stellen)) if stellen else round(x)


def _endlich(x) -> bool:
    """Eine Zahl, mit der sich rechnen lässt (auch ``nan`` ist keine)."""
    return abs(x) <= MAX_ZAHL


_RECHNEN = {ast.Add: _plus, ast.Sub: operator.sub, ast.Mult: _mal,
            ast.Div: operator.truediv}
_VERGLEICH = {ast.Lt: operator.lt, ast.LtE: operator.le,
              ast.Gt: operator.gt, ast.GtE: operator.ge,
              ast.Eq: operator.eq, ast.NotEq: operator.ne,
              ast.In: _in, ast.NotIn: lambda a, b: not _in(a, b)}
_KONSTANTEN = {"none": None, "true": True, "false": False}

# was ein Text aufrufen darf; Winkel in Grad
FUNKTIONEN = {
    "sin": lambda w: math.sin(math.radians(w)),
    "cos": lambda w: math.cos(math.radians(w)),
    "tan": lambda w: math.tan(math.radians(w)),
    "atan": lambda x: math.degrees(math.atan(x)),
    "sqrt": math.sqrt, "abs": abs, "min": min, "max": max, "round": _runden,
    "first": lambda *a: next((x for x in a if x is not None), None),
}


def _von_aussen(n, werte: dict) -> str | None:
    """``a.b.c`` als Name einer Tabelle von außen; ``None``, wo ``a`` ein
    Wert des Textes ist."""
    namen = []
    while type(n) is ast.Attribute:
        namen.append(n.attr)
        n = n.value
    if type(n) is not ast.Name or n.id in werte or n.id in _KONSTANTEN:
        return None
    return ".".join([n.id, *reversed(namen)])


def _hole(name: str, tabelle) -> Tabelle:
    try:
        t = tabelle(name)
        return t if isinstance(t, Tabelle) else Tabelle(t)
    except TeilFehler:
        raise
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        raise TextFehler(f"die Tabelle „{name}“ ist nicht lesbar "
                         f"({e})") from None


def rechne(ausdruck: str, werte: dict, tabelle=None):
    """Der Wert von ``ausdruck`` mit den Namen aus ``werte``; mit
    ``tabelle`` auch aus Tabellen von außen."""

    schritte = 0

    def r(n):
        nonlocal schritte
        x = _r(n)
        schritte += 1 + _groesse(x)
        if schritte > MAX_SCHRITTE:
            raise TextFehler("der Ausdruck rechnet zu lange")
        if isinstance(x, (int, float)) and not _endlich(x):
            raise TextFehler("das ist keine endliche Zahl bis 1e15")
        return x

    def auswahl(n):
        """``T[A: x, B: y]``: die passenden Zeilen einer Tabelle."""
        nonlocal schritte
        name = tabelle and _von_aussen(n.value, werte)
        t = _hole(name, tabelle) if name else r(n.value)
        if not isinstance(t, Tabelle):
            return t, None
        keys = {}
        for s in n.slice.elts if type(n.slice) is ast.Tuple else [n.slice]:
            if type(s) is not ast.Slice or type(s.lower) is not ast.Name \
                    or s.upper is None or s.step or s.lower.id in keys:
                raise TextFehler("eine Zeile sucht man mit "
                                 "Tabelle[Spalte: Wert, …]")
            keys[s.lower.id] = r(s.upper)
        schritte += len(t) * len(keys)
        return t, t.wo(keys)

    def _r(n):
        k = type(n)
        if k is ast.Constant and isinstance(n.value, (int, float, str)):
            return n.value
        if k is ast.Name:
            if n.id in _KONSTANTEN:
                return _KONSTANTEN[n.id]
            if n.id not in werte:
                raise TextFehler(f"„{n.id}“ ist nicht bekannt")
            return werte[n.id]
        if k is ast.Attribute:
            name = tabelle and _von_aussen(n.value, werte)
            z = _hole(name, tabelle) if name else r(n.value)
            if z is None:
                return None
            if isinstance(z, Tabelle):
                return z.spalte(n.attr)
            if not isinstance(z, dict) or n.attr not in z:
                raise TextFehler(f"die Tabelle hat keine Spalte „{n.attr}“")
            return z[n.attr]
        if k is ast.List:
            return _liste([r(x) for x in n.elts])
        if k is ast.BinOp and type(n.op) in _RECHNEN:
            return _RECHNEN[type(n.op)](r(n.left), r(n.right))
        if k is ast.UnaryOp and isinstance(n.op, ast.Not):
            return not r(n.operand)
        if k is ast.UnaryOp and isinstance(n.op, ast.USub):
            return -r(n.operand)
        if k is ast.BoolOp:
            oder = isinstance(n.op, ast.Or)
            v = None
            for x in n.values:
                v = r(x)
                if bool(v) == oder:
                    break
            return v
        if k is ast.IfExp:
            return r(n.body) if r(n.test) else r(n.orelse)
        if k is ast.Compare:
            links = r(n.left)
            for op, c in zip(n.ops, n.comparators):
                rechts = r(c)
                if type(op) not in _VERGLEICH:
                    raise TextFehler("dieser Vergleich ist nicht erlaubt")
                if not _VERGLEICH[type(op)](links, rechts):
                    return False
                links = rechts
            return True
        if k is ast.Subscript:
            wert, zeilen_ = auswahl(n)
            s = n.slice
            if zeilen_ is not None:
                return zeilen_
            if type(s) is not ast.Slice or s.step:
                raise TextFehler("das ist in einem Ausdruck nicht erlaubt")
            return wert[r(s.lower) if s.lower else None:
                              r(s.upper) if s.upper else None]
        if k is ast.Call and isinstance(n.func, ast.Name) \
                and n.func.id in FUNKTIONEN and not n.keywords:
            return FUNKTIONEN[n.func.id](*map(r, n.args))
        raise TextFehler("das ist in einem Ausdruck nicht erlaubt")

    try:
        baum = ast.parse(ausdruck.strip(), mode="eval").body
        wert = r(baum)
    except TeilFehler:
        raise
    except (SyntaxError, RecursionError, MemoryError):
        raise TextFehler(f"„{ausdruck.strip()}“ ist kein Ausdruck") from None
    except (TypeError, ValueError, ArithmeticError, KeyError) as e:
        raise TextFehler(f"„{ausdruck.strip()}“ lässt sich nicht "
                         f"rechnen ({e})") from None
    return wert


def einsetzen(text: str, werte: dict) -> str:
    """``{name}`` und ``{name:.1f}`` durch die Werte ersetzt."""

    def wert(m):
        if m[1] not in werte:
            raise TextFehler(f"„{m[1]}“ ist nicht bekannt")
        if isinstance(werte[m[1]], (list, dict)):
            raise TextFehler(f"„{m[1]}“ ist kein einzelner Wert")
        try:
            return format(werte[m[1]], m[2] or "")
        except (TypeError, ValueError):
            raise TextFehler(f"„{m[0]}“ passt nicht zum Wert") from None

    platz = r"\{(\w+)(?::(\.?\d?[gf]))?\}"
    if m := re.search(r"\{[^}]*\}?|\}", re.sub(platz, "", text)):
        raise TextFehler(f"„{m[0]}“ ist kein Platzhalter: {{name}}, "
                         "{name:g} oder {name:.1f}")
    out = re.sub(platz, wert, text)
    if len(out) > MAX_LAENGE:
        raise TextFehler("die Meldung ist zu lang")
    return out


# --------------------------------------------------------------- Zeilen


def teile(zeile: str, trenner: str) -> list:
    """``zeile`` an ``trenner`` zerlegt, wo er weder in Klammern noch in
    Anführungszeichen steht."""
    out, tiefe, text, start, i = [], 0, False, 0, 0
    while i < len(zeile):
        c = zeile[i]
        if c == '"':
            text = not text
        elif not text and c in "([{":
            tiefe += 1
        elif not text and c in ")]}":
            tiefe -= 1
        if not text and not tiefe and zeile.startswith(trenner, i):
            out.append(zeile[start:i])
            i += len(trenner)
            start = i
            continue
        i += 1
    return out + [zeile[start:]]


def bedingt(rest: str, werte: dict) -> tuple:
    """``(Anweisung, gilt sie)`` zu ``… when <Bedingung>``."""
    stuecke = teile(rest, " when ")
    if len(stuecke) > 2:
        raise TextFehler("mehr als ein „when“")
    return stuecke[0].strip(), (len(stuecke) == 1
                                or bool(rechne(stuecke[1], werte)))


def lies(muster: str, wort: str, rest: str):
    """``rest`` nach dem Muster seiner Anweisung zerlegt."""
    m = re.fullmatch(muster, rest)
    if not m:
        raise TextFehler(f"„{wort} {rest}“ ist nicht zu lesen")
    return m


def zahl(x, was: str) -> float:
    if not isinstance(x, (int, float)) or not math.isfinite(x) \
            or abs(x) > MAX_MASS:
        raise TextFehler(f"{was}: {x!r} ist keine Zahl bis {MAX_MASS:g}")
    return float(x)


def punkt(p) -> tuple:
    if not (isinstance(p, list) and len(p) == 2):
        raise TextFehler("ein Punkt ist [r, z] aus zwei Zahlen")
    return zahl(p[0], "r"), zahl(p[1], "z")


NAME = r"[A-Za-z_][A-Za-z0-9_]*"
MUSTER = {
    "field": (rf"({NAME}): (\w+)(?:\((.+?)\))?(\?)?(?: = (.+?))?"
              r'(?: "([^"]*)")?'),
    "rows": rf"({NAME}) \(([\w, ]+)\) = (.+)",
    "let": rf"({NAME}) = (.+)",
    "table": rf"({NAME}) = ([\w.]+\[.+\])",
    "check": r'(.+) : "([^"]*)"',
    "warn": r'(.+) : "([^"]*)"',
}


def feld(rest: str, werte: dict, tabelle) -> dict:
    """``{name, art, leer, vorgabe, label[, wahl][, bereich]}`` eines
    ``field``."""
    rest, bereich = _bereich(rest, werte, tabelle)
    m = lies(MUSTER["field"], "field", rest)
    name, art, wahl, leer, vorgabe, label = m.groups()
    if art not in ARTEN or (art == "choice") != bool(wahl):
        raise TextFehler(f"„{art}“ ist keine Art: length, angle, count, "
                         "text oder choice(…)")
    if bereich and art in ("text", "choice"):
        raise TextFehler("einen Bereich hat nur length, angle oder count")
    f = {"name": name, "art": art, "leer": bool(leer),
         "vorgabe": rechne(vorgabe, werte, tabelle) if vorgabe else None,
         "label": label or name}
    if wahl:
        f["wahl"] = _auswahl(wahl, werte, tabelle)
    if bereich:
        f["bereich"] = bereich
    return f


def _bereich(rest: str, werte: dict, tabelle) -> tuple:
    """``(rest ohne ihn, Bereich)`` zu ``… in 50..150``; mit ``>`` oder
    ``<`` gehört die Grenze nicht dazu, eine Seite darf fehlen::

        {min, max, ohne_min, ohne_max}
    """
    vorn, *hinten = teile(rest, " in ")
    m = hinten and re.fullmatch(
        r'(>?)([^"]*?)\.\.(<?)([^"]*?)( "[^"]*")?', hinten[-1])
    if not m:
        return rest, None
    grenzen = [rechne(x, werte, tabelle) if x.strip() else None
               for x in (m[2], m[4])]
    if not (m[2].strip() or m[4].strip()) or any(
            x is not None and (isinstance(x, bool)
                               or not isinstance(x, (int, float)))
            for x in grenzen):
        raise TextFehler("ein Bereich ist „in 50..150“, „in >0..“ oder "
                         "„in ..150“ aus Zahlen")
    return (" in ".join([vorn, *hinten[:-1]]) + (m[5] or ""),
            {"min": grenzen[0], "max": grenzen[1],
             "ohne_min": bool(m[1]), "ohne_max": bool(m[3])})


def _im_bereich(f: dict, wert) -> None:
    b = f["bereich"]
    lo, hi = b["min"], b["max"]
    if (lo is None or wert > lo or wert == lo and not b["ohne_min"]) and (
            hi is None or wert < hi or wert == hi and not b["ohne_max"]):
        return
    erlaubt = " und ".join(
        f"{wort} {x:.10g}" for x, wort in (
            (lo, "über" if b["ohne_min"] else "mindestens"),
            (hi, "unter" if b["ohne_max"] else "höchstens"))
        if x is not None)
    raise TeilFehler(f"{f['label']}: {wert:.10g} geht nicht, erlaubt ist "
                     f"{erlaubt}.")


def _auswahl(wahl: str, werte: dict, tabelle) -> list:
    """Die Werte einer Auswahl, jeder einmal: einzelne, dazwischen ganze
    Spalten. Leer, wo zu den Eingaben davor keine Zeile passt."""
    out = []
    for teil in teile(wahl, ","):
        w = rechne(teil, werte, tabelle)
        out += w if isinstance(w, list) else [w]
        if len(out) > MAX_LISTE:
            raise TextFehler("die Auswahl ist zu lang")
    if not all(isinstance(x, (int, float, str)) for x in out):
        raise TextFehler("eine Auswahl besteht aus Zahlen und Texten")
    out = list(dict.fromkeys(out))
    if len(out) > MAX_WAHL:
        raise TextFehler(f"eine Auswahl hat höchstens {MAX_WAHL} Werte")
    return out


def eigene_tabelle(rest: str, werte: dict) -> tuple:
    """``(Name, Zeilen)`` eines ``rows``."""
    m = lies(MUSTER["rows"], "rows", rest)
    spalten = [c.strip() for c in m[2].split(",")]
    zeilen = rechne(f"[{m[3]}]", werte)
    for i, z in enumerate(zeilen, 1):
        if not isinstance(z, list) or len(z) != len(spalten):
            raise TextFehler(f"Reihe {i} von „{m[1]}“ hat nicht "
                             f"{len(spalten)} Werte")
    return m[1], Tabelle((dict(zip(spalten, z)) for z in zeilen), spalten)


def _wert(f: dict, eingaben: dict):
    """Der Wert eines Feldes: die Eingabe, sonst seine Vorgabe."""
    wert = eingaben.get(f["name"])
    if wert is None:
        wert = f["vorgabe"]
    if wert is None:
        if not f["leer"]:
            raise TeilFehler(f"{f['label']} fehlt.")
        return None
    if f["art"] == "choice":
        # aus dem Formular kommt Text, aus der Tabelle eine Zahl
        for x in f["wahl"]:
            if x == wert or str(x) == str(wert) or _gleiche_zahl(x, wert):
                return x
        gibt = ", ".join(_kurz(x) for x in f["wahl"][:12]) or "nichts"
        raise TeilFehler(f"{f['label']}: „{_kurz(wert)}“ steht nicht zur "
                         f"Wahl. Es gibt {gibt}"
                         f"{', …' if len(f['wahl']) > 12 else ''}.")
    if f["art"] == "text":
        passt = isinstance(wert, str)
    else:
        passt = isinstance(wert, (int, float)) \
            and not isinstance(wert, bool) and _endlich(wert) \
            and (f["art"] != "count" or wert == int(wert))
    if not passt:
        raise TeilFehler(f"{f['label']}: {str(wert)[:40]!r} passt nicht.")
    if "bereich" in f:
        _im_bereich(f, wert)
    return wert


def _kurz(x) -> str:
    return f"{x:.10g}" if isinstance(x, float) else str(x)[:40]


def _gleiche_zahl(x, text) -> bool:
    """``"25"`` aus dem Formular ist die 25.0 der Tabelle."""
    try:
        return isinstance(x, (int, float)) and isinstance(text, str) \
            and x == float(text)
    except ValueError:
        return False


def anweisung(wort: str, rest: str, werte: dict, eingaben: dict, tabelle,
              warnungen: list) -> None:
    """Eine Anweisung des Blocks; was sie ergibt, steht in ``werte``."""
    if wort == "field":
        f = feld(rest, werte, tabelle)
        werte[f["name"]] = _wert(f, eingaben)
        return
    m = lies(MUSTER[wort], wort, rest)
    if wort == "rows":
        werte[m[1]] = eigene_tabelle(rest, werte)[1]
    elif wort == "let":
        werte[m[1]] = rechne(m[2], werte, tabelle)
    elif wort == "table":
        zeilen_ = rechne(m[2], werte, tabelle)
        if not isinstance(zeilen_, Tabelle):
            raise TextFehler(f"„{m[2]}“ ist keine Tabelle")
        werte[m[1]] = zeilen_[0] if zeilen_ else None
    elif not rechne(m[1], werte, tabelle):
        if wort == "check":
            raise TeilFehler(einsetzen(m[2], werte))
        warnungen.append(einsetzen(m[2], werte))


# ------------------------------------------------- ein Text für sich


def zeilen(quelle: str):
    """``(Zeilennummer, Anweisung)``; eine offene Klammer, ein ``=`` oder
    ``,`` am Ende zieht die nächste Zeile mit."""
    alle = quelle.splitlines()
    if len(alle) > MAX_ZEILEN:
        raise TextFehler(f"Der Text hat mehr als {MAX_ZEILEN} Zeilen.")
    offen, ab = "", 0
    for nr, roh in enumerate(alle, 1):
        # ein Kommentar beginnt überall außer in Anführungszeichen
        zeile = re.match(r'(?:"[^"]*"|(?!//).)*', roh)[0].strip()
        if not zeile:
            continue
        ab = ab if offen else nr
        offen = f"{offen} {zeile}".strip()
        if len(offen) > MAX_ZEICHEN:
            raise TextFehler(f"Zeile {ab}: mehr als {MAX_ZEICHEN} Zeichen")
        ohne = re.sub(r'"[^"]*"', "", offen)
        if not ohne.endswith(("=", ",")) and \
                sum(map(ohne.count, "([")) <= sum(map(ohne.count, ")]")):
            yield ab, offen
            offen = ""
    if offen:
        raise TextFehler(f"Zeile {ab}: die Anweisung hört nicht auf")


_KOPF = re.compile(r'part "[^"]+" \{')


def anweisungen(quelle: str):
    """``(Zeilennummer, Wort, Rest)``: die Anweisungen allein, oder die des
    Blocks ``param { … }`` einer ganzen Teilbeschreibung ``part "…" { … }``
    (die Blöcke der anderen Schichten bleiben ungelesen)."""
    alle = list(zeilen(quelle))
    if alle and _KOPF.fullmatch(alle[0][1]):
        block, eigene, zu = None, [], False
        for nr, zeile in alle[1:]:
            if zu:
                raise TextFehler(f"Zeile {nr}: nach dem Ende des Teils")
            if zeile == "}":
                zu, block = block is None, None
            elif block is None:
                if not (m := re.fullmatch(rf"({NAME}) \{{", zeile)):
                    raise TextFehler(f"Zeile {nr}: hier steht ein Block, "
                                     "„param {“")
                block = m[1]
            elif block == "param":
                eigene.append((nr, zeile))
        if not zu:
            raise TextFehler("Dem Teil fehlt eine schließende Klammer.")
        alle = eigene
    for nr, zeile in alle:
        wort, _, rest = zeile.partition(" ")
        if wort not in MUSTER:
            raise TextFehler(f"Zeile {nr}: „{wort}“ ist keine Anweisung")
        yield nr, wort, rest


def _keine_tabelle(name):
    raise TextFehler(f"keine Tabelle „{name}“")


def auswerten(quelle: str, eingaben: dict | None = None,
              tabelle=_keine_tabelle) -> tuple:
    """``(Werte, Warnungen)`` des Textes mit diesen Eingaben.

    ``tabelle(name)`` gibt die Zeilen einer Tabelle von außen, jede ein
    ``dict`` mit denselben Spalten.
    Eine verletzte Regel ist :class:`TeilFehler`, ein Fehler im Text
    :class:`TextFehler` mit seiner Zeile.
    """
    werte, warnungen, bekannt = {}, [], set()
    eingaben = eingaben or {}
    for nr, wort, rest in anweisungen(quelle):
        try:
            anweisung(wort, rest, werte, eingaben, tabelle, warnungen)
        except TextFehler as e:
            raise TextFehler(f"Zeile {nr}: {e}") from None
        if wort == "field":
            bekannt.add(rest.partition(":")[0])
    if fremd := sorted(set(eingaben) - bekannt):
        raise TeilFehler("Unbekannte Eingaben: " + ", ".join(fremd))
    return werte, warnungen


def felder(anweisungen_, tabelle=_keine_tabelle,
           eingaben: dict | None = None) -> list:
    """Die Eingabefelder, auch wo der Text noch nichts ergibt::

        {name, art, leer, vorgabe, label[, wahl][, bereich]}

    ``anweisungen_`` ist ein Text oder seine ``(Nummer, Wort, Rest)``. Mit
    den bisherigen ``eingaben`` stimmen auch Auswahl, Vorgabe und Bereich,
    die von einem Feld davor abhängen; was davon (noch) nicht zu rechnen
    ist, ist leer. Regeln werden nicht geprüft.
    """
    if isinstance(anweisungen_, str):
        anweisungen_ = anweisungen(anweisungen_)
    out, werte, offen = [], {}, False
    for nr, wort, rest in anweisungen_:
        if wort in ("check", "warn"):
            continue
        if wort != "field":
            name = rest.partition(" ")[0]
            try:
                anweisung(wort, rest, werte, {}, tabelle, [])
            except TextFehler as e:
                if wort == "rows":
                    raise TextFehler(f"Zeile {nr}: {e}") from None
                offen = True
                werte[name] = None
            continue
        try:
            f = feld(rest, werte, tabelle)
        except TextFehler as e:
            m = re.match(MUSTER["field"], rest)
            if not offen or not m or m[2] not in ARTEN:
                raise TextFehler(f"Zeile {nr}: {e}") from None
            label = re.search(r'"([^"]*)"$', rest)
            f = {"name": m[1], "art": m[2], "leer": bool(m[4]),
                 "vorgabe": None, "label": label[1] if label else m[1]}
            if m[2] == "choice":
                f["wahl"] = []
        out.append(f)
        try:
            werte[f["name"]] = _wert(f, eingaben or {})
        except TeilFehler:
            werte[f["name"]] = None
        offen = offen or werte[f["name"]] is None
    return out
