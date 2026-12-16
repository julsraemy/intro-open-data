"""Export the course bibliography for download: BibTeX (cleaned) and RIS.

Run by Quarto before each project render (see `pre-render` in _quarto.yml).
Reads references/open-data.bib and writes:
  references/intro-open-data.bib  the same entries, without local `file` paths
  references/intro-open-data.ris  RIS, converted through Pandoc's CSL JSON
"""

import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "references" / "open-data.bib"
BIB_OUT = ROOT / "references" / "intro-open-data.bib"
RIS_OUT = ROOT / "references" / "intro-open-data.ris"

# Fields that are only useful in the author's reference manager.
DROP_FIELDS = {"file"}

RIS_TYPES = {
    "article-journal": "JOUR",
    "article-magazine": "MGZN",
    "article-newspaper": "NEWS",
    "book": "BOOK",
    "chapter": "CHAP",
    "dataset": "DATA",
    "entry-encyclopedia": "ENCYC",
    "graphic": "ART",
    "legislation": "STAT",
    "motion_picture": "MPCT",
    "paper-conference": "CPAPER",
    "report": "RPRT",
    "software": "COMP",
    "speech": "SLIDE",
    "thesis": "THES",
    "webpage": "ELEC",
}


def clean_bibtex(text: str) -> str:
    """Remove DROP_FIELDS (which may span lines) from each entry."""
    out, i = [], 0
    pattern = re.compile(r"^\s*(%s)\s*=\s*\{" % "|".join(DROP_FIELDS), re.M)
    while True:
        m = pattern.search(text, i)
        if not m:
            out.append(text[i:])
            break
        out.append(text[i:m.start()])
        depth, j = 1, m.end()
        while depth and j < len(text):
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
        # swallow the trailing comma and newline
        tail = re.match(r",?[ \t]*\n?", text[j:])
        i = j + (tail.end() if tail else 0)
    cleaned = "".join(out)
    # a dropped last field can leave "...},\n}" : tidy the comma before the closing brace
    return re.sub(r",(\s*\n\})", r"\1", cleaned)


def date_parts(value):
    parts = (value or {}).get("date-parts") or [[]]
    return [int(p) for p in parts[0] if str(p).isdigit()]


def names(people):
    for p in people or []:
        if "literal" in p:
            yield p["literal"]
        else:
            yield ", ".join(x for x in (p.get("family"), p.get("given")) if x)


def plain(value) -> str:
    """One line of plain text: RIS has no markup and no line breaks inside a field."""
    text = re.sub(r"<[^>]+>", "", str(value))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def to_ris(item: dict) -> str:
    lines = [("TY", RIS_TYPES.get(item.get("type", ""), "GEN"))]
    add = lambda tag, value: value and lines.append((tag, plain(value)))
    add("ID", item.get("id"))
    add("TI", item.get("title"))
    for n in names(item.get("author")):
        add("AU", n)
    for n in names(item.get("editor")):
        add("A2", n)
    for n in names(item.get("director")):
        add("AU", n)
    issued = date_parts(item.get("issued"))
    if issued:
        add("PY", issued[0])
        add("DA", "/".join(f"{p:02d}" if k else str(p) for k, p in enumerate(issued)))
    add("T2", item.get("container-title") or item.get("event"))
    add("T3", item.get("collection-title"))
    add("PB", item.get("publisher"))
    add("CY", item.get("publisher-place") or item.get("event-place"))
    add("VL", item.get("volume"))
    add("IS", item.get("issue") or item.get("number"))
    page = str(item.get("page", ""))
    if page:
        sp, _, ep = page.replace("–", "-").partition("-")
        add("SP", sp)
        add("EP", ep)
    add("ET", item.get("version"))
    add("M3", item.get("genre"))
    add("SN", item.get("ISBN") or item.get("ISSN"))
    add("DO", item.get("DOI"))
    add("UR", item.get("URL"))
    add("LA", item.get("language"))
    add("AB", item.get("abstract"))
    for kw in (item.get("keyword") or "").split(","):
        kw = kw.strip()
        if kw and kw.lower() != "notion":
            add("KW", kw)
    lines.append(("ER", ""))
    return "\n".join(f"{tag}  - {value}".rstrip() for tag, value in lines)


def pandoc_command():
    quarto = shutil.which("quarto")
    if quarto:
        return [quarto, "pandoc"]
    return ["pandoc"]


def write_atomic(path: Path, text: str):
    """Write through a temporary file, so a concurrent render never reads half a file."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def main():
    bib = clean_bibtex(SRC.read_text(encoding="utf-8"))
    # `quarto pandoc` can lose part of a long stdout, so Pandoc reads and writes files.
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "in.bib", Path(tmp) / "out.json"
        src.write_text(bib, encoding="utf-8")
        subprocess.run(
            pandoc_command() + [str(src), "-f", "biblatex", "-t", "csljson", "-o", str(out)],
            capture_output=True, text=True, check=True,
        )
        items = sorted(json.loads(out.read_text(encoding="utf-8")), key=lambda x: x.get("id", ""))
    write_atomic(BIB_OUT, bib)
    write_atomic(RIS_OUT, "\n\n".join(to_ris(i) for i in items) + "\n")
    print(f"export-references: {len(items)} entries -> {BIB_OUT.name}, {RIS_OUT.name}")


if __name__ == "__main__":
    main()
