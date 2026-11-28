import json
from pathlib import Path

from teams_wiki.config import load_config, parse_config
from teams_wiki.pipeline import compile_wiki
from tests.helpers import write_tree

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "team-wiki"


def test_the_same_files_follow_extraction_and_graph_config(tmp_path):
    write_tree(
        tmp_path,
        {
            "docs/guide.md": (
                "---\n"
                "title: Guide\n"
                "tags: [alpha]\n"
                "---\n"
                "\n"
                "# Guide\n"
                "\n"
                "See [[setup]].\n"
                "\n"
                "## Install\n"
            ),
            "docs/setup.md": "# Setup\n",
        },
    )
    linked = compile_wiki(
        parse_config(
            {
                "sources": [{"path": "docs"}],
                "extraction": {"select": ["title", "wikilinks"]},
                "graph": {"link_edges": True, "tag_nodes": False, "heading_nodes": False},
            }
        ),
        tmp_path,
    )
    tagged = compile_wiki(
        parse_config(
            {
                "sources": [{"path": "docs"}],
                "extraction": {"select": ["tags"]},
                "graph": {"link_edges": False, "tag_nodes": True},
            }
        ),
        tmp_path,
    )

    guide = next(document for document in linked.documents if document["id"] == "docs/guide")
    assert set(guide["extracted"]) == {"title", "wikilinks"}
    assert {node["kind"] for node in linked.graph["nodes"]} == {"page"}
    assert linked.graph["edges"] == [
        {
            "source": "page:docs/guide",
            "target": "page:docs/setup",
            "kind": "link",
            "via": "wikilinks",
        }
    ]
    page = next(node for node in linked.graph["nodes"] if node["id"] == "page:docs/guide")
    assert page["label"] == "Guide"

    tagged_guide = next(document for document in tagged.documents if document["id"] == "docs/guide")
    assert tagged_guide["extracted"] == {"tags": ["alpha"]}
    assert {node["kind"] for node in tagged.graph["nodes"]} == {"page", "tag"}
    assert tagged.graph["edges"] == [
        {"source": "page:docs/guide", "target": "tag:alpha", "kind": "tag"}
    ]
    tagged_page = next(node for node in tagged.graph["nodes"] if node["id"] == "page:docs/guide")
    assert tagged_page["label"] == "guide"


def test_duplicate_page_ids_and_invalid_utf8_are_warnings(tmp_path):
    write_tree(tmp_path, {"docs/guide.md": "# First\n", "docs/ok.md": "# OK\n"})
    (tmp_path / "docs" / "guide.mdx").write_text("# Second\n", encoding="utf-8")
    (tmp_path / "docs" / "bad.md").write_bytes(b"\xff\xfe # no")
    result = compile_wiki(parse_config({"sources": [{"path": "docs"}]}), tmp_path)

    assert [document["id"] for document in result.documents] == ["docs/guide", "docs/ok"]
    assert result.documents[0]["extracted"]["title"] == "First"
    assert result.warnings == [
        "skipped docs/bad.md: not valid UTF-8",
        "duplicate page id 'docs/guide' from docs/guide.mdx; skipped",
    ]


def test_example_workspace_compiles_the_configured_graph():
    result = compile_wiki(load_config(EXAMPLE / "wiki.config.toml"), EXAMPLE)
    payload = result.to_dict()
    json.dumps(payload, ensure_ascii=False)

    assert [document["id"] for document in result.documents] == [
        "docs/guide",
        "docs/index",
        "notes/scratch",
    ]
    assert result.warnings == []
    guide = result.documents[0]
    assert guide["extracted"]["title"] == "指南"
    assert guide["extracted"]["wikilinks"] == []
    assert guide["extracted"]["code"] == [{"language": "sh", "text": "echo [[not-a-page]]"}]
    index = result.documents[1]
    assert index["extracted"]["title"] == "团队首页"

    node_ids = {node["id"] for node in result.graph["nodes"]}
    assert "page:docs/drafts/secret" not in node_ids
    assert "dir:docs/drafts" not in node_ids
    assert "page:not-a-page" not in node_ids
    assert "heading:docs/guide#安装" in node_ids
    assert "tag:wiki" in node_ids
    assert "tag:onboarding" in node_ids

    link_edges = [edge for edge in result.graph["edges"] if edge["kind"] == "link"]
    assert {
        (edge["source"], edge["target"], edge["via"]) for edge in link_edges
    } == {
        ("page:docs/index", "page:docs/guide", "wikilinks"),
        ("page:docs/index", "page:notes/scratch", "wikilinks"),
        ("page:docs/guide", "page:docs/index", "markdown_links"),
        ("page:notes/scratch", "page:docs/guide", "wikilinks"),
    }
