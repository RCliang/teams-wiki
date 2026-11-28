import json

from teams_wiki.cli import main


class FakeFeishu:
    def list_folder_files(self, folder_token):
        return [
            {
                "token": "doxGuide",
                "name": "Guide",
                "type": "docx",
                "url": "https://example.feishu.cn/docx/doxGuide",
            }
        ]

    def get_document(self, document_id):
        return {"document_id": document_id, "title": "指南", "revision_id": 1}

    def list_blocks(self, document_id):
        return [{"block_id": "page", "block_type": 1, "page": {"elements": []}}]


def test_cli_writes_compile_json(tmp_path, capsys):
    config = tmp_path / "wiki.config.toml"
    config.write_text('folders = ["fldRoot"]\n', encoding="utf-8")
    out = tmp_path / "build" / "wiki.json"

    code = main(
        ["--config", str(config), "--out", str(out)],
        client=FakeFeishu(),
    )

    assert code == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["documents"][0]["extracted"]["title"] == "指南"
    assert payload["graph"]["nodes"][0]["kind"] == "docx"
    captured = capsys.readouterr()
    assert "compiled 1 documents, 1 nodes, 0 edges" in captured.out


def test_cli_names_missing_feishu_credentials(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("FEISHU_APP_ID", raising=False)
    monkeypatch.delenv("FEISHU_APP_SECRET", raising=False)
    config = tmp_path / "wiki.config.toml"
    config.write_text('folders = ["fldRoot"]\n', encoding="utf-8")
    out = tmp_path / "wiki.json"

    code = main(["--config", str(config), "--out", str(out)])

    assert code == 2
    assert not out.exists()
    captured = capsys.readouterr()
    assert "FEISHU_APP_ID" in captured.err
    assert "FEISHU_APP_SECRET" in captured.err
    assert "docx:document:readonly" in captured.err
    assert "space:document:retrieve" in captured.err
