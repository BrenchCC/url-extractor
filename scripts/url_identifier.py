#!/usr/bin/env python3
"""
Identify the platform and recommended reading strategy for a URL.
"""

import argparse
import json
import logging
import os
import sys
from typing import Dict
from urllib.parse import urlparse

sys.path.append(os.getcwd())

from scripts.skill_config import add_project_root_to_path

logger = logging.getLogger(__name__)

PLATFORM_RULES = {
    "wechat": {
        "name": "微信公众号",
        "domains": ["mp.weixin.qq.com"],
        "strategy": "browser",
        "script": "wechat_reader.py",
    },
    "xiaohongshu": {
        "name": "小红书",
        "domains": ["xiaohongshu.com", "xhslink.com", "www.xiaohongshu.com"],
        "strategy": "browser",
        "script": "xiaohongshu_reader.py",
    },
    "toutiao": {
        "name": "今日头条",
        "domains": ["toutiao.com", "www.toutiao.com"],
        "strategy": "jina",
    },
    "douyin": {
        "name": "抖音",
        "domains": ["douyin.com", "www.douyin.com", "v.douyin.com"],
        "strategy": "browser",
    },
    "taobao": {
        "name": "淘宝",
        "domains": ["taobao.com", "item.taobao.com", "world.taobao.com"],
        "strategy": "browser",
    },
    "tmall": {
        "name": "天猫",
        "domains": ["tmall.com", "detail.tmall.com"],
        "strategy": "browser",
    },
    "jd": {
        "name": "京东",
        "domains": ["jd.com", "item.jd.com"],
        "strategy": "jina",
    },
    "baidu": {
        "name": "百度",
        "domains": ["baidu.com", "www.baidu.com", "baijiahao.baidu.com"],
        "strategy": "jina",
    },
    "zhihu": {
        "name": "知乎",
        "domains": ["zhihu.com", "www.zhihu.com", "zhuanlan.zhihu.com"],
        "strategy": "jina",
    },
    "weibo": {
        "name": "微博",
        "domains": ["weibo.com", "www.weibo.com", "m.weibo.cn"],
        "strategy": "browser",
    },
    "bilibili": {
        "name": "B站",
        "domains": ["bilibili.com", "www.bilibili.com", "b23.tv"],
        "strategy": "jina",
    },
}


def identify_platform(url: str) -> Dict[str, str]:
    """
    Identify the platform and preferred strategy for a URL.

    Args:
        url: The source URL to classify.

    Returns:
        A dictionary containing platform metadata.
    """
    parsed_url = urlparse(url)
    domain = parsed_url.netloc.lower()

    for platform_id, info in PLATFORM_RULES.items():
        if any(candidate in domain for candidate in info["domains"]):
            return {"id": platform_id, **info}

    return {
        "id": "generic",
        "name": "通用网站",
        "domains": [],
        "strategy": "jina",
    }


def get_jina_url(url: str) -> str:
    """
    Build the Jina Reader proxy URL for a source URL.

    Args:
        url: The original page URL.

    Returns:
        The Jina Reader URL.
    """
    return f"https://r.jina.ai/{url}"


def parse_args() -> argparse.Namespace:
    """
    Parse command line arguments.

    Args:
        None.

    Returns:
        Parsed command line arguments.
    """
    parser = argparse.ArgumentParser(description = "识别 URL 所属平台与推荐读取策略")
    parser.add_argument("url", help = "需要识别的平台 URL")
    parser.add_argument(
        "--json",
        action = "store_true",
        help = "Only print the JSON result",
    )
    return parser.parse_args()


def main() -> None:
    """
    Run the URL identifier CLI.

    Args:
        None.

    Returns:
        None.
    """
    add_project_root_to_path()
    args = parse_args()
    platform = identify_platform(args.url)

    if args.json:
        print(json.dumps(platform, ensure_ascii = False, indent = 2))
        return

    logger.info("=" * 80)
    logger.info("Platform identification")
    logger.info("=" * 80)
    print(json.dumps(platform, ensure_ascii = False, indent = 2))
    print(f"\n平台: {platform['name']}")
    print(f"推荐策略: {platform['strategy']}")

    if platform["strategy"] == "jina":
        print(f"Jina URL: {get_jina_url(args.url)}")
    elif platform["strategy"] == "browser":
        print(f"脚本: {platform.get('script', '需要浏览器自动化')}")


if __name__ == "__main__":
    logging.basicConfig(
        level = logging.INFO,
        format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers = [logging.StreamHandler()],
    )
    main()
