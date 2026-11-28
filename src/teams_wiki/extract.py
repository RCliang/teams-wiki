"""Extract the content kinds the team selected.

Each kind is a closed extractor. Unselected kinds are omitted from the
document. The graph stage reads this output and does not parse the file again.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

WIKILINK_RE = re.compile(r"(?<!!)\[\[([^\]\n]+)\]\]")
MARKDOWN_LINK_RE = re.compile(
    r"(?<!!)\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)"
)
TAG_RE = re.compile(r"(?<!\S)#([\w][\w/-]*)", re.UNICODE)
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.*)$")
FENCE_OPEN_RE = re.compile(r"^(`{3,}|~{3,})(.*)$")


@dataclass(frozen=True, slots=True)
class _Parsed:
    relative_path: str
    frontmatter: dict
    prose: str
    links_prose: str
    code_blocks: list[dict]


def extract_text(
    relative_path: str,
    text: str,
    select: tuple[str, ...],
) -> tuple[dict, list[str]]:
    """Return extracted fields in selection order, plus per-file warnings."""

    warnings: list[str] = []
    frontmatter, body, frontmatter_warnings = _split_frontmatter(text)
    warnings.extend(f"{relative_path}: {warning}" for warning in frontmatter_warnings)
    prose, code_blocks, fence_warnings = _split_fences(body)
    warnings.extend(f"{relative_path}: {warning}" for warning in fence_warnings)
    parsed = _Parsed(
        relative_path=relative_path,
        frontmatter=frontmatter,
        prose=prose,
        links_prose=_strip_inline_code(prose),
        code_blocks=code_blocks,
    )
    headings = _headings(parsed)
    extracted: dict = {}
    for kind in select:
        if kind == "title":
            extracted[kind] = _title(parsed, headings)
        elif kind == "frontmatter":
            extracted[kind] = dict(frontmatter)
        elif kind == "headings":
            extracted[kind] = headings
        elif kind == "wikilinks":
            extracted[kind] = _wikilinks(parsed)
        elif kind == "markdown_links":
            extracted[kind] = _markdown_links(parsed)
        elif kind == "tags":
            extracted[kind] = _tags(parsed)
        elif kind == "code":
            extracted[kind] = [dict(block) for block in code_blocks]
        else:
            raise ValueError(f"unknown extraction kind {kind!r}")
    return extracted, warnings


def _title(parsed: _Parsed, headings: list[dict]) -> str:
    title = parsed.frontmatter.get("title")
    if isinstance(title, str) and title.strip():
        return title.strip()
    for heading in headings:
        if heading["level"] == 1:
            return heading["text"]
    return PurePosixPath(parsed.relative_path).stem


def _headings(parsed: _Parsed) -> list[dict]:
    headings: list[dict] = []
    seen: dict[str, int] = {}
    for line in parsed.prose.splitlines():
        match = HEADING_RE.match(line.strip())
        if not match:
            continue
        text = re.sub(r"\s+#+\s*$", "", match.group(2)).strip()
        if not text:
            continue
        anchor = _slug(text)
        seen[anchor] = seen.get(anchor, 0) + 1
        if seen[anchor] > 1:
            anchor = f"{anchor}-{seen[anchor]}"
        headings.append({"level": len(match.group(1)), "text": text, "anchor": anchor})
    return headings


def _wikilinks(parsed: _Parsed) -> list[dict]:
    links: list[dict] = []
    for match in WIKILINK_RE.finditer(parsed.links_prose):
        links.append(_parse_wikilink(match.group(1)))
    return links


def _parse_wikilink(inner: str) -> dict:
    label = None
    if "|" in inner:
        inner, raw_label = inner.split("|", 1)
        label = raw_label.strip() or None
    anchor = None
    if "#" in inner:
        raw_target, raw_anchor = inner.split("#", 1)
        anchor = raw_anchor.strip() or None
        target = raw_target.strip()
    else:
        target = inner.strip()
    return {"target": target, "anchor": anchor, "label": label}


def _markdown_links(parsed: _Parsed) -> list[dict]:
    links: list[dict] = []
    for match in MARKDOWN_LINK_RE.finditer(parsed.links_prose):
        label = match.group(1).strip() or None
        url = match.group(2).strip()
        if url.startswith("<") and url.endswith(">") and len(url) >= 2:
            url = url[1:-1].strip()
        if not url or url.startswith("#") or "://" in url or url.startswith(("mailto:", "//")):
            continue
        path, _, fragment = url.partition("#")
        path = path.split("?", 1)[0].strip()
        if not path:
            continue
        links.append({"target": path, "anchor": fragment or None, "label": label})
    return links


def _tags(parsed: _Parsed) -> list[str]:
    frontmatter = parsed.frontmatter
    if "tags" in frontmatter:
        values = _string_list(frontmatter.get("tags"))
    elif "tag" in frontmatter:
        values = _string_list(frontmatter.get("tag"))
    else:
        values = []
    for match in TAG_RE.finditer(parsed.links_prose):
        values.append(match.group(1))
    return _dedupe(values)


def _string_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        items: list[object] = list(value)
    elif isinstance(value, str):
        items = [part.strip() for part in value.split(",")]
    else:
        items = [value]
    result: list[str] = []
    for item in items:
        if not isinstance(item, str):
            if item is None or isinstance(item, bool):
                continue
            item = str(item)
        text = item.strip()
        if text.startswith("#"):
            text = text[1:].strip()
        if text:
            result.append(text)
    return result


def _dedupe(items: list[str]) -> list[str]:
    seen: list[str] = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def _slug(text: str) -> str:
    value = text.strip().lower()
    value = re.sub(r"[^\w\s-]", "", value, flags=re.UNICODE)
    value = re.sub(r"[\s_]+", "-", value)
    value = re.sub(r"-{2,}", "-", value).strip("-")
    return value or "section"


def _strip_inline_code(text: str) -> str:
    return re.sub(r"`+[^`\n]*`+", "", text)


def _split_fences(text: str) -> tuple[str, list[dict], list[str]]:
    prose: list[str] = []
    blocks: list[dict] = []
    warnings: list[str] = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        match = FENCE_OPEN_RE.match(lines[index])
        if not match:
            prose.append(lines[index])
            index += 1
            continue
        marker = match.group(1)
        info = match.group(2).strip()
        language = info.split()[0] if info else ""
        min_length = len(marker)
        closer = re.compile("^" + re.escape(marker[0]) + "{" + str(min_length) + r",}\s*$")
        body: list[str] = []
        index += 1
        closed = False
        while index < len(lines):
            if closer.match(lines[index]):
                closed = True
                index += 1
                break
            body.append(lines[index])
            index += 1
        blocks.append({"language": language, "text": "\n".join(body)})
        if not closed:
            warnings.append("unclosed code fence")
    return "\n".join(prose), blocks, warnings


def _split_frontmatter(text: str) -> tuple[dict, str, list[str]]:
    if text.startswith("\ufeff"):
        text = text[1:]
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text, []
    end = next((index for index in range(1, len(lines)) if lines[index].strip() == "---"), None)
    if end is None:
        return {}, text, ["could not parse frontmatter (missing closing ---)"]
    body = "\n".join(lines[end + 1 :])
    try:
        data = _parse_frontmatter_block("\n".join(lines[1:end]))
    except _FrontmatterError as exc:
        return {}, body, [f"could not parse frontmatter ({exc})"]
    return data, body, []


class _FrontmatterError(ValueError):
    pass


def _parse_frontmatter_block(block: str) -> dict:
    data: dict = {}
    lines = block.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip() or line.lstrip().startswith("#"):
            index += 1
            continue
        if line[0].isspace():
            raise _FrontmatterError(f"unexpected indent on line {index + 1}")
        if ":" not in line:
            raise _FrontmatterError(f"expected key: value on line {index + 1}")
        key, raw = line.split(":", 1)
        key = key.strip()
        if not re.fullmatch(r"[\w][\w.-]*", key, flags=re.UNICODE):
            raise _FrontmatterError(f"invalid key {key!r}")
        raw = raw.strip()
        if raw == "":
            items: list[object] = []
            index += 1
            while index < len(lines):
                item_match = re.match(r"^[ \t]+-[ \t]*(.*)$", lines[index])
                if not item_match:
                    break
                items.append(_parse_scalar(item_match.group(1)))
                index += 1
            data[key] = items
            continue
        data[key] = _parse_scalar(raw)
        index += 1
    return data


def _parse_scalar(raw: str):
    value = raw.strip()
    if value == "" or value in {"~", "null", "Null", "NULL"}:
        return None
    if value in {"true", "True", "TRUE"}:
        return True
    if value in {"false", "False", "FALSE"}:
        return False
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        inner = value[1:-1]
        if value[0] == '"':
            inner = inner.replace(r"\"", '"').replace(r"\n", "\n")
        return inner
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part) for part in _split_commas(inner)]
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    return value


def _split_commas(inner: str) -> list[str]:
    parts: list[str] = []
    buffer: list[str] = []
    quote: str | None = None
    for char in inner:
        if quote:
            buffer.append(char)
            if char == quote:
                quote = None
            continue
        if char in {'"', "'"}:
            quote = char
            buffer.append(char)
            continue
        if char == ",":
            parts.append("".join(buffer))
            buffer = []
            continue
        buffer.append(char)
    parts.append("".join(buffer))
    return parts
