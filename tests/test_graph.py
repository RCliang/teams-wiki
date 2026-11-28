from teams_wiki.config import parse_config
from teams_wiki.graph import build_graph


def _graph(**graph):
    return parse_config(
        {
            "sources": [{"path": "docs"}],
            "extraction": {
                "select": [
                    "title",
                    "frontmatter",
                    "headings",
                    "wikilinks",
                    "markdown_links",
                    "tags",
                ]
            },
            "graph": graph,
        }
    ).graph


def _guide_docs():
    return [
        {
            "id": "docs/guide",
            "source": "docs",
            "path": "docs/guide.md",
            "extracted": {
                "title": "Guide",
                "frontmatter": {"aliases": ["The Guide"]},
                "wikilinks": [{"target": "setup", "anchor": "install", "label": "Setup"}],
                "markdown_links": [{"target": "shot.png", "anchor": None, "label": "shot"}],
                "tags": ["alpha"],
                "headings": [
                    {"level": 1, "text": "Guide", "anchor": "guide"},
                    {"level": 2, "text": "Install", "anchor": "install"},
                ],
            },
        },
        {
            "id": "docs/setup",
            "source": "docs",
            "path": "docs/setup.md",
            "extracted": {"title": "Setup", "tags": [], "headings": [], "wikilinks": []},
        },
    ]


def test_graph_flags_add_only_the_requested_node_kinds():
    documents = _guide_docs()
    full, warnings = build_graph(
        documents,
        _graph(
            link_kinds=["wikilinks"],
            tag_nodes=True,
            heading_nodes=True,
            directory_nodes=True,
        ),
    )
    links_only, _ = build_graph(documents, _graph(link_kinds=["wikilinks"]))

    assert warnings == []
    assert full == {
        "nodes": [
            {"id": "dir:docs", "kind": "directory", "label": "docs", "path": "docs"},
            {
                "id": "heading:docs/guide#guide",
                "kind": "heading",
                "label": "Guide",
                "path": "docs/guide.md",
                "level": 1,
            },
            {
                "id": "heading:docs/guide#install",
                "kind": "heading",
                "label": "Install",
                "path": "docs/guide.md",
                "level": 2,
            },
            {
                "id": "page:docs/guide",
                "kind": "page",
                "label": "Guide",
                "path": "docs/guide.md",
                "source": "docs",
            },
            {
                "id": "page:docs/setup",
                "kind": "page",
                "label": "Setup",
                "path": "docs/setup.md",
                "source": "docs",
            },
            {"id": "tag:alpha", "kind": "tag", "label": "alpha"},
        ],
        "edges": [
            {"source": "dir:docs", "target": "page:docs/guide", "kind": "contains"},
            {"source": "dir:docs", "target": "page:docs/setup", "kind": "contains"},
            {
                "source": "heading:docs/guide#guide",
                "target": "heading:docs/guide#install",
                "kind": "heading",
            },
            {
                "source": "page:docs/guide",
                "target": "heading:docs/guide#guide",
                "kind": "heading",
            },
            {
                "source": "page:docs/guide",
                "target": "page:docs/setup",
                "kind": "link",
                "via": "wikilinks",
                "anchor": "install",
                "label": "Setup",
            },
            {"source": "page:docs/guide", "target": "tag:alpha", "kind": "tag"},
        ],
    }
    assert {node["kind"] for node in links_only["nodes"]} == {"page"}
    assert links_only["edges"] == [
        {
            "source": "page:docs/guide",
            "target": "page:docs/setup",
            "kind": "link",
            "via": "wikilinks",
            "anchor": "install",
            "label": "Setup",
        }
    ]


def test_nested_directories_connect_parent_to_child():
    graph, warnings = build_graph(
        [
            {
                "id": "docs/guide/install",
                "source": "docs",
                "path": "docs/guide/install.md",
                "extracted": {},
            }
        ],
        _graph(directory_nodes=True, link_edges=False),
    )

    assert warnings == []
    assert [edge for edge in graph["edges"] if edge["kind"] == "contains"] == [
        {"source": "dir:docs", "target": "dir:docs/guide", "kind": "contains"},
        {
            "source": "dir:docs/guide",
            "target": "page:docs/guide/install",
            "kind": "contains",
        },
    ]


def test_unresolved_links_follow_stub_or_ignore():
    documents = [
        {
            "id": "docs/a",
            "source": "docs",
            "path": "docs/a.md",
            "extracted": {
                "wikilinks": [{"target": "missing", "anchor": None, "label": None}]
            },
        }
    ]

    stubbed, stub_warnings = build_graph(documents, _graph(link_kinds=["wikilinks"]))
    ignored, ignore_warnings = build_graph(
        documents, _graph(link_kinds=["wikilinks"], unresolved_links="ignore")
    )

    assert [node["id"] for node in stubbed["nodes"]] == ["page:docs/a", "page:missing"]
    assert stubbed["nodes"][1]["stub"] is True
    assert stubbed["edges"] == [
        {
            "source": "page:docs/a",
            "target": "page:missing",
            "kind": "link",
            "via": "wikilinks",
        }
    ]
    assert stub_warnings == ["unresolved wikilink 'missing' in docs/a.md; created stub page:missing"]
    assert [node["id"] for node in ignored["nodes"]] == ["page:docs/a"]
    assert ignored["edges"] == []
    assert ignore_warnings == ["unresolved wikilink 'missing' in docs/a.md; ignored"]


def test_ambiguous_wikilink_does_not_guess():
    graph, warnings = build_graph(
        [
            {
                "id": "docs/a",
                "source": "docs",
                "path": "docs/a.md",
                "extracted": {"wikilinks": [{"target": "setup", "anchor": None, "label": None}]},
            },
            {"id": "docs/setup", "source": "docs", "path": "docs/setup.md", "extracted": {}},
            {"id": "notes/setup", "source": "notes", "path": "notes/setup.md", "extracted": {}},
        ],
        _graph(link_kinds=["wikilinks"], unresolved_links="stub"),
    )

    assert graph["edges"] == []
    assert all(node.get("stub") is not True for node in graph["nodes"])
    assert warnings == [
        "ambiguous wikilink 'setup' in docs/a.md matches docs/setup, notes/setup"
    ]


def test_aliases_resolve_only_from_extracted_frontmatter():
    linked = [
        {
            "id": "docs/guide",
            "source": "docs",
            "path": "docs/guide.md",
            "extracted": {"frontmatter": {"aliases": ["The Guide"]}},
        },
        {
            "id": "notes/a",
            "source": "notes",
            "path": "notes/a.md",
            "extracted": {
                "wikilinks": [{"target": "The Guide", "anchor": None, "label": None}]
            },
        },
    ]
    without_frontmatter = [
        {"id": "docs/guide", "source": "docs", "path": "docs/guide.md", "extracted": {}},
        linked[1],
    ]

    resolved, resolved_warnings = build_graph(linked, _graph(link_kinds=["wikilinks"]))
    missing, _ = build_graph(
        without_frontmatter, _graph(link_kinds=["wikilinks"], unresolved_links="ignore")
    )

    assert resolved_warnings == []
    assert resolved["edges"] == [
        {
            "source": "page:notes/a",
            "target": "page:docs/guide",
            "kind": "link",
            "via": "wikilinks",
        }
    ]
    assert missing["edges"] == []


def test_markdown_links_resolve_relative_paths_and_skip_assets():
    graph, warnings = build_graph(
        [
            {
                "id": "docs/guide",
                "source": "docs",
                "path": "docs/guide.md",
                "extracted": {
                    "markdown_links": [
                        {"target": "../notes/setup.md", "anchor": None, "label": "notes"},
                        {"target": "shot.png", "anchor": None, "label": "shot"},
                        {"target": "../../outside.md", "anchor": None, "label": "out"},
                    ]
                },
            },
            {
                "id": "notes/setup",
                "source": "notes",
                "path": "notes/setup.md",
                "extracted": {},
            },
        ],
        _graph(link_kinds=["markdown_links"]),
    )

    assert graph["edges"] == [
        {
            "source": "page:docs/guide",
            "target": "page:notes/setup",
            "kind": "link",
            "via": "markdown_links",
            "label": "notes",
        }
    ]
    assert all(not node.get("stub") for node in graph["nodes"])
    assert warnings == [
        "markdown link '../../outside.md' in docs/guide.md escapes the workspace; ignored"
    ]
