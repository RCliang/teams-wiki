import pytest

from teams_wiki.config import ConfigError, parse_config
from teams_wiki.discover import discover_sources
from tests.helpers import write_tree


def test_include_and_exclude_are_relative_to_each_source(tmp_path):
    write_tree(
        tmp_path,
        {
            "docs/index.md": "# Index\n",
            "docs/nested/page.md": "# Page\n",
            "docs/drafts/secret.md": "# Secret\n",
            "docs/drafts.md": "# Not a directory\n",
            "docs/_private.md": "# Private\n",
            "docs/ignore.txt": "nope\n",
            "notes/scratch.md": "# Scratch\n",
            "notes/sub/hidden.md": "# Hidden\n",
        },
    )
    config = parse_config(
        {
            "sources": [
                {
                    "path": "docs",
                    "include": ["**/*.md"],
                    "exclude": ["drafts/**", "**/_*.md"],
                },
                {"path": "notes", "include": ["*.md"]},
            ]
        }
    )

    found, warnings = discover_sources(config.sources, tmp_path)

    assert warnings == []
    assert [item.path for item in found] == [
        "docs/drafts.md",
        "docs/index.md",
        "docs/nested/page.md",
        "notes/scratch.md",
    ]
    assert [item.source for item in found] == ["docs", "docs", "docs", "notes"]


def test_overlapping_sources_keep_the_first_match(tmp_path):
    write_tree(tmp_path, {"docs/index.md": "# Index\n"})
    config = parse_config(
        {
            "sources": [
                {"path": ".", "include": ["docs/**/*.md"], "exclude": []},
                {"path": "docs", "include": ["**/*.md"], "exclude": []},
            ]
        }
    )

    found, warnings = discover_sources(config.sources, tmp_path)

    assert [item.path for item in found] == ["docs/index.md"]
    assert found[0].source == "."
    assert warnings == ["skipped duplicate docs/index.md from source docs"]


def test_skips_vcs_dirs_symlinked_dirs_and_files_outside_the_workspace(tmp_path):
    workspace = tmp_path / "wiki"
    write_tree(
        workspace,
        {
            "docs/ok.md": "# OK\n",
            ".git/secret.md": "# Secret\n",
        },
    )
    outside = tmp_path / "outside.md"
    outside.write_text("# Out\n", encoding="utf-8")
    (workspace / "docs" / "linked.md").symlink_to(outside)
    real = tmp_path / "real"
    real.mkdir()
    (real / "hidden.md").write_text("# Hidden\n", encoding="utf-8")
    (workspace / "docs" / "alias").symlink_to(real, target_is_directory=True)
    config = parse_config({"sources": [{"path": ".", "include": ["**/*.md"], "exclude": []}]})

    found, warnings = discover_sources(config.sources, workspace)

    assert [item.path for item in found] == ["docs/ok.md"]
    assert warnings == ["skipped docs/linked.md: resolves outside the workspace root"]


def test_missing_source_directory_is_a_config_error(tmp_path):
    config = parse_config({"sources": [{"path": "missing"}, {"path": "also-missing"}]})

    with pytest.raises(ConfigError) as raised:
        discover_sources(config.sources, tmp_path)

    message = str(raised.value)
    assert "source path 'missing' is not a directory" in message
    assert "source path 'also-missing' is not a directory" in message
