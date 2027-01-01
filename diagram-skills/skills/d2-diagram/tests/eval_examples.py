#!/usr/bin/env python3
"""Does every D2 example an agent can copy from this skill compile, with no form that d2 is about to remove?

An agent copies the nearest example, so a wrong one spreads. On 2027-01-01 nothing compiled the examples in the
documents: one did not compile, and four documents and nine sample files still wrote `theme-id`, `sql_table` and
`primary_key`, which d2 has warned about since v0.10.1 and removes in 1.0. Every other suite was green.

Checked: each ```d2 block in SKILL.md, references/, agents/ and tests/README.md, and each .d2 file in assets/,
tests/all-types/ and the numbered tests/cases/. A block is compiled as it stands, so write a whole example, not a
fragment. A local icon or import that it names is put beside it first; web icons are not fetched.

Not checked: names in running text and tables, such as `shape: sql-table`. When d2 retires a name, a failure here
names it: search the documents for it too.

    python tests/eval_examples.py

Exit 0 only when every example passes and the three planted ones are judged rightly.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(SKILL / "scripts"))
from render import find_d2  # noqa: E402

FENCE = re.compile(r"^( *)```d2\b[^\n]*\n(.*?)^\1```", re.S | re.M)
ICON = re.compile(r"icon:\s*(\./[\w./-]+)")
IMPORT = re.compile(r"@([\w-]+)((?:\.[\w-]+)*)")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
ONE_PIXEL = '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>'
# (what is planted, the source, the words the verdict must hold; None when it must pass)
PLANTED = [
    ("a good example", "a -> b: calls", None),
    ("one that does not compile", "gcloud: Google Cloud { ... }", "does not compile"),
    ("one in a form d2 will remove", "vars: { d2-config: { theme-id: 4 } }\na -> b", '"theme-id" is deprecated'),
]


def blocks(document: Path) -> list[tuple[str, str]]:
    """Each d2 block of a document, as (file:line, source without the block's indent)."""
    text = document.read_text(encoding="utf-8")
    found = []
    for match in FENCE.finditer(text):
        indent = len(match[1])
        line = text.count("\n", 0, match.start()) + 1
        found.append((f"{document.relative_to(SKILL)}:{line}", "\n".join(row[indent:] for row in match[2].split("\n"))))
    fences = len(re.findall(r"^ *```d2\b", text, re.M))
    if fences != len(found):
        raise SystemExit(f"{document.relative_to(SKILL)}: {fences} d2 blocks opened, {len(found)} read; is one not closed?")
    return found


def put_beside(source: str, folder: Path) -> None:
    """The local icons and imports that a block names, so that it compiles as it would in a real folder."""
    for name in ICON.findall(source):
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shipped = next((SKILL / "assets" / "icons").rglob(target.name), None)
        if shipped:
            shutil.copy(shipped, target)
        else:
            target.write_text(ONE_PIXEL, encoding="utf-8")
    for name, path in IMPORT.findall(source):
        inner = "imported"
        for part in reversed(path.split(".")[1:]):
            inner = f"{part}: {{ {inner} }}"
        with (folder / f"{name}.d2").open("a", encoding="utf-8") as file:
            file.write(inner + "\n")


def verdict(source: Path, out: Path) -> str | None:
    """What is wrong with one .d2 file, or None."""
    run = subprocess.run([find_d2(), "--bundle=false", str(source), str(out)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", cwd=source.parent)
    said = [row.strip() for row in ANSI.sub("", run.stdout + run.stderr).split("\n") if row.strip()]
    if run.returncode:
        return "does not compile: " + next((row for row in said if row.startswith("err")), "exit %d" % run.returncode)
    old = sorted({re.sub(r"^.*?\.d2:[\d:]+ ", "", row) for row in said if "is deprecated" in row})
    return "; ".join(old) or None


def judge(example: tuple[str, str | Path]) -> tuple[str, str | None]:
    name, source = example
    with tempfile.TemporaryDirectory(prefix="d2example-") as tmp:
        folder = Path(tmp)
        if isinstance(source, str):
            put_beside(source, folder)
            file = folder / "example.d2"
            file.write_text(source, encoding="utf-8")
        else:
            file = source
        return name, verdict(file, folder / "out.svg")


def main() -> int:
    documents = [SKILL / "SKILL.md", *sorted((SKILL / "references").glob("*.md")),
                 *sorted((SKILL / "agents").glob("*.md")), HERE / "README.md"]
    files = [*sorted((SKILL / "assets").rglob("*.d2")), *sorted((HERE / "all-types").glob("*.d2")),
             *sorted((HERE / "cases").glob("[0-9]*/*.d2"))]
    examples: list[tuple[str, str | Path]] = [block for document in documents for block in blocks(document)]
    in_documents = len(examples)
    examples += [(str(file.relative_to(SKILL)), file) for file in files]
    with ThreadPoolExecutor(4) as pool:
        planted = list(pool.map(judge, [(name, source) for name, source, _ in PLANTED]))
        results = list(pool.map(judge, examples))

    wrong = [f"planted, {name}: {said or 'passed'}" for (name, said), (_, _, want) in zip(planted, PLANTED)
             if (want is None) != (said is None) or (want and want not in said)]
    bad = [(name, said) for name, said in results if said]
    for name, said in bad:
        print(f"FAIL  {name}  {said}")
    for row in wrong:
        print(f"CONTROL FAILED  {row}")
    print(f"{len(results) - len(bad)} of {len(results)} examples pass ({in_documents} blocks in documents, {len(files)} "
          f"files); {len(PLANTED) - len(wrong)} of {len(PLANTED)} planted ones judged rightly")
    if bad:
        print("Correct the example, since agents copy it. For a retired name, search the running text and tables for it too.")
    return 1 if bad or wrong or not in_documents or not files else 0


if __name__ == "__main__":
    sys.exit(main())
