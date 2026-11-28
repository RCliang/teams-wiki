# teams-wiki

Fixed compile pipeline for a team wiki. The stages do not change. A config file names one or more Feishu drive folders. The compiler lists those folders, including nested folders, extracts Feishu docx cloud docs, and builds a graph whose nodes are those docs and whose edges are links between them.

The compile result is JSON. An MCP server and a document UI can read it later. This repository does not implement those, and it does not implement team permissions.

Local markdown files, directory globs, and wiki spaces are not sources.

## Stages

1. **Discover** docx files under the configured drive folders. Listing one folder is `GET /open-apis/drive/v1/files`, which is not recursive, so each nested `folder` is listed again. Sheets, files, bitable, and mindnote entries are skipped. Old `doc` files are skipped. Shortcuts to folders are not followed.
2. **Extract** each docx with `GET /open-apis/docx/v1/documents/:document_id` (title) and `GET /open-apis/docx/v1/documents/:document_id/blocks` (blocks). Body blocks are every block except the page block (type 1).
3. **Link** docs. A link is a `mention_doc` of obj_type 22 (Docx), a text-run URL whose path is `/docx/{token}`, or a `reference_synced.source_document_id`. The edge exists only when the target was discovered. Other mentions, including wiki, are not edges.

`wiki-compile` writes one JSON object with `documents`, `graph`, and `warnings`.

## Config

```toml
folders = ["fldcnFolderTokenFromTheFolderUrl"]
```

JSON config is accepted when the file ends in `.json`. The only top-level key is `folders`.

## Credentials

The compiler calls Feishu as a custom app. Set both of these in the environment:

- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`

The token request is `POST https://accounts.feishu.cn/oauth/v3/token` with `grant_type=client_credentials`. The app needs one folder-list permission (`drive:drive`, `drive:drive:readonly`, or `space:document:retrieve`) and `docx:document:readonly` to read new cloud docs. Also grant the app access to the folders and documents, or the docx APIs return forbidden.

## Run

Requires Python 3.11 or newer.

```bash
pip install -e ".[dev]"
wiki-compile --config examples/team-wiki/wiki.config.toml --out .wiki/compile.json
```

The same entry point is `python -m teams_wiki`.

## Tests

```bash
pytest
```

Tests use the documented response shapes. They do not call Feishu.
