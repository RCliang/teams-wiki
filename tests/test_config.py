import json

import pytest

from teams_wiki.config import (
    DEFAULT_EXTRACTION,
    ConfigError,
    load_config,
    parse_config,
)


def test_defaults_select_links_and_leave_extra_graph_nodes_off():
    config = parse_config({"sources": [{"path": "docs"}]})

    assert config.sources[0].path == "docs"
    assert config.sources[0].include == ("**/*.md", "**/*.mdx")
    assert config.extraction.select == DEFAULT_EXTRACTION
    assert config.graph.link_edges is True
    assert config.graph.link_kinds == ("wikilinks", "markdown_links")
    assert config.graph.unresolved_links == "stub"
    assert config.graph.tag_nodes is False
    assert config.graph.heading_nodes is False
    assert config.graph.directory_nodes is False


def test_link_kinds_default_to_the_selected_link_extractors():
    config = parse_config(
        {"sources": [{"path": "docs"}], "extraction": {"select": ["title", "wikilinks"]}}
    )

    assert config.graph.link_kinds == ("wikilinks",)


def test_reports_schema_and_graph_dependency_errors_together():
    with pytest.raises(ConfigError) as raised:
        parse_config(
            {
                "theme": "dark",
                "sources": [{"path": "../outside"}],
                "extraction": {"select": ["title"]},
                "graph": {
                    "tag_nodes": True,
                    "heading_nodes": True,
                    "link_kinds": ["wikilinks"],
                },
            }
        )

    message = str(raised.value)
    assert "unknown config key 'theme'" in message
    assert "sources[0].path must be a relative directory" in message
    assert "graph.tag_nodes requires extraction.select to include 'tags'" in message
    assert "graph.heading_nodes requires extraction.select to include 'headings'" in message
    assert "graph.link_kinds includes 'wikilinks'" in message


def test_rejects_unknown_extraction_kind_and_non_boolean_graph_flag():
    with pytest.raises(ConfigError) as raised:
        parse_config(
            {
                "sources": [{"path": "docs", "include": []}],
                "extraction": {"select": ["summary"]},
                "graph": {"link_edges": "true", "unresolved_links": "drop"},
            }
        )

    message = str(raised.value)
    assert "unknown kinds ['summary']" in message
    assert "include must list at least one glob" in message
    assert "graph.link_edges must be a boolean" in message
    assert "graph.unresolved_links must be 'stub' or 'ignore'" in message


def test_loads_toml_and_json(tmp_path):
    toml_path = tmp_path / "wiki.config.toml"
    toml_path.write_text(
        '\n'.join(
            [
                "[[sources]]",
                'path = "notes"',
                'include = ["*.md"]',
                "",
                "[extraction]",
                'select = ["tags"]',
                "",
                "[graph]",
                "link_edges = false",
                "tag_nodes = true",
                "",
            ]
        ),
        encoding="utf-8",
    )
    json_path = tmp_path / "wiki.config.json"
    json_path.write_text(
        json.dumps(
            {
                "sources": [{"path": "notes", "include": ["*.md"]}],
                "extraction": {"select": ["tags"]},
                "graph": {"link_edges": False, "tag_nodes": True},
            }
        ),
        encoding="utf-8",
    )

    assert load_config(toml_path) == load_config(json_path)


def test_rejects_unsupported_config_suffix(tmp_path):
    path = tmp_path / "wiki.yaml"
    path.write_text("sources: []\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="must be .toml or .json"):
        load_config(path)
