#!/usr/bin/env python3
"""
Shared configuration helpers for the url-extractor scripts.
"""

import json
import logging
import os
import sys
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger(__name__)

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
DATA_DIR = SKILL_DIR / "data"
CONFIG_FILE = SKILL_DIR / "config.local.json"
WECHAT_AUTH_FILE = DATA_DIR / "wechat_auth.json"
DEFAULT_CONDA_ENV_NAME = "url-extractor"
JINA_BASE_URL = "https://r.jina.ai/"
WECHAT_MOBILE_USER_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 "
    "MicroMessenger/8.0.38(0x18002629) NetType/WIFI Language/zh_CN"
)
DEFAULT_BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)


def load_local_config() -> Dict[str, str]:
    """
    Load the local configuration file.

    Args:
        None.

    Returns:
        A dictionary loaded from ``config.local.json`` or an empty dictionary.
    """
    if not CONFIG_FILE.exists():
        return {}

    try:
        with open(CONFIG_FILE, "r", encoding = "utf-8") as file:
            config = json.load(file)
    except Exception as exc:
        logger.warning("Failed to load config file %s: %s", CONFIG_FILE, exc)
        return {}

    return config if isinstance(config, dict) else {}


def get_firecrawl_api_key(config: Optional[Dict[str, str]] = None) -> str:
    """
    Resolve the Firecrawl API key using the configured precedence.

    Args:
        config: Optional preloaded local configuration dictionary.

    Returns:
        The resolved Firecrawl API key, or an empty string.
    """
    local_config = config if config is not None else load_local_config()
    return local_config.get("firecrawl_api_key", "") or os.environ.get("FIRECRAWL_API_KEY", "")


def get_conda_env_name(config: Optional[Dict[str, str]] = None) -> str:
    """
    Resolve the Conda environment name using the configured precedence.

    Args:
        config: Optional preloaded local configuration dictionary.

    Returns:
        The resolved Conda environment name.
    """
    local_config = config if config is not None else load_local_config()
    return (
        local_config.get("conda_env_name", "")
        or os.environ.get("CONDA_DEFAULT_ENV", "")
        or DEFAULT_CONDA_ENV_NAME
    )


def add_project_root_to_path() -> None:
    """
    Add the current working directory to ``sys.path``.

    Args:
        None.

    Returns:
        None.
    """
    cwd = os.getcwd()
    if cwd not in sys.path:
        sys.path.append(cwd)


def get_default_output_dir() -> str:
    """
    Resolve the default output directory for saved content.

    Args:
        None.

    Returns:
        The current working directory used by the active skill invocation.
    """
    return os.getcwd()
