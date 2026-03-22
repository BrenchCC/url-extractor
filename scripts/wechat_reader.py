#!/usr/bin/env python3
"""
Read WeChat articles with Playwright and optional saved auth state.
"""

import argparse
import asyncio
import json
import logging
import os
import sys
from datetime import datetime
from typing import Dict, Optional

sys.path.append(os.getcwd())

from scripts.skill_config import DATA_DIR
from scripts.skill_config import WECHAT_AUTH_FILE
from scripts.skill_config import WECHAT_MOBILE_USER_AGENT
from scripts.skill_config import add_project_root_to_path

logger = logging.getLogger(__name__)


async def setup_auth(wait_seconds: int = 120) -> bool:
    """
    Launch a browser and persist WeChat auth state after login.

    Args:
        wait_seconds: Maximum seconds to wait for manual login.

    Returns:
        ``True`` when auth state is saved.
    """
    from playwright.async_api import async_playwright

    logger.info("Launching browser for WeChat login")

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless = False)
        context = await browser.new_context(user_agent = WECHAT_MOBILE_USER_AGENT)
        page = await context.new_page()

        await page.goto("https://mp.weixin.qq.com/")

        logger.info("=" * 80)
        logger.info("WeChat login required")
        logger.info("=" * 80)
        logger.info("1. 点击右上角登录")
        logger.info("2. 使用微信扫码登录")
        logger.info("3. 在 %s 秒内完成登录", wait_seconds)

        try:
            await page.wait_for_selector(
                ".weui-desktop-account__nickname",
                timeout = wait_seconds * 1000,
            )
            logger.info("Detected successful login")
        except Exception:
            logger.info("Login wait timed out, saving current browser state")

        storage_state = await context.storage_state()
        DATA_DIR.mkdir(parents = True, exist_ok = True)
        with open(WECHAT_AUTH_FILE, "w", encoding = "utf-8") as file:
            json.dump(storage_state, file, ensure_ascii = False, indent = 2)

        await browser.close()

    logger.info("Saved auth state to %s", WECHAT_AUTH_FILE)
    return True


async def read_article(url: str, headless: bool = True) -> Optional[Dict[str, object]]:
    """
    Read a WeChat article using Playwright.

    Args:
        url: The WeChat article URL.
        headless: Whether to run the browser in headless mode.

    Returns:
        A dictionary with article fields, or ``None`` if reading fails.
    """
    from playwright.async_api import async_playwright

    if not WECHAT_AUTH_FILE.exists():
        logger.error("Auth file not found: %s", WECHAT_AUTH_FILE)
        return None

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless = headless)
        context = await browser.new_context(
            storage_state = str(WECHAT_AUTH_FILE),
            user_agent = WECHAT_MOBILE_USER_AGENT,
        )
        page = await context.new_page()

        try:
            logger.info("Reading article: %s", url)
            await page.goto(url, wait_until = "networkidle", timeout = 30000)

            if await page.query_selector("text=环境异常"):
                logger.warning("Validation page detected")
                verify_button = await page.query_selector("text=去验证")
                if verify_button:
                    await verify_button.click()
                    await page.wait_for_load_state("networkidle", timeout = 30000)

            await page.wait_for_selector("#js_content", timeout = 10000)

            article = await page.evaluate(
                """
                () => {
                    const title = document.querySelector('#activity-name')?.innerText?.trim() || '';
                    const author = document.querySelector('#js_name')?.innerText?.trim() || '';
                    const content = document.querySelector('#js_content')?.innerText?.trim() || '';
                    const publishTime = document.querySelector('#publish_time')?.innerText?.trim() || '';
                    const originalUrl = window.location.href;
                    const images = [];

                    document.querySelectorAll('#js_content img').forEach((img) => {
                        if (img.dataset?.src) {
                            images.push(img.dataset.src);
                        }
                    });

                    return {title, author, content, publishTime, originalUrl, images};
                }
                """
            )
            return article
        except Exception as exc:
            logger.error("Failed to read article: %s", exc)
            return None
        finally:
            await browser.close()


async def check_auth() -> bool:
    """
    Print the current WeChat auth state summary.

    Args:
        None.

    Returns:
        ``True`` if the auth file exists, otherwise ``False``.
    """
    if not WECHAT_AUTH_FILE.exists():
        logger.warning("No auth state found")
        return False

    modified_at = datetime.fromtimestamp(WECHAT_AUTH_FILE.stat().st_mtime)
    auth_age = datetime.now() - modified_at

    logger.info("Auth file: %s", WECHAT_AUTH_FILE)
    logger.info("Modified at: %s", modified_at.strftime("%Y-%m-%d %H:%M:%S"))
    logger.info("Age: %s days %s hours", auth_age.days, auth_age.seconds // 3600)

    if auth_age.days > 7:
        logger.warning("Auth state may be expired")

    return True


def format_article(article: Optional[Dict[str, object]]) -> str:
    """
    Format the article payload as markdown.

    Args:
        article: The article payload.

    Returns:
        Markdown output.
    """
    if not article:
        return "无法读取文章内容"

    output_lines = [
        f"# {article.get('title', '无标题')}",
        "",
        "**来源**：微信公众号",
        f"**作者**：{article.get('author', '未知')}",
        f"**发布时间**：{article.get('publishTime', '未知')}",
        f"**原文链接**：{article.get('originalUrl', '')}",
        "",
        "---",
        "",
        str(article.get("content", "")),
    ]

    images = article.get("images") or []
    if images:
        output_lines.extend(
            [
                "",
                "---",
                "",
                f"**文章图片**：共 {len(images)} 张",
            ]
        )

    return "\n".join(output_lines)


def parse_args() -> argparse.Namespace:
    """
    Parse command line arguments.

    Args:
        None.

    Returns:
        Parsed command line arguments.
    """
    parser = argparse.ArgumentParser(description = "微信公众号文章读取器")
    subparsers = parser.add_subparsers(dest = "command", required = True)

    setup_parser = subparsers.add_parser("setup", help = "首次登录并保存认证状态")
    setup_parser.add_argument(
        "--wait-seconds",
        type = int,
        default = 120,
        help = "等待扫码登录的最大秒数",
    )

    subparsers.add_parser("status", help = "检查当前认证状态")

    read_parser = subparsers.add_parser("read", help = "读取公众号文章")
    read_parser.add_argument("url", help = "公众号文章链接")
    read_parser.add_argument(
        "--show",
        action = "store_true",
        help = "显示浏览器窗口",
    )
    return parser.parse_args()


async def async_main() -> None:
    """
    Run the WeChat reader CLI.

    Args:
        None.

    Returns:
        None.
    """
    add_project_root_to_path()
    args = parse_args()

    if args.command == "setup":
        await setup_auth(wait_seconds = args.wait_seconds)
        return

    if args.command == "status":
        await check_auth()
        return

    article = await read_article(url = args.url, headless = not args.show)
    print(format_article(article))


if __name__ == "__main__":
    logging.basicConfig(
        level = logging.INFO,
        format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers = [logging.StreamHandler()],
    )
    asyncio.run(async_main())
