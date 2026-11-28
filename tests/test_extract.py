from teams_wiki.discover import CloudDoc
from teams_wiki.extract import extract_document, extract_links


def _blocks():
    return [
        {
            "block_id": "page",
            "block_type": 1,
            "page": {"elements": [{"text_run": {"content": "标题"}}]},
        },
        {
            "block_id": "body",
            "block_type": 2,
            "text": {
                "elements": [
                    {
                        "mention_doc": {
                            "token": "doxTarget",
                            "obj_type": 22,
                            "url": "https%3A%2F%2Fexample.feishu.cn%2Fdocx%2FdoxTarget",
                        }
                    },
                    {
                        "mention_doc": {
                            "token": "wikNode",
                            "obj_type": 16,
                            "url": "https%3A%2F%2Fexample.feishu.cn%2Fwiki%2FwikNode",
                        }
                    },
                    {
                        "text_run": {
                            "content": "sheet",
                            "text_element_style": {
                                "link": {"url": "https%3A%2F%2Fexample.feishu.cn%2Fsheets%2FshtSheet"}
                            },
                        }
                    },
                    {
                        "text_run": {
                            "content": "other doc",
                            "text_element_style": {
                                "link": {"url": "https%3A%2F%2Fexample.feishu.cn%2Fdocx%2FdoxFromUrl"}
                            },
                        }
                    },
                ]
            },
        },
        {
            "block_id": "sync",
            "block_type": 50,
            "reference_synced": {
                "source_document_id": "doxSynced",
                "source_block_id": "block",
            },
        },
    ]


def test_links_are_docx_mentions_urls_and_synced_sources():
    assert extract_links(_blocks()) == [
        {
            "token": "doxTarget",
            "via": "mention_doc",
            "url": "https://example.feishu.cn/docx/doxTarget",
        },
        {
            "token": "doxFromUrl",
            "via": "link",
            "url": "https://example.feishu.cn/docx/doxFromUrl",
        },
        {"token": "doxSynced", "via": "reference_synced"},
    ]


def test_extract_keeps_title_and_body_blocks():
    class Client:
        def get_document(self, document_id):
            assert document_id == "doxSource"
            return {"document_id": document_id, "title": "云文档", "revision_id": 3}

        def list_blocks(self, document_id):
            assert document_id == "doxSource"
            return _blocks()

    extracted = extract_document(
        CloudDoc("doxSource", "file name", "https://feishu.cn/docx/doxSource", "fldRoot", "fldRoot"),
        Client(),
    )

    assert extracted["title"] == "云文档"
    assert [block["block_id"] for block in extracted["blocks"]] == ["body", "sync"]
    assert [link["token"] for link in extracted["links"]] == ["doxTarget", "doxFromUrl", "doxSynced"]
