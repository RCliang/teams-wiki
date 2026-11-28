from teams_wiki.discover import discover_folders


class Listing:
    def __init__(self, folders):
        self.folders = folders
        self.listed: list[str] = []

    def list_folder_files(self, folder_token):
        self.listed.append(folder_token)
        return self.folders[folder_token]


def test_walks_nested_folders_and_keeps_docx_only():
    client = Listing(
        {
            "fldRoot": [
                {"token": "shtSheet", "name": "Sheet", "type": "sheet", "url": "https://feishu.cn/sheets/shtSheet"},
                {"token": "fldChild", "name": "Nested", "type": "folder", "url": "https://feishu.cn/drive/folder/fldChild"},
                {
                    "token": "doxDirect",
                    "name": "Direct",
                    "type": "docx",
                    "url": "https://feishu.cn/docx/doxDirect",
                    "parent_token": "fldRoot",
                },
                {"token": "docOld", "name": "Old", "type": "doc", "url": "https://feishu.cn/docs/docOld"},
                {
                    "token": "nodShortcut",
                    "name": "Shortcut doc",
                    "type": "shortcut",
                    "url": "https://feishu.cn/docx/doxViaShortcut",
                    "shortcut_info": {"target_type": "docx", "target_token": "doxViaShortcut"},
                },
                {
                    "token": "nodFolder",
                    "name": "Elsewhere",
                    "type": "shortcut",
                    "shortcut_info": {"target_type": "folder", "target_token": "fldElsewhere"},
                },
            ],
            "fldChild": [
                {
                    "token": "doxNested",
                    "name": "Nested doc",
                    "type": "docx",
                    "url": "https://feishu.cn/docx/doxNested",
                    "parent_token": "fldChild",
                }
            ],
            "fldElsewhere": [
                {"token": "doxHidden", "name": "Hidden", "type": "docx", "url": "https://feishu.cn/docx/doxHidden"}
            ],
        }
    )

    found, warnings = discover_folders(("fldRoot",), client)

    assert [doc.token for doc in found] == ["doxDirect", "doxNested", "doxViaShortcut"]
    assert found[1].folder == "fldRoot"
    assert found[1].parent_token == "fldChild"
    assert client.listed == ["fldRoot", "fldChild"]
    assert "fldElsewhere" not in client.listed
    assert warnings == [
        "skipped old doc docOld under fldRoot; only docx cloud docs are extracted",
        "skipped shortcut folder 'Elsewhere' under fldRoot; folder shortcuts are not followed",
    ]


def test_duplicate_docx_keeps_the_first_folder():
    client = Listing(
        {
            "fldA": [{"token": "doxShared", "name": "Shared", "type": "docx", "url": "https://feishu.cn/docx/doxShared"}],
            "fldB": [{"token": "doxShared", "name": "Shared again", "type": "docx", "url": "https://feishu.cn/docx/doxShared"}],
        }
    )

    found, warnings = discover_folders(("fldA", "fldB"), client)

    assert [(doc.token, doc.folder, doc.name) for doc in found] == [("doxShared", "fldA", "Shared")]
    assert warnings == ["skipped duplicate docx doxShared from folder fldB"]
