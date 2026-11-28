from urllib.parse import parse_qs, urlsplit

import pytest

from teams_wiki.config import ConfigError
from teams_wiki.feishu import TOKEN_URL, FeishuError, HttpFeishuClient


class Script:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append({"method": method, "url": url, "headers": headers, "body": body})
        return self.responses.pop(0)


def test_from_env_names_the_missing_secret():
    with pytest.raises(ConfigError) as raised:
        HttpFeishuClient.from_env({"FEISHU_APP_ID": "cli_test"})

    message = str(raised.value)
    assert message.startswith("missing Feishu app credential FEISHU_APP_SECRET")
    assert "space:document:retrieve" in message
    assert "docx:document:readonly" in message


def test_lists_folder_pages_and_reuses_the_tenant_token():
    script = Script(
        [
            {
                "code": 0,
                "access_token": "token-1",
                "expires_in": 7200,
                "token_type": "Bearer",
            },
            {
                "code": 0,
                "data": {
                    "files": [{"token": "doxOne", "name": "One", "type": "docx"}],
                    "has_more": True,
                    "next_page_token": "page-2",
                },
            },
            {
                "code": 0,
                "data": {
                    "files": [{"token": "fldChild", "name": "Child", "type": "folder"}],
                    "has_more": False,
                },
            },
            {
                "code": 0,
                "data": {
                    "document": {"document_id": "doxOne", "title": "One", "revision_id": 1}
                },
            },
            {
                "code": 0,
                "data": {
                    "has_more": True,
                    "items": [{"block_id": "page", "block_type": 1}],
                    "page_token": "blocks-2",
                },
            },
            {
                "code": 0,
                "data": {
                    "has_more": False,
                    "items": [{"block_id": "body", "block_type": 2}],
                },
            },
        ]
    )
    client = HttpFeishuClient("cli_test", "test-secret", request_json=script, clock=lambda: 0)

    files = client.list_folder_files("fldRoot")
    document = client.get_document("doxOne")
    blocks = client.list_blocks("doxOne")

    assert [item["token"] for item in files] == ["doxOne", "fldChild"]
    assert document["title"] == "One"
    assert [block["block_id"] for block in blocks] == ["page", "body"]
    assert script.calls[0]["method"] == "POST"
    assert script.calls[0]["url"] == TOKEN_URL
    assert script.calls[0]["body"] == {
        "grant_type": "client_credentials",
        "client_id": "cli_test",
        "client_secret": "test-secret",
    }
    assert sum(call["url"] == TOKEN_URL for call in script.calls) == 1
    first_list = urlsplit(script.calls[1]["url"])
    second_list = urlsplit(script.calls[2]["url"])
    assert first_list.path == "/open-apis/drive/v1/files"
    assert parse_qs(first_list.query)["folder_token"] == ["fldRoot"]
    assert parse_qs(first_list.query)["page_size"] == ["200"]
    assert "page_token" not in parse_qs(first_list.query)
    assert parse_qs(second_list.query)["page_token"] == ["page-2"]
    assert script.calls[1]["headers"]["Authorization"] == "Bearer token-1"
    blocks_query = parse_qs(urlsplit(script.calls[4]["url"]).query)
    assert blocks_query["document_revision_id"] == ["-1"]
    assert blocks_query["page_size"] == ["500"]
    assert parse_qs(urlsplit(script.calls[5]["url"]).query)["page_token"] == ["blocks-2"]


def test_api_error_includes_the_documented_code():
    script = Script(
        [
            {"code": 0, "access_token": "token-1", "expires_in": 7200, "token_type": "Bearer"},
            {"code": 1061004, "msg": "forbidden"},
        ]
    )
    client = HttpFeishuClient("cli_test", "test-secret", request_json=script, clock=lambda: 0)

    with pytest.raises(FeishuError, match=r"failed \(1061004\): forbidden"):
        client.list_folder_files("fldRoot")
