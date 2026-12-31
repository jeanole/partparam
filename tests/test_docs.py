"""Every block of the pages is run. What a fence holds says its word:

partparam  a text; its comments say what comes out (docs/reference.md)
partdown   a whole Partdown file, checked by partup
sh         run in a copy of the repository; the ``text`` block after it is
           its output
python     run in the same copy
ebnf       the grammar of the SPEC, not run
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

import partparam as pp
import partparam_cli

ROOT = pathlib.Path(__file__).resolve().parent.parent
PARTUP = os.environ.get("PARTUP") or shutil.which("partup")
PAGES = ["README.md", "SPEC.md", *sorted(
    f"docs/{p.name}" for p in (ROOT / "docs").glob("*.md"))]
needs_partup = pytest.mark.skipif(not PARTUP, reason="partup is not here")


def blocks():
    out = []
    for page in PAGES:
        lang, start, body = None, 0, []
        for nr, line in enumerate(
                (ROOT / page).read_text(encoding="utf-8").splitlines(), 1):
            if line.startswith("```"):
                if lang is None:
                    lang, start, body = line[3:], nr, []
                else:
                    out.append((page, start, lang, "\n".join(body) + "\n"))
                    lang = None
            elif lang is not None:
                body.append(line)
        assert lang is None, f"{page}:{start} does not end"
    return out


ALL = blocks()


def of(*langs):
    return [pytest.param(b[3], id=f"{b[0]}:{b[1]}")
            for b in ALL if b[2] in langs]


def test_no_block_goes_unseen():
    assert {b[2] for b in ALL} <= {"partparam", "partdown", "sh", "text",
                                   "python", "ebnf"}
    for before, b in zip([None, *ALL], ALL):
        if b[2] == "text":              # only as the output of a command
            assert before[0] == b[0] and before[2] == "sh", b[:2]


@pytest.mark.parametrize("text", of("partparam"))
def test_partparam(text):
    m = re.match(r"// with (.*)\n", text)
    inputs = {k: json.loads(v) for k, v in
              re.findall(r"(\w+) = ([^,\n]+)", m[1])} if m else {}
    said = dict(re.findall(r"^// (refused|error): (.*)$", text, re.M))
    try:
        values, warnings = pp.resolve(text, inputs)
    except pp.Refusal as e:
        assert said == {"refused": str(e)}
        return
    except pp.TextError as e:
        assert said == {"error": str(e)}
        return
    assert not said
    assert warnings == re.findall(r"^// warning: (.*)$", text, re.M)
    for name, value in re.findall(
            r"^(?:field|let|table) (\w+)\b.*// -> (.*)$", text, re.M):
        assert partparam_cli.show(values[name]) == value, name
    # a result on the last line of a statement over several lines
    assert len(re.findall("// -> ", text)) == len(re.findall(
        r"^(?:(?:field|let|table) |  ).*// -> ", text, re.M))


@pytest.fixture
def copy(tmp_path):
    """The repository as a reader has it, with its command on the path."""
    repo = tmp_path / "partparam"
    shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(
        ".git", ".venv", "__pycache__", "*.step"))
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "partparam").write_text(
        f'#!/bin/sh\nexec "{sys.executable}" "{repo}/partparam_cli.py" "$@"\n')
    (bin_ / "partparam").chmod(0o755)
    if PARTUP:
        (bin_ / "partup").symlink_to(pathlib.Path(PARTUP).resolve())
    env = dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}",
               PYTHONPATH=str(repo), PYTHONDONTWRITEBYTECODE="1")
    return repo, env


def commands():
    out = []
    for b, after in zip(ALL, [*ALL[1:], None]):
        if b[2] != "sh":
            continue
        want = after[3] if after and after[2] == "text" \
            and after[0] == b[0] else None
        marks = [needs_partup] if "partup build" in b[3] \
            or "partup info" in b[3] else []
        out.append(pytest.param(b[3], want, id=f"{b[0]}:{b[1]}", marks=marks))
    return out


@pytest.mark.parametrize("script, want", commands())
def test_commands(script, want, copy):
    repo, env = copy
    if "pytest" in script:
        assert want is None             # these tests themselves
        return
    # getting and installing it is not repeated here
    script = "".join(line for line in script.splitlines(True) if not
                     line.startswith(("git clone", "cd ", "python3 -m venv",
                                      "pip install")))
    r = subprocess.run(["bash", "-c", script], cwd=repo, env=env, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    assert want is not None, r.stdout
    if want.endswith("\n...\n"):
        assert r.stdout.startswith(want[:-4])
    else:
        assert r.stdout == want


@pytest.mark.parametrize("script", of("python"))
def test_python(script, copy):
    repo, env = copy
    r = subprocess.run([sys.executable, "-c", script], cwd=repo, env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@needs_partup
@pytest.mark.parametrize("text", of("partdown"))
def test_partdown(text, tmp_path):
    (tmp_path / "x.part").write_text(text, encoding="utf-8")
    r = subprocess.run([PARTUP, "check", tmp_path / "x.part"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_pages_show_the_files():
    text = (ROOT / "examples/sleeve.partparam").read_text(encoding="utf-8")
    part = (ROOT / "examples/sleeve.part").read_text(encoding="utf-8")
    assert part.startswith("partdown 2\n")
    assert ("README.md", "partparam", text) in [(p, k, t)
                                                for p, _, k, t in ALL]
    assert ("docs/tour.md", "partdown", part) in [(p, k, t)
                                                  for p, _, k, t in ALL]


def anchors(page: pathlib.Path) -> set:
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-")
            for h in re.findall(r"^#+ (.*)$",
                                page.read_text(encoding="utf-8"), re.M)}


@pytest.mark.parametrize("page", PAGES)
def test_links(page):
    path = ROOT / page
    for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
        if link.startswith("http"):
            continue
        name, _, anchor = link.partition("#")
        target = (path.parent / name).resolve() if name else path
        assert target.exists(), link
        assert not anchor or anchor in anchors(target), link


def test_the_spec_names_what_there_is():
    spec = (ROOT / "SPEC.md").read_text(encoding="utf-8")
    part = spec.partition("### Functions for a host")[2].partition("\n## ")[0]
    names = {re.match(r"\w+", x)[0] for x in re.findall(r"`(\w[^`]*)`", "\n".join(
        x.split(" | ")[0] for x in part.splitlines() if x.startswith("| `")))}
    assert len(names) > 15 and all(callable(getattr(pp, n)) for n in names)
    carries = spec.partition("### What an error carries")[2].partition(
        "\n###")[0]
    code = next(x for x in carries.splitlines() if x.startswith("| `code`"))
    known = {*pp.MESSAGES, "code", "check", "table", "partparam", "none"}
    assert set(re.findall(r"`(\w+)`", code)) <= known
