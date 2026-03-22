#!/usr/bin/env python3
"""
Convert long WeChat article URLs into short URLs when possible.
"""

import argparse
import asyncio
import logging
import os
import re
import sys
from typing import Optional
from urllib.parse import parse_qs
from urllib.parse import urlparse

sys.path.append(os.getcwd())

from scripts.skill_config import WECHAT_MOBILE_USER_AGENT
from scripts.skill_config import add_project_root_to_path

logger = logging.getLogger(__name__)


async def convert_long_to_short(long_url: str, headless: bool = True) -> str:
    """
    Convert a long WeChat article URL into a short URL.

    Args:
        long_url: The original long WeChat article URL.
        headless: Whether to run the browser in headless mode.

    Returns:
        The resolved short URL, or the final navigated URL if conversion fails.
    """
    from playwright.async_api import async_playwright

    logger.info("Converting WeChat URL: %s", long_url[:120])

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless = headless)
        context = await browser.new_context(user_agent = WECHAT_MOBILE_USER_AGENT)
        page = await context.new_page()

        try:
            await page.goto(long_url, wait_until = "domcontentloaded", timeout = 15000)
            final_url = page.url

            if "/s/" in final_url and "?" not in final_url.split("/s/")[1].split("#")[0]:
                return final_url

            short_url = await page.evaluate(
                """
                () => {
                    const ogUrl = document.querySelector('meta[property="og:url"]');
                    if (ogUrl?.content) return ogUrl.content;

                    const canonical = document.querySelector('link[rel="canonical"]');
                    if (canonical?.href) return canonical.href;

                    return null;
                }
                """
            )
            if short_url and "/s/" in short_url:
                return short_url

            page_content = await page.content()
            patterns = [
                r"var\\s+msg_link\\s*=\\s*[\"']([^\"']+)[\"']",
                r'href="(https://mp\\.weixin\\.qq\\.com/s/[a-zA-Z0-9_-]+)"',
                r'"url":"(https://mp\\.weixin\\.qq\\.com/s/[a-zA-Z0-9_-]+)"',
            ]

            for pattern in patterns:
                matched = re.search(pattern, page_content)
                if not matched:
                    continue
                found_url = matched.group(1).replace("\\/", "/")
                if "/s/" in found_url and len(found_url.split("/s/")[1]) > 10:
                    return found_url

            return final_url
        except Exception as exc:
            logger.warning("Failed to convert URL: %s", exc)
            return long_url
        finally:
            await browser.close()


def is_long_url(url: str) -> bool:
    """
    Check whether the URL looks like a long WeChat article URL.

    Args:
        url: The candidate URL.

    Returns:
        ``True`` if the URL is a long WeChat article URL, otherwise ``False``.
    """
    parsed_url = urlparse(url)
    if "mp.weixin.qq.com" not in parsed_url.netloc:
        return False

    query = parse_qs(parsed_url.query)
    return "__biz" in query or "mid" in query


def extract_short_id(url: str) -> Optional[str]:
    """
    Extract the short article ID from a WeChat short URL.

    Args:
        url: The WeChat URL.

    Returns:
        The short article ID if present, otherwise ``None``.
    """
    matched = re.search(r"/s/([a-zA-Z0-9_-]+)", url)
    return matched.group(1) if matched else None


def parse_args() -> argparse.Namespace:
    """
    Parse command line arguments.

    Args:
        None.

    Returns:
        Parsed command line arguments.
    """
    parser = argparse.ArgumentParser(description = "微信公众号长链接转短链接")
    parser.add_argument("url", help = "需要转换的微信公众号链接")
    parser.add_argument(
        "--show",
        action = "store_true",
        help = "显示浏览器窗口以便调试",
    )
    return parser.parse_args()


async def async_main() -> None:
    """
    Run the WeChat URL converter CLI.

    Args:
        None.

    Returns:
        None.
    """
    add_project_root_to_path()
    args = parse_args()

    logger.info("=" * 80)
    logger.info("Convert WeChat URL")
    logger.info("=" * 80)

    if not is_long_url(args.url):
        short_id = extract_short_id(args.url)
        if short_id:
            print(f"https://mp.weixin.qq.com/s/{short_id}")
            return
        raise SystemExit("错误: 不是有效的微信公众号长链接")

    short_url = await convert_long_to_short(long_url = args.url, headless = not args.show)
    print(short_url)


if __name__ == "__main__":
    logging.basicConfig(
        level = logging.INFO,
        format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers = [logging.StreamHandler()],
    )
    asyncio.run(async_main())
