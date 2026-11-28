"""Load the team wiki config.

The compile stages are fixed. This phase's config names one or more
Feishu drive folders. Extraction is docx cloud docs, and the graph is
one node per doc with edges for links between those docs.
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass
from pathlib import Path

from teams_wiki.errors import WikiError

TOP_LEVEL_KEYS = ("folders",)


class ConfigError(WikiError):
    """The config is missing, unreadable, or fails validation."""

    def __init__(self, errors: list[str]):
        self.errors = list(errors)
        super().__init__("\n".join(self.errors))


@dataclass(frozen=True, slots=True)
class WikiConfig:
    folders: tuple[str, ...]


def load_config(path: Path | str) -> WikiConfig:
    file = Path(path)
    if not file.is_file():
        raise ConfigError([f"config file {file} does not exist"])
    try:
        text = file.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ConfigError([f"config file {file} is not valid UTF-8"]) from exc
    suffix = file.suffix.lower()
    if suffix == ".toml":
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError([f"could not parse {file}: {exc}"]) from exc
    elif suffix == ".json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ConfigError([f"could not parse {file}: {exc}"]) from exc
    else:
        raise ConfigError([f"config file {file} must be .toml or .json"])
    return parse_config(data)


def parse_config(data: object) -> WikiConfig:
    if not isinstance(data, dict):
        raise ConfigError(["config must be a table"])
    errors: list[str] = []
    for key in sorted(set(data) - set(TOP_LEVEL_KEYS)):
        errors.append(f"unknown config key {key!r}")
    folders = _parse_folders(data.get("folders"), errors)
    if errors:
        raise ConfigError(errors)
    return WikiConfig(folders=tuple(folders))


def _parse_folders(value: object, errors: list[str]) -> list[str]:
    if not isinstance(value, list):
        errors.append("folders must list one or more Feishu drive folder tokens")
        return []
    if not value:
        errors.append("folders must list one or more Feishu drive folder tokens")
        return []
    folders: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            errors.append(f"folders[{index}] must be a Feishu drive folder token")
            continue
        token = item.strip()
        if any(char.isspace() for char in token):
            errors.append(f"folders[{index}] must be a Feishu drive folder token")
            continue
        if token not in folders:
            folders.append(token)
    return folders
