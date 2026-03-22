#!/usr/bin/env python3
"""
Enhanced WeChat article reader with manual verification support.
"""

import argparse
import asyncio
import json
import logging
import os
import sys
from typing import Dict

sys.path.append(os.getcwd())

from scripts.skill_config import DATA_DIR
from scripts.skill_config import WECHAT_AUTH_FILE
from scripts.skill_config import WECHAT_MOBILE_USER_AGENT
from scripts.skill_config import add_project_root_to_path

logger = logging.getLogger(__name__)


async def read_wechat_article(
    url: str,
    headless: bool = True,
    wait_for_manual: bool = False,
) -> Dict[str, object]:
    """
    Read a WeChat article and optionally wait for manual verification.

    Args:
        url: The WeChat article URL.
        headless: Whether to run the browser in headless mode.
        wait_for_manual: Whether to keep the browser open for manual verification.

    Returns:
        A result dictionary with success flag and article data or error details.
    """
    from playwright.async_api import async_playwright

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless = headless)
        if WECHAT_AUTH_FILE.exists():
            context = await browser.new_context(
                storage_state = str(WECHAT_AUTH_FILE),
                user_agent = WECHAT_MOBILE_USER_AGENT,
            )
        else:
            context = await browser.new_context(user_agent = WECHAT_MOBILE_USER_AGENT)

        page = await context.new_page()

        try:
            logger.info("Opening article: %s", url)
            await page.goto(url, wait_until = "networkidle", timeout = 30000)
            await page.wait_for_timeout(2000)

            page_content = await page.content()
            if "环境异常" in page_content or "完成验证" in page_content:
                logger.warning("Validation page detected")
                if wait_for_manual and not headless:
                    logger.info("=" * 80)
                    logger.info("Manual verification required")
                    logger.info("=" * 80)
                    logger.info("Please complete the verification in the browser window")

                    for _ in range(120):
                        await page.wait_for_timeout(1000)
                        page_content = await page.content()
                        if "环境异常" not in page_content and "js_content" in page_content:
                            logger.info("Verification completed")
                            break

                    DATA_DIR.mkdir(parents = True, exist_ok = True)
                    storage_state = await context.storage_state()
                    with open(WECHAT_AUTH_FILE, "w", encoding = "utf-8") as file:
                        json.dump(storage_state, file, ensure_ascii = False, indent = 2)
                else:
                    return {
                        "success": False,
                        "error": "需要验证",
                        "suggestion": "请运行: python scripts/wechat_reader_v2.py --verify <url>",
                    }

            try:
                await page.wait_for_selector("#js_content", timeout = 10000)
            except Exception:
                logger.info("Content selector timeout, continue with current page content")

            article = await page.evaluate(
                """
                () => {
                    const title = document.querySelector('#activity-name')?.innerText?.trim() || '';
                    const author = document.querySelector('#js_name')?.innerText?.trim() || '';
                    const content = document.querySelector('#js_content')?.innerText?.trim() || '';
                    const publishTime = document.querySelector('#publish_time')?.innerText?.trim() || '';
                    const originalUrl = window.location.href;
                    return {title, author, content, publishTime, originalUrl};
                }
                """
            )

            if article.get("content") and len(article["content"]) > 50:
                return {"success": True, **article}

            return {
                "success": False,
                "error": "无法提取文章内容",
                "suggestion": "文章可能已被删除，或者需要更高权限的登录态",
            }
        except Exception as exc:
            logger.error("Failed to read WeChat article: %s", exc)
            return {"success": False, "error": str(exc)}
        finally:
            await browser.close()


def format_output(result: Dict[str, object]) -> str:
    """
    Format the result payload into markdown text.

    Args:
        result: The result payload.

    Returns:
        Markdown output text.
    """
    if not result.get("success"):
        output_lines = [
            "# 读取失败",
            "",
            f"**错误**: {result.get('error', '未知错误')}",
        ]
        if result.get("suggestion"):
            output_lines.append(f"**建议**: {result['suggestion']}")
        return "\n".join(output_lines)

    return "\n".join(
        [
            f"# {result.get('title', '无标题')}",
            "",
            f"**作者**: {result.get('author', '未知')}",
            f"**发布时间**: {result.get('publishTime', '未知')}",
            f"**原文链接**: {result.get('originalUrl', '')}",
            "",
            "---",
            "",
            str(result.get("content", "")),
        ]
    )


def parse_args() -> argparse.Namespace:
    """
    Parse command line arguments.

    Args:
        None.

    Returns:
        Parsed command line arguments.
    """
    parser = argparse.ArgumentParser(description = "增强版微信公众号文章读取器")
    parser.add_argument("url", help = "需要读取的公众号文章链接")
    parser.add_argument(
        "--verify",
        action = "store_true",
        help = "显示浏览器并等待人工完成验证",
    )
    parser.add_argument(
        "--show",
        action = "store_true",
        help = "显示浏览器窗口但不进入人工验证等待",
    )
    return parser.parse_args()


async def async_main() -> None:
    """
    Run the enhanced WeChat reader CLI.

    Args:
        None.

    Returns:
        None.
    """
    add_project_root_to_path()
    args = parse_args()

    result = await read_wechat_article(
        url = args.url,
        headless = not (args.verify or args.show),
        wait_for_manual = args.verify,
    )
    print(format_output(result))


if __name__ == "__main__":
    logging.basicConfig(
        level = logging.INFO,
        format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers = [logging.StreamHandler()],
    )
    asyncio.run(async_main())
