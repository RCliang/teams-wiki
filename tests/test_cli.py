import json

from teams_wiki.cli import main
from tests.helpers import write_tree


def test_cli_writes_compile_json(tmp_path, capsys):
    write_tree(tmp_path, {"docs/guide.md": "# Guide\n"})
    config = tmp_path / "wiki.config.toml"
    config.write_text(
        '[[sources]]\npath = "docs"\n\n[extraction]\nselect = ["title"]\n\n[graph]\nlink_edges = false\n',
        encoding="utf-8",
    )
    out = tmp_path / "build" / "wiki.json"

    code = main(["--config", str(config), "--root", str(tmp_path), "--out", str(out)])

    assert code == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["documents"][0]["extracted"] == {"title": "Guide"}
    assert payload["warnings"] == []
    captured = capsys.readouterr()
    assert "compiled 1 documents, 1 nodes, 0 edges" in captured.out


def test_cli_returns_2_when_config_is_invalid(tmp_path, capsys):
    out = tmp_path / "build" / "wiki.json"

    code = main(
        ["--config", str(tmp_path / "missing.toml"), "--root", str(tmp_path), "--out", str(out)]
    )

    assert code == 2
    assert not out.exists()
    captured = capsys.readouterr()
    assert "does not exist" in captured.err
