import json
import math
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

import partparam_cli as cli

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEXT, PART = (str(ROOT / "examples" / f"sleeve.{x}")
              for x in ("partparam", "part"))
PARTUP = os.environ.get("PARTUP") or shutil.which("partup")


def run(capsys, *args):
    try:
        code = cli.main(list(args))
    except SystemExit as e:
        code = e.code
    out = capsys.readouterr()
    return code, out.out, out.err


def options(capsys, *args):
    code, out, _ = run(capsys, TEXT, "--for", PART, *args)
    assert code == 0
    return out.split()


@pytest.mark.skipif(not PARTUP, reason="partup is not here")
@pytest.mark.parametrize("dn, series, l, sizes", [
    (20, "heavy", "", (20, 34, 42, 30)), (20, "light", "", (20, 28, 36, 25)),
    (25, "light", "", (25, 32, 40, 30)), (25, "heavy", "", (25, 40, 48, 35)),
    (32, "heavy", "60.5", (32, 50, 62, 60.5)),
])
def test_partup_builds_the_unchanged_part(capsys, tmp_path, dn, series, l,
                                          sizes):
    given = options(capsys, "--set", f"dn={dn}", "--set", f"series={series}",
                    "--set", f"l={l}")
    r = subprocess.run([PARTUP, "info", PART, "--json", *given],
                       capture_output=True, text=True, check=True)
    bore, outer, collar, length = sizes
    solid = json.loads(r.stdout)
    assert solid["dimensions_mm"] == pytest.approx([collar, collar, length])
    assert solid["volume_mm3"] == pytest.approx(math.pi / 4 * (
        (outer ** 2 - bore ** 2) * length + (collar ** 2 - outer ** 2) * 6))
    step = tmp_path / "x.step"
    subprocess.run([PARTUP, "build", PART, "--verify", "-o", step, *given],
                   check=True, capture_output=True)
    assert step.stat().st_size


@pytest.mark.skipif(not PARTUP, reason="partup is not here")
def test_a_refusal_builds_nothing(tmp_path):
    """The shell drops the exit code of ``$(...)``; the build must fail."""
    out = tmp_path / "x.step"
    given = subprocess.run(
        [sys.executable, ROOT / "partparam_cli.py", TEXT, "--set", "l=11",
         "--for", PART], capture_output=True, text=True).stdout.split()
    r = subprocess.run([PARTUP, "build", PART, "-o", out, *given],
                       capture_output=True)
    assert given == [cli.REFUSED] and r.returncode and not out.exists()


@pytest.mark.parametrize("args", [
    ("--set", "l=11"), ("--set", "zz=1"), ("--set", "novalue"), ("--wrong",),
    ("--tables", "missing.json"), ("--fields",),
])
def test_for_never_stays_silent(capsys, args):
    code, out, err = run(capsys, TEXT, "--for", PART, *args)
    assert code and out == cli.REFUSED + "\n" and err


def test_names_decide(capsys, tmp_path):
    part, text = tmp_path / "x.part", tmp_path / "x.partparam"
    part.write_text('partdown 2\npart "param q: x" { param a: length = 1\n'
                    '  // param c: length = 2\n  param b: count = 3 "B" }')
    text.write_text("let a = 1 / 8\nlet c = none\nlet b_ = 2")
    assert run(capsys, str(text), "--for", str(part)) == (
        0, "--set=a=0.125\n",
        f"note: 'b' has no value here, {part} keeps its default\n")
    text.write_text("let a = none")
    code, out, err = run(capsys, str(text), "--for", str(part))
    assert (code, out) == (1, cli.REFUSED + "\n")
    assert "takes 'a', and that is none, not a number" in err
    text.write_text("let z = 1")
    assert "has no param" in run(capsys, str(text), "--for", str(part))[2]


def test_inputs_from_the_command_line():
    types = {"a": "length", "n": "count", "t": "text", "c": "choice"}
    assert cli.inputs(["a=2.5", "n=3", "t=3", "c=25", "a=1e1"], types) == {
        "a": 10, "n": 3, "t": "3", "c": "25"}
    assert cli.inputs(["a=", "t=x=y"], types) == {"t": "x=y"}
    # not a number: the field refuses it in its own words
    assert cli.inputs(["a=2,5"], types) == {"a": "2,5"}


def test_large_and_small_numbers_stay_exact():
    for x in (1e15, -3.0, 1e-7, 0.1 + 0.2, 1234567.875):
        assert float(cli.show(x)) == x


def test_tables_and_errors(capsys, tmp_path):
    tables = str(ROOT / "conformance" / "tables.json")
    text = str(ROOT / "conformance" / "07_host_table.partparam")
    code, out, _ = run(capsys, text, "--tables", tables, "--set", "size=T 20",
                       "--json")
    assert (code, json.loads(out)["values"]["d"]) == (0, 19.25)
    assert "no table 'threads'" in run(capsys, text)[2]
    bad = tmp_path / "bad.partparam"
    bad.write_text("let a = 1\nlet b = c\n")
    code, out, _ = run(capsys, str(bad), "--json")
    assert (code, json.loads(out)["error"]) == (1, {
        "kind": "text", "code": "name", "line": 2, "field": None,
        "message": "Line 2: 'c' is not known"})
