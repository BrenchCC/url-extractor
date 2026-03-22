#!/usr/bin/env python3
"""
Read URL content with automatic strategy fallback and optional local saving.
"""

import argparse
import asyncio
import logging
import os
import sys
from typing import Dict, List, Optional

import requests

sys.path.append(os.getcwd())

from scripts.save_content import save_content
from scripts.skill_config import CONFIG_FILE
from scripts.skill_config import JINA_BASE_URL
from scripts.skill_config import WECHAT_AUTH_FILE
from scripts.skill_config import WECHAT_MOBILE_USER_AGENT
from scripts.skill_config import add_project_root_to_path
from scripts.skill_config import get_conda_env_name
from scripts.skill_config import get_firecrawl_api_key
from scripts.skill_config import load_local_config
from scripts.url_identifier import identify_platform

logger = logging.getLogger(__name__)


def read_with_firecrawl(url: str, api_key: str) -> Dict[str, object]:
    """
    Read a URL with Firecrawl.

    Args:
        url: The source URL.
        api_key: The Firecrawl API key.

    Returns:
        A result dictionary.
    """
    if not api_key:
        return {"success": False, "error": "Firecrawl API key is not configured"}

    try:
        from firecrawl import Firecrawl

        app = Firecrawl(api_key = api_key)
        result = app.scrape(url)
    except Exception as exc:
        return {"success": False, "error": f"Firecrawl error: {exc}"}

    if not result:
        return {"success": False, "error": "Firecrawl returned empty content"}

    markdown = getattr(result, "markdown", "") or ""
    metadata = getattr(result, "metadata", None)
    if metadata:
        metadata = metadata.model_dump() if hasattr(metadata, "model_dump") else {}
    else:
        metadata = {}

    if not markdown or len(markdown) <= 100:
        return {"success": False, "error": "Firecrawl returned too little content"}

    if "环境异常" in markdown or "验证" in markdown[:200]:
        return {"success": False, "error": "Page requires verification"}

    return {
        "success": True,
        "strategy": "Firecrawl",
        "content": markdown,
        "metadata": metadata,
    }


def read_with_jina(url: str) -> Dict[str, object]:
    """
    Read a URL with the Jina Reader proxy.

    Args:
        url: The source URL.

    Returns:
        A result dictionary.
    """
    try:
        response = requests.get(
            f"{JINA_BASE_URL}{url}",
            headers = {
                "Accept": "text/markdown",
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko)"
                ),
            },
            timeout = 30,
        )
    except Exception as exc:
        return {"success": False, "error": f"Jina error: {exc}"}

    if response.status_code != 200:
        return {"success": False, "error": f"Jina HTTP {response.status_code}"}

    content = response.text
    if "环境异常" in content or "完成验证" in content:
        return {"success": False, "error": "Page requires verification"}
    if len(content) < 100:
        return {"success": False, "error": "Jina returned too little content"}

    return {
        "success": True,
        "strategy": "Jina Reader",
        "content": content,
        "metadata": {},
    }


async def read_with_playwright_async(url: str, platform_id: str) -> Dict[str, object]:
    """
    Read a URL with Playwright.

    Args:
        url: The source URL.
        platform_id: The platform identifier.

    Returns:
        A result dictionary.
    """
    try:
        from playwright.async_api import async_playwright
    except Exception as exc:
        return {"success": False, "error": f"Playwright import error: {exc}"}

    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless = True)

            context_kwargs: Dict[str, str] = {"user_agent": WECHAT_MOBILE_USER_AGENT}
            if platform_id == "wechat" and WECHAT_AUTH_FILE.exists():
                context_kwargs["storage_state"] = str(WECHAT_AUTH_FILE)

            context = await browser.new_context(**context_kwargs)
            page = await context.new_page()
            await page.goto(url, wait_until = "networkidle", timeout = 30000)
            await page.wait_for_timeout(2000)

            page_content = await page.content()
            if "环境异常" in page_content or "完成验证" in page_content:
                verify_button = await page.query_selector("text=去验证")
                if verify_button:
                    await verify_button.click()
                    await page.wait_for_timeout(3000)
                    await page.wait_for_load_state("networkidle", timeout = 15000)
                    page_content = await page.content()

            if "环境异常" in page_content or "完成验证" in page_content:
                await browser.close()
                return {
                    "success": False,
                    "error": "Playwright requires manual verification or valid auth state",
                }

            if platform_id == "wechat":
                try:
                    await page.wait_for_selector("#js_content", timeout = 10000)
                except Exception:
                    logger.info("WeChat content selector timeout, continue with current DOM")

                extraction = await page.evaluate(
                    """
                    () => {
                        const title = document.querySelector('#activity-name')?.innerText?.trim() || '';
                        const author = document.querySelector('#js_name')?.innerText?.trim() || '';
                        const content = document.querySelector('#js_content')?.innerText?.trim() || '';
                        const publishTime = document.querySelector('#publish_time')?.innerText?.trim() || '';
                        return {title, author, content, publishTime};
                    }
                    """
                )
            else:
                extraction = await page.evaluate(
                    """
                    () => {
                        const title = document.querySelector('h1')?.innerText?.trim()
                            || document.title
                            || '';
                        const content = document.body?.innerText || '';
                        return {title, author: '', content, publishTime: ''};
                    }
                    """
                )

            await browser.close()
    except Exception as exc:
        return {"success": False, "error": f"Playwright error: {exc}"}

    if not extraction.get("content") or len(extraction["content"]) <= 100:
        return {"success": False, "error": "Playwright could not extract enough content"}

    markdown_lines = [f"# {extraction.get('title', '无标题')}", ""]
    if extraction.get("author"):
        markdown_lines.append(f"**作者**: {extraction['author']}")
    if extraction.get("publishTime"):
        markdown_lines.append(f"**发布时间**: {extraction['publishTime']}")
    markdown_lines.extend(["", "---", "", extraction.get("content", "")])

    return {
        "success": True,
        "strategy": "Playwright",
        "content": "\n".join(markdown_lines),
        "metadata": {
            "title": extraction.get("title", ""),
            "author": extraction.get("author", ""),
            "publishTime": extraction.get("publishTime", ""),
        },
    }


def read_with_playwright(url: str, platform_id: str) -> Dict[str, object]:
    """
    Run the asynchronous Playwright reader in a synchronous wrapper.

    Args:
        url: The source URL.
        platform_id: The platform identifier.

    Returns:
        A result dictionary.
    """
    return asyncio.run(read_with_playwright_async(url = url, platform_id = platform_id))


def build_failure_result(platform: Dict[str, object], errors: List[str]) -> Dict[str, object]:
    """
    Build the standard failure payload.

    Args:
        platform: The detected platform metadata.
        errors: Collected strategy errors.

    Returns:
        A failure result dictionary.
    """
    return {
        "success": False,
        "platform": platform,
        "errors": errors,
    }


def read_url(url: str, api_key: str, verbose: bool = True) -> Dict[str, object]:
    """
    Read a URL with automatic strategy fallback.

    Args:
        url: The source URL.
        api_key: The Firecrawl API key.
        verbose: Whether to log progress.

    Returns:
        A result dictionary.
    """
    platform = identify_platform(url)
    errors: List[str] = []

    if verbose:
        logger.info("Detected platform: %s", platform["name"])

    if api_key:
        if verbose:
            logger.info("Trying strategy: Firecrawl")
        result = read_with_firecrawl(url = url, api_key = api_key)
        if result.get("success"):
            result["platform"] = platform
            return result
        errors.append(f"Firecrawl: {result.get('error')}")
        if verbose:
            logger.warning(result.get("error"))
    elif verbose:
        logger.info("Firecrawl skipped because no API key was found")

    if not platform.get("need_login"):
        if verbose:
            logger.info("Trying strategy: Jina Reader")
        result = read_with_jina(url = url)
        if result.get("success"):
            result["platform"] = platform
            return result
        errors.append(f"Jina: {result.get('error')}")
        if verbose:
            logger.warning(result.get("error"))

    if verbose:
        logger.info("Trying strategy: Playwright")
    result = read_with_playwright(url = url, platform_id = platform["id"])
    if result.get("success"):
        result["platform"] = platform
        return result
    errors.append(f"Playwright: {result.get('error')}")
    if verbose:
        logger.warning(result.get("error"))

    if platform.get("need_login"):
        if verbose:
            logger.info("Trying last fallback: Jina Reader")
        result = read_with_jina(url = url)
        if result.get("success"):
            result["platform"] = platform
            return result
        errors.append(f"Jina fallback: {result.get('error')}")

    return build_failure_result(platform = platform, errors = errors)


def format_output(result: Dict[str, object], url: str) -> str:
    """
    Format the result payload as markdown output.

    Args:
        result: The result payload.
        url: The original URL.

    Returns:
        Markdown output text.
    """
    if not result.get("success"):
        output_lines = [
            "# 读取失败",
            "",
            f"**URL**: {url}",
            f"**平台**: {result.get('platform', {}).get('name', '未知')}",
            "",
            "**尝试的策略及错误**:",
        ]
        output_lines.extend(f"- {error}" for error in result.get("errors", []))
        output_lines.extend(
            [
                "",
                "**建议**:",
                "1. 如果是微信公众号，先运行 `python scripts/wechat_reader.py setup` 保存登录态。",
                "2. 优先在当前技能目录的 `config.local.json` 中配置 `firecrawl_api_key`。",
                "3. 如果主策略失败，可以继续使用 Jina 或 Playwright 回退。",
            ]
        )
        return "\n".join(output_lines)

    platform = result.get("platform", {})
    content = str(result.get("content", ""))
    return "\n".join(
        [
            f"**来源**: {platform.get('name', '未知')}",
            f"**读取策略**: {result.get('strategy', '未知')}",
            f"**原文链接**: {url}",
            "",
            "---",
            "",
            content,
        ]
    )


def read_and_save(
    url: str,
    api_key: str,
    output_dir: Optional[str] = None,
    verbose: bool = True,
) -> Dict[str, object]:
    """
    Read a URL and save the formatted markdown locally.

    Args:
        url: The source URL.
        api_key: The Firecrawl API key.
        output_dir: Optional output directory override.
        verbose: Whether to log progress.

    Returns:
        A result dictionary that may include save information.
    """
    result = read_url(url = url, api_key = api_key, verbose = verbose)
    if not result.get("success"):
        return result

    platform = result.get("platform", {})
    formatted_content = format_output(result = result, url = url)
    save_result = save_content(
        content = formatted_content,
        url = url,
        output_dir = output_dir,
        title = result.get("metadata", {}).get("title"),
    )
    result["save"] = save_result
    result["saved_platform"] = platform.get("name", "未知")
    return result


def parse_args() -> argparse.Namespace:
    """
    Parse command line arguments.

    Args:
        None.

    Returns:
        Parsed command line arguments.
    """
    parser = argparse.ArgumentParser(description = "智能读取 URL 内容并自动降级策略")
    parser.add_argument("url", help = "需要读取的 URL")
    parser.add_argument(
        "--save",
        action = "store_true",
        help = "保存读取结果到本地目录",
    )
    parser.add_argument(
        "--output-dir",
        default = None,
        help = "自定义保存目录",
    )
    parser.add_argument(
        "--quiet",
        action = "store_true",
        help = "减少日志输出",
    )
    return parser.parse_args()


def main() -> None:
    """
    Run the main URL reader CLI.

    Args:
        None.

    Returns:
        None.
    """
    add_project_root_to_path()
    args = parse_args()
    local_config = load_local_config()
    api_key = get_firecrawl_api_key(config = local_config)
    conda_env_name = get_conda_env_name(config = local_config)
    verbose = not args.quiet

    logger.info("=" * 80)
    logger.info("URL reader")
    logger.info("=" * 80)
    logger.info("Config file: %s", CONFIG_FILE if CONFIG_FILE.exists() else "missing")
    logger.info("Conda env: %s", conda_env_name)
    logger.info("Firecrawl key: %s", "configured" if api_key else "missing")
    logger.info("WeChat auth: %s", "configured" if WECHAT_AUTH_FILE.exists() else "missing")

    if args.save:
        result = read_and_save(
            url = args.url,
            api_key = api_key,
            output_dir = args.output_dir,
            verbose = verbose,
        )
        if result.get("success") and result.get("save"):
            logger.info("Saved result to %s", result["save"]["dir"])
    else:
        result = read_url(url = args.url, api_key = api_key, verbose = verbose)

    print(format_output(result = result, url = args.url))


if __name__ == "__main__":
    logging.basicConfig(
        level = logging.INFO,
        format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers = [logging.StreamHandler()],
    )
    main()
