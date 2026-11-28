from teams_wiki.graph import build_graph


def test_edges_connect_discovered_docs_only():
    documents = [
        {
            "id": "doxA",
            "url": "https://feishu.cn/docx/doxA",
            "folder": "fldRoot",
            "extracted": {
                "title": "A",
                "links": [
                    {"token": "doxB", "via": "mention_doc"},
                    {"token": "doxA", "via": "mention_doc"},
                    {"token": "doxMissing", "via": "link"},
                ],
            },
        },
        {
            "id": "doxB",
            "url": "https://feishu.cn/docx/doxB",
            "folder": "fldRoot",
            "extracted": {"title": "B", "links": []},
        },
    ]

    graph, warnings = build_graph(documents)

    assert graph == {
        "nodes": [
            {
                "id": "docx:doxA",
                "kind": "docx",
                "label": "A",
                "token": "doxA",
                "url": "https://feishu.cn/docx/doxA",
                "folder": "fldRoot",
            },
            {
                "id": "docx:doxB",
                "kind": "docx",
                "label": "B",
                "token": "doxB",
                "url": "https://feishu.cn/docx/doxB",
                "folder": "fldRoot",
            },
        ],
        "edges": [
            {
                "source": "docx:doxA",
                "target": "docx:doxB",
                "kind": "link",
                "via": "mention_doc",
            }
        ],
    }
    assert warnings == ["unresolved docx link 'doxMissing' in doxA; ignored"]
