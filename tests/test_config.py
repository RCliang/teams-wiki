import json

import pytest

from teams_wiki.config import ConfigError, load_config, parse_config


def test_folders_are_the_only_config():
    config = parse_config({"folders": ["fldRoot", " fldChild ", "fldRoot"]})

    assert config.folders == ("fldRoot", "fldChild")


def test_rejects_local_source_config():
    with pytest.raises(ConfigError) as raised:
        parse_config(
            {
                "sources": [{"path": "docs", "include": ["**/*.md"]}],
                "extraction": {"select": ["wikilinks"]},
                "folders": [],
            }
        )

    message = str(raised.value)
    assert "unknown config key 'extraction'" in message
    assert "unknown config key 'sources'" in message
    assert "folders must list one or more" in message


def test_loads_toml_and_json(tmp_path):
    toml_path = tmp_path / "wiki.config.toml"
    toml_path.write_text('folders = ["fldRoot"]\n', encoding="utf-8")
    json_path = tmp_path / "wiki.config.json"
    json_path.write_text(json.dumps({"folders": ["fldRoot"]}), encoding="utf-8")

    assert load_config(toml_path) == load_config(json_path)


def test_rejects_unsupported_suffix(tmp_path):
    path = tmp_path / "wiki.yaml"
    path.write_text("folders: []\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="must be .toml or .json"):
        load_config(path)
