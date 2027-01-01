#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Write the generated block of profile/README.md from the public tool list of docs.evocaslab.com.

Usage: uv run --script scripts/org_profile.py [--from FILE] [--readme FILE]

Reads https://docs.evocaslab.com/tools.json (public repositories only; no token) and replaces what is between
`<!-- projects:begin -->` and `<!-- projects:end -->`. Text outside the markers is never touched. Any problem with the
source or the markers stops with a non-zero exit and leaves the file as it was.
"""

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

SOURCE = "https://docs.evocaslab.com/tools.json"
README = Path(__file__).resolve().parent.parent / "profile" / "README.md"
BEGIN, END = "<!-- projects:begin -->", "<!-- projects:end -->"
RELEASES = 5

_URL = re.compile(r"https://(?:github\.com/evocaslab|docs\.evocaslab\.com)(?:/[A-Za-z0-9._~#+-]*)*")
_NAME = re.compile(r"[A-Za-z0-9._-]+")
_TAG = re.compile(r"[A-Za-z0-9._+/-]+")


def text(value: object) -> str:
    """One line of plain text from the data: no markup of its own."""
    line = " ".join(str(value or "").split())
    line = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\`*_\[\]#|~])", r"\\\1", line)


def url(value: object) -> str | None:
    """A link to our own GitHub organisation or docs site, else nothing."""
    return value if isinstance(value, str) and _URL.fullmatch(value) else None


def entry(tool: dict[str, Any]) -> str:
    name, repo = str(tool.get("name") or ""), url(tool.get("repo"))
    if not _NAME.fullmatch(name) or not repo:
        raise ValueError(f"a tool without a plain name and repository link: {name!r}")
    title = str(tool.get("title") or name)
    line = f"- **[{text(title)}]({repo})**"
    if title != name:
        line += f" (`{name}`)"
    if described := text(tool.get("description")):
        line += f": {described}"
    if guide := url(tool.get("guide")):
        line += f" [Docs]({guide})."
    return line


def latest(tools: list[dict[str, Any]]) -> list[str]:
    released = sorted(
        (
            t
            for t in tools
            if t.get("released_at")
            and url(t.get("release_url"))
            and isinstance(t.get("release"), str)
            and _TAG.fullmatch(t["release"])
        ),
        key=lambda t: str(t["released_at"]),
        reverse=True,
    )
    return [
        f"- {text(str(t['released_at'])[:10])}: [{text(t.get('title') or t['name'])} {text(t['release'])}]"
        f"({t['release_url']})"
        for t in released[:RELEASES]
    ]


def block(data: dict[str, Any]) -> str:
    """The markdown between the markers: the page's groups in the page's order, then the latest releases."""
    parts: list[str] = []
    tools: list[dict[str, Any]] = []
    for section in data["sections"]:
        tools += section["tools"]
        parts.append(f"### {text(section['title'])}\n\n" + "\n".join(entry(t) for t in section["tools"]))
    if not tools:
        raise ValueError("no tool in the source")
    if releases := latest(tools):
        parts.append("### Latest releases\n\n" + "\n".join(releases))
    return "\n\n".join(parts)


def replaced(readme: str, content: str) -> str:
    if readme.count(BEGIN) != 1 or readme.count(END) != 1 or readme.index(BEGIN) > readme.index(END):
        raise ValueError("the README needs exactly one begin and one end marker, in that order")
    head, tail = readme.split(BEGIN)[0], readme.split(END)[1]
    return f"{head}{BEGIN}\n\n{content}\n\n{END}{tail}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--from", dest="source", type=Path, help="a local tools.json instead of the published one")
    parser.add_argument("--readme", type=Path, default=README)
    args = parser.parse_args()
    try:
        if args.source:
            raw = args.source.read_bytes()
        else:
            request = urllib.request.Request(SOURCE, headers={"User-Agent": "evocaslab-profile"})
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read()
        old = args.readme.read_text(encoding="utf-8")
        new = replaced(old, block(json.loads(raw)))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"org_profile: {error}", file=sys.stderr)
        return 1
    if new == old:
        print("org_profile: no change")
    else:
        args.readme.write_text(new, encoding="utf-8")
        print(f"org_profile: updated {args.readme.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
