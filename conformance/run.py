"""Run the conformance cases: python run.py

First line of a case:  // <status> | <inputs, JSON> | <expectation>
  status       today     the present interpreter must meet the expectation
               defect    it should, and does not yet
               proposed  syntax or rule of SPEC.md section 9, not implemented
  expectation  ok {name: value, ...} [warn "text"]   (values are a subset)
               refuse "text"    the inputs do not fit; text is part of the message
               error <line>     the text itself is wrong, on that line
Each case runs in a process of its own with 2 GB and 5 s.
"""
import json
import pathlib
import re
import resource
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent


def one(path):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(HERE.parent))
    import partparam as t                # the adapter to an implementation

    tables = json.loads((HERE / "tables.json").read_text())

    def table(name, column, value):
        rows = tables[name]
        if value is t.SPALTE:
            return [r[column] for r in rows]
        return next((r for r in rows if r[column] == value), None)

    text = path.read_text()
    inputs = json.loads(text.splitlines()[0].split(" | ")[1])
    try:
        values, warnings = t.auswerten(text, inputs, table)
        out = {"ok": values, "warn": warnings}
    except t.TextFehler as e:
        m = re.match(r"Zeile (\d+): ", str(e))
        out = {"error": int(m[1]) if m else 0, "text": str(e)}
    except t.TeilFehler as e:
        out = {"refuse": str(e)}
    print(json.dumps(out))


def meets(want, got):
    if m := re.fullmatch(r"error (\d+)", want):
        return got.get("error") == int(m[1])
    if m := re.fullmatch(r'refuse "(.*)"', want):
        return m[1] in got.get("refuse", "")
    m = re.fullmatch(r'ok (\{.*?\})(?: warn "(.*)")?', want)
    if "ok" not in got:
        return False
    values = json.loads(m[1])
    return (all(k in got["ok"]
                and got["ok"][k] == v
                and isinstance(got["ok"][k], bool) == isinstance(v, bool)
                for k, v in values.items())
            and got["warn"] == ([m[2]] if m[2] else []))


def main():
    bad = 0
    for path in sorted(HERE.glob("*.part")):
        status, _inputs, want = path.read_text().splitlines()[0][3:].split(" | ")
        try:
            r = subprocess.run(
                [sys.executable, __file__, str(path)],
                capture_output=True, text=True, timeout=5,
                preexec_fn=lambda: resource.setrlimit(
                    resource.RLIMIT_AS, (2 << 30, 2 << 30)))
            got = json.loads(r.stdout) if r.returncode == 0 else {
                "crash": r.stderr.strip().splitlines()[-1]}
        except subprocess.TimeoutExpired:
            got = {"timeout": "5 s"}
        ok = meets(want, got)
        # a defect or proposal that passes is due to become "today"
        surprise = ok != (status == "today")
        bad += surprise
        print(f"{'!!' if surprise else 'ok'} {status:8} {path.stem}: "
              f"{'meets' if ok else 'does not meet'} the expectation"
              + ("" if ok else f" -> {json.dumps(got, ensure_ascii=False)[:130]}"))
    return bad


if __name__ == "__main__":
    if len(sys.argv) == 2:
        one(pathlib.Path(sys.argv[1]))
    else:
        sys.exit(1 if main() else 0)
