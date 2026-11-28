"""Find docx cloud docs under configured Feishu drive folders.

``GET /open-apis/drive/v1/files`` lists one folder level. Nested folders
are walked by calling it again. Wiki spaces are not a folder type here
and are not requested. Only ``docx`` files are compiled.
"""

from __future__ import annotations

from dataclasses import dataclass

DOCX = "docx"
FOLDER = "folder"
OLD_DOC = "doc"
SHORTCUT = "shortcut"


@dataclass(frozen=True, slots=True)
class CloudDoc:
    token: str
    name: str
    url: str
    folder: str
    parent_token: str


def discover_folders(folders: tuple[str, ...], client) -> tuple[list[CloudDoc], list[str]]:
    """Return docx files under ``folders``, including nested drive folders."""

    docs: dict[str, CloudDoc] = {}
    warnings: list[str] = []
    seen_folders: set[str] = set()
    queue: list[tuple[str, str]] = [(token, token) for token in folders]
    while queue:
        folder_token, root = queue.pop(0)
        if folder_token in seen_folders:
            continue
        seen_folders.add(folder_token)
        files = client.list_folder_files(folder_token)
        ordered = sorted(
            (item for item in files if isinstance(item, dict)),
            key=lambda item: str(item.get("token") or ""),
        )
        for item in ordered:
            _consider(item, root, folder_token, docs, queue, warnings)
    return [docs[token] for token in sorted(docs)], warnings


def _consider(
    item: dict,
    root: str,
    parent: str,
    docs: dict[str, CloudDoc],
    queue: list[tuple[str, str]],
    warnings: list[str],
) -> None:
    file_type = item.get("type")
    token = item.get("token")
    if file_type == FOLDER and isinstance(token, str) and token:
        queue.append((token, root))
        return
    if file_type == DOCX and isinstance(token, str) and token:
        _add_doc(token, item, root, parent, docs, warnings)
        return
    if file_type == OLD_DOC and isinstance(token, str) and token:
        warnings.append(
            f"skipped old doc {token} under {parent}; only docx cloud docs are extracted"
        )
        return
    if file_type != SHORTCUT:
        return
    info = item.get("shortcut_info")
    if not isinstance(info, dict):
        return
    target_type = info.get("target_type")
    target = info.get("target_token")
    if target_type == DOCX and isinstance(target, str) and target:
        _add_doc(target, item, root, parent, docs, warnings)
        return
    if target_type == OLD_DOC and isinstance(target, str) and target:
        warnings.append(
            f"skipped old doc {target} under {parent}; only docx cloud docs are extracted"
        )
        return
    if target_type == FOLDER:
        label = item.get("name") if isinstance(item.get("name"), str) else token
        warnings.append(
            f"skipped shortcut folder {label!r} under {parent}; folder shortcuts are not followed"
        )


def _add_doc(
    token: str,
    item: dict,
    root: str,
    parent: str,
    docs: dict[str, CloudDoc],
    warnings: list[str],
) -> None:
    if token in docs:
        warnings.append(f"skipped duplicate docx {token} from folder {root}")
        return
    name = item.get("name") if isinstance(item.get("name"), str) else token
    url = item.get("url") if isinstance(item.get("url"), str) else ""
    docs[token] = CloudDoc(
        token=token,
        name=name,
        url=url,
        folder=root,
        parent_token=parent,
    )
