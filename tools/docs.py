# /// script
# requires-python = ">=3.11,<3.12"
# dependencies = ["markdown-it-py==4.3.0", "zensical==0.1.6", "zensical-ui==0.0.45"]
# ///
"""Validate repository Markdown and build a searchable site from the same files."""

import ast
import json
import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
LICENSES = ROOT / "DATA_LICENSES.md"


def check_example(language: str, text: str) -> None:
    """Parse examples without running commands or contacting services."""
    if language in {"sh", "bash"}:
        subprocess.run([language, "-n"], input=text, text=True, check=True)
    elif language == "python":
        ast.parse(text)
    elif language == "json":
        json.loads(text)
    elif not language:
        raise ValueError("Specify the language of the fenced example")


def check_sources(sources: list[Path]) -> None:
    parser = MarkdownIt("commonmark").enable("table")
    headings = {}
    links = []
    for source in sources:
        tokens = parser.parse(source.read_text(encoding="utf-8"))
        headings[source] = set()
        titles = 0
        level = 0
        for i, token in enumerate(tokens):
            location = f"{source.relative_to(ROOT)}:{token.map[0] + 1 if token.map else 1}"
            if token.type == "heading_open":
                depth = int(token.tag[1:])
                if depth > level + 1:
                    raise ValueError(f"{location} skips a heading level")
                titles += depth == 1
                level = depth
                title = tokens[i + 1].content.lower()
                headings[source].add(re.sub(r"[^\w -]", "", title).replace(" ", "-"))
            if token.type == "fence":
                try:
                    check_example(token.info.strip(), token.content)
                except (SyntaxError, ValueError, subprocess.CalledProcessError) as exc:
                    raise ValueError(f"{location} invalid example. {exc}") from exc
            for child in token.children or []:
                if child.type == "image" and not child.content.strip():
                    raise ValueError(f"{location} missing image description")
                if child.type in {"image", "link_open"}:
                    url = child.attrGet("href") or child.attrGet("src")
                    if not url:
                        raise ValueError(f"{location} empty link")
                    links.append((source, location, url))
        if titles != 1:
            raise ValueError(f"{source.name} needs one level-one title")

    for source, location, url in links:
        parts = urlsplit(url)
        if parts.scheme or parts.netloc:
            continue
        dest = (source.parent / unquote(parts.path)).resolve() if parts.path else source
        if not dest.is_relative_to(ROOT) or not dest.exists():
            raise ValueError(f"{location} invalid repository path {url}")
        if parts.fragment and dest in headings and unquote(parts.fragment) not in headings[dest]:
            raise ValueError(f"{location} missing section {url}")


def adapt_links(source: Path, repo_url: str) -> str:
    """Keep guide links local and direct repository-only links to the source tree."""

    def adapt(match: re.Match[str]) -> str:
        link = urlsplit(match[1])
        if link.scheme or link.netloc or not link.path:
            return match[0]
        target = (source.parent / unquote(link.path)).resolve()
        if target == LICENSES:
            path = "data-licenses.md"
        elif target.is_relative_to(ROOT / "docs"):
            path = target.relative_to(ROOT / "docs").as_posix()
        else:
            kind = "tree" if target.is_dir() else "blob"
            path = f"{repo_url}/{kind}/main/{target.relative_to(ROOT).as_posix()}"
        return "](" + link._replace(path=path).geturl() + ")"

    return re.sub(r"\]\(([^()\s]+)\)", adapt, source.read_text(encoding="utf-8"))


def build() -> None:
    sources = [LICENSES, *sorted((ROOT / "docs").rglob("*.md"))]
    check_sources([ROOT / "README.md", *sources])
    config = ROOT / "tools/zensical.toml"
    project = tomllib.loads(config.read_text(encoding="utf-8"))["project"]
    output = ROOT / ".cache/docs"
    output.parent.mkdir(exist_ok=True)
    # Never expose the checkout, .env, private runs or call records to the server.
    with TemporaryDirectory(dir=output.parent) as directory:
        workspace = Path(directory)
        shutil.copyfile(config, workspace / config.name)
        pages = workspace / "docs"
        shutil.copytree(ROOT / "docs/assets", pages / "assets")
        for source in sources:
            path = "data-licenses.md" if source == LICENSES else source.relative_to(ROOT / "docs")
            page = pages / path
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(adapt_links(source, project["repo_url"]), encoding="utf-8")
        subprocess.run(["zensical", "build", "--strict"], cwd=workspace, check=True)
        if output.exists():
            output.rename(workspace / "previous")
        (workspace / "site").rename(output)
    print(f"Checked the README and built {len(sources)} pages in {output.relative_to(ROOT)}")


if __name__ == "__main__":
    build()
