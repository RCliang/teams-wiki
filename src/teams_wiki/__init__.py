"""Fixed wiki compile pipeline for Feishu drive folders and docx cloud docs.

Stages always run in this order: discover nested drive folders, extract
docx title and body blocks, then link docs. The config names the folders.
It does not add stages or local markdown extractors.
"""

from teams_wiki.config import ConfigError, WikiConfig, load_config, parse_config
from teams_wiki.discover import discover_folders
from teams_wiki.errors import WikiError
from teams_wiki.extract import extract_document
from teams_wiki.feishu import HttpFeishuClient
from teams_wiki.graph import build_graph
from teams_wiki.pipeline import CompileResult, compile_wiki

__all__ = [
    "CompileResult",
    "ConfigError",
    "HttpFeishuClient",
    "WikiConfig",
    "WikiError",
    "build_graph",
    "compile_wiki",
    "discover_folders",
    "extract_document",
    "load_config",
    "parse_config",
]
