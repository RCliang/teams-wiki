from teams_wiki.extract import extract_text


def _sample() -> str:
    fence = "`" * 3
    return (
        "---\n"
        "title: Guide\n"
        "tags: [alpha, beta]\n"
        "aliases:\n"
        "  - The Guide\n"
        "---\n"
        "\n"
        "# Guide\n"
        "\n"
        "See [[setup#install|Setup]] and [notes](../notes/setup.md \"Notes\").\n"
        "\n"
        "Picture: [shot](shot.png).\n"
        "\n"
        "Same page [[#here]] and `[[not-a-link]]`.\n"
        "\n"
        "## Steps\n"
        "\n"
        "Use #inline tag.\n"
        "\n"
        f"{fence}py\n"
        "[[not-a-link]]\n"
        f"{fence}\n"
        "\n"
        "#notheading\n"
    )


def test_selected_kinds_keep_author_text_and_skip_code_spans():
    extracted, warnings = extract_text(
        "docs/guide.md",
        _sample(),
        (
            "title",
            "frontmatter",
            "headings",
            "wikilinks",
            "markdown_links",
            "tags",
            "code",
        ),
    )

    assert warnings == []
    assert extracted == {
        "title": "Guide",
        "frontmatter": {
            "title": "Guide",
            "tags": ["alpha", "beta"],
            "aliases": ["The Guide"],
        },
        "headings": [
            {"level": 1, "text": "Guide", "anchor": "guide"},
            {"level": 2, "text": "Steps", "anchor": "steps"},
        ],
        "wikilinks": [
            {"target": "setup", "anchor": "install", "label": "Setup"},
            {"target": "", "anchor": "here", "label": None},
        ],
        "markdown_links": [
            {"target": "../notes/setup.md", "anchor": None, "label": "notes"},
            {"target": "shot.png", "anchor": None, "label": "shot"},
        ],
        "tags": ["alpha", "beta", "inline", "notheading"],
        "code": [{"language": "py", "text": "[[not-a-link]]"}],
    }


def test_tags_accept_a_comma_separated_field_or_the_singular_key():
    comma_separated, comma_warnings = extract_text(
        "docs/a.md",
        "---\ntags: alpha, beta\n---\n",
        ("tags",),
    )
    singular, singular_warnings = extract_text(
        "docs/a.md",
        "---\ntag: solo\n---\n",
        ("tags",),
    )

    assert comma_warnings == []
    assert singular_warnings == []
    assert comma_separated == {"tags": ["alpha", "beta"]}
    assert singular == {"tags": ["solo"]}


def test_unselected_kinds_are_absent():
    extracted, warnings = extract_text("docs/guide.md", _sample(), ("title",))

    assert warnings == []
    assert extracted == {"title": "Guide"}


def test_title_falls_back_to_the_first_heading_then_the_file_stem():
    from_heading, _ = extract_text("docs/install.md", "# Install\n", ("title",))
    from_stem, _ = extract_text("docs/install.md", "No heading.\n", ("title",))

    assert from_heading == {"title": "Install"}
    assert from_stem == {"title": "install"}


def test_bad_frontmatter_warns_and_still_extracts_the_body():
    extracted, warnings = extract_text(
        "docs/a.md",
        "---\nthis is not valid\n---\n\n# Recovered\n",
        ("title", "frontmatter", "headings"),
    )

    assert extracted["title"] == "Recovered"
    assert extracted["frontmatter"] == {}
    assert extracted["headings"] == [{"level": 1, "text": "Recovered", "anchor": "recovered"}]
    assert warnings == [
        "docs/a.md: could not parse frontmatter (expected key: value on line 1)"
    ]


def test_unclosed_fence_does_not_become_a_wikilink():
    fence = "`" * 3
    extracted, warnings = extract_text(
        "docs/a.md",
        f"See [[keep]].\n\n{fence}\n[[drop]]\n",
        ("wikilinks", "code"),
    )

    assert extracted["wikilinks"] == [{"target": "keep", "anchor": None, "label": None}]
    assert extracted["code"] == [{"language": "", "text": "[[drop]]"}]
    assert warnings == ["docs/a.md: unclosed code fence"]


def test_duplicate_heading_anchors_get_a_numeric_suffix():
    extracted, _ = extract_text(
        "docs/a.md",
        "# Setup\n\n# Setup\n",
        ("headings",),
    )

    assert extracted["headings"] == [
        {"level": 1, "text": "Setup", "anchor": "setup"},
        {"level": 1, "text": "Setup", "anchor": "setup-2"},
    ]
