from teams_wiki.config import parse_config
from teams_wiki.pipeline import compile_wiki


class FakeFeishu:
    def __init__(self):
        self.folders = {
            "fldRoot": [
                {"token": "fldChild", "name": "Child", "type": "folder"},
                {
                    "token": "doxGuide",
                    "name": "Guide file",
                    "type": "docx",
                    "url": "https://example.feishu.cn/docx/doxGuide",
                },
                {"token": "shtSheet", "name": "Sheet", "type": "sheet"},
            ],
            "fldChild": [
                {
                    "token": "doxNotes",
                    "name": "Notes file",
                    "type": "docx",
                    "url": "https://example.feishu.cn/docx/doxNotes",
                }
            ],
        }
        self.blocks = {
            "doxGuide": [
                {
                    "block_id": "page",
                    "block_type": 1,
                    "page": {"elements": [{"text_run": {"content": "指南"}}]},
                },
                {
                    "block_id": "body",
                    "block_type": 2,
                    "text": {
                        "elements": [
                            {
                                "mention_doc": {
                                    "token": "doxNotes",
                                    "obj_type": 22,
                                    "url": "https%3A%2F%2Fexample.feishu.cn%2Fdocx%2FdoxNotes",
                                }
                            },
                            {"mention_doc": {"token": "doxOutside", "obj_type": 22}},
                        ]
                    },
                },
            ],
            "doxNotes": [
                {
                    "block_id": "page",
                    "block_type": 1,
                    "page": {"elements": [{"text_run": {"content": "笔记"}}]},
                }
            ],
        }

    def list_folder_files(self, folder_token):
        return self.folders[folder_token]

    def get_document(self, document_id):
        title = "指南" if document_id == "doxGuide" else "笔记"
        return {"document_id": document_id, "title": title, "revision_id": 1}

    def list_blocks(self, document_id):
        return self.blocks[document_id]


def test_compile_links_docx_files_found_in_nested_folders():
    result = compile_wiki(parse_config({"folders": ["fldRoot"]}), FakeFeishu())

    assert [document["id"] for document in result.documents] == ["doxGuide", "doxNotes"]
    guide = result.documents[0]
    assert guide["folder"] == "fldRoot"
    assert guide["extracted"]["title"] == "指南"
    assert [block["block_id"] for block in guide["extracted"]["blocks"]] == ["body"]
    notes = result.documents[1]
    assert notes["parent_token"] == "fldChild"
    assert result.graph["nodes"][0]["label"] == "指南"
    assert result.graph["edges"] == [
        {
            "source": "docx:doxGuide",
            "target": "docx:doxNotes",
            "kind": "link",
            "via": "mention_doc",
        }
    ]
    assert result.warnings == ["unresolved docx link 'doxOutside' in doxGuide; ignored"]
