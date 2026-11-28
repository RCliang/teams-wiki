"""Extract a docx cloud doc: title, body blocks, and links to other docx docs.

Title comes from ``GET /docx/v1/documents/:document_id``. Blocks come from
``GET /docx/v1/documents/:document_id/blocks``. The page block (type 1)
is the document root, so body blocks are the rest. Links are ``mention_doc``
entries of obj_type 22 (Docx), docx URLs on text-run links, and
``reference_synced.source_document_id``.
"""

from __future__ import annotations

import re
import urllib.parse

from teams_wiki.discover import CloudDoc

PAGE_BLOCK = 1
DOCX_OBJ_TYPE = 22
TOKEN_RE = re.compile(r"^[A-Za-z0-9]+$")


def extract_document(doc: CloudDoc, client) -> dict:
    document = client.get_document(doc.token)
    blocks = client.list_blocks(doc.token)
    title = document.get("title")
    if not isinstance(title, str) or not title.strip():
        title = doc.name
    body = [block for block in blocks if block.get("block_type") != PAGE_BLOCK]
    return {
        "title": title.strip(),
        "blocks": body,
        "links": extract_links(blocks),
    }


def extract_links(blocks: list[dict]) -> list[dict]:
    links: list[dict] = []
    seen: set[str] = set()
    for block in blocks:
        for link in _block_links(block):
            if link["token"] in seen:
                continue
            seen.add(link["token"])
            links.append(link)
    return links


def _block_links(block: dict) -> list[dict]:
    links: list[dict] = []
    for element in _elements(block):
        mention = element.get("mention_doc")
        if isinstance(mention, dict) and mention.get("obj_type") == DOCX_OBJ_TYPE:
            token = mention.get("token")
            if isinstance(token, str) and token:
                links.append(_link(token, "mention_doc", mention.get("url")))
        text_run = element.get("text_run")
        if isinstance(text_run, dict):
            style = text_run.get("text_element_style")
            link = style.get("link") if isinstance(style, dict) else None
            url = link.get("url") if isinstance(link, dict) else None
            if isinstance(url, str):
                token = docx_token_from_url(url)
                if token:
                    links.append(_link(token, "link", url))
    synced = block.get("reference_synced")
    if isinstance(synced, dict):
        token = synced.get("source_document_id")
        if isinstance(token, str) and token:
            links.append(_link(token, "reference_synced", None))
    return links


def _elements(block: dict) -> list[dict]:
    elements: list[dict] = []
    for value in block.values():
        if isinstance(value, dict) and isinstance(value.get("elements"), list):
            elements.extend(item for item in value["elements"] if isinstance(item, dict))
    return elements


def _link(token: str, via: str, url: object) -> dict:
    link = {"token": token, "via": via}
    if isinstance(url, str) and url:
        link["url"] = urllib.parse.unquote(url)
    return link


def docx_token_from_url(url: str) -> str | None:
    decoded = urllib.parse.unquote(url)
    path = urllib.parse.urlparse(decoded).path
    parts = [part for part in path.split("/") if part]
    for index, part in enumerate(parts[:-1]):
        if part != "docx":
            continue
        token = parts[index + 1]
        if TOKEN_RE.fullmatch(token):
            return token
    return None
