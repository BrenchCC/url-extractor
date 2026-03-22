#!/usr/bin/env python3
"""
Save markdown content and related images to local files.
"""

import argparse
import logging
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import requests

sys.path.append(os.getcwd())

from scripts.skill_config import DEFAULT_BROWSER_USER_AGENT
from scripts.skill_config import add_project_root_to_path
from scripts.skill_config import get_default_output_dir

logger = logging.getLogger(__name__)


def sanitize_filename(name: str, max_length: int = 50) -> str:
    """
    Convert text into a safe file name.

    Args:
        name: The original file name candidate.
        max_length: The maximum output length.

    Returns:
        A sanitized file name.
    """
    cleaned_name = re.sub(r'[<>:"/\\|?*\n\r\t]', "", name)
    cleaned_name = re.sub(r"\s+", " ", cleaned_name).strip()
    if len(cleaned_name) > max_length:
        cleaned_name = cleaned_name[:max_length]
    return cleaned_name or "untitled"


def extract_title_from_content(content: str) -> str:
    """
    Extract a reasonable title from markdown content.

    Args:
        content: Markdown content.

    Returns:
        The extracted title.
    """
    markdown_match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
    if markdown_match:
        return markdown_match.group(1).strip()

    lines = [line.strip() for line in content.strip().splitlines() if line.strip()]
    if lines:
        first_line = lines[0]
        if len(first_line) < 100:
            return first_line

    return "untitled"


def extract_images_from_content(content: str) -> List[str]:
    """
    Extract image URLs from markdown content.

    Args:
        content: Markdown content.

    Returns:
        A list of unique image URLs.
    """
    markdown_images = re.findall(r"!\[.*?\]\((https?://[^\s\)]+)\)", content)
    direct_images = re.findall(
        r"(https?://[^\s\)]+\.(?:jpg|jpeg|png|gif|webp|bmp)[^\s\)]*)",
        content,
        re.IGNORECASE,
    )
    xiaohongshu_images = re.findall(r"(https?://sns-webpic[^\s\)]+)", content)
    all_images = markdown_images + direct_images + xiaohongshu_images
    return list(dict.fromkeys(all_images))


def infer_image_extension(image_url: str, content_type: str) -> str:
    """
    Infer the local file extension for an image response.

    Args:
        image_url: The original image URL.
        content_type: The HTTP content type.

    Returns:
        The file extension including the leading dot.
    """
    normalized_url = image_url.lower()
    normalized_type = content_type.lower()

    if "webp" in normalized_type or "webp" in normalized_url:
        return ".webp"
    if "png" in normalized_type or "png" in normalized_url:
        return ".png"
    if "gif" in normalized_type or "gif" in normalized_url:
        return ".gif"
    return ".jpg"


def download_image(image_url: str, save_dir: Path, index: int) -> Optional[str]:
    """
    Download an image into the target directory.

    Args:
        image_url: The source image URL.
        save_dir: The destination directory.
        index: The image sequence number.

    Returns:
        The saved file name on success, otherwise ``None``.
    """
    try:
        response = requests.get(
            image_url,
            headers = {
                "User-Agent": DEFAULT_BROWSER_USER_AGENT,
                "Referer": "https://www.xiaohongshu.com/",
            },
            timeout = 30,
        )
        response.raise_for_status()
    except Exception as exc:
        logger.warning("Failed to download image %s: %s", image_url, exc)
        return None

    file_extension = infer_image_extension(
        image_url = image_url,
        content_type = response.headers.get("content-type", ""),
    )
    file_name = f"img_{index:02d}{file_extension}"
    file_path = save_dir / file_name

    with open(file_path, "wb") as file:
        file.write(response.content)

    logger.info("Downloaded image: %s", file_name)
    return file_name


def save_content(
    content: str,
    url: str,
    output_dir: Optional[str] = None,
    title: Optional[str] = None,
) -> Dict[str, object]:
    """
    Save content and downloaded images to a dated local folder.

    Args:
        content: Markdown content to persist.
        url: The source URL.
        output_dir: Optional override for the output directory.
        title: Optional precomputed title.

    Returns:
        A dictionary describing the save result.
    """
    target_root = Path(output_dir or get_default_output_dir())
    target_root.mkdir(parents = True, exist_ok = True)

    resolved_title = title or extract_title_from_content(content)
    folder_name = f"{datetime.now().strftime('%Y-%m-%d')}_{sanitize_filename(resolved_title)}"
    content_dir = target_root / folder_name
    content_dir.mkdir(parents = True, exist_ok = True)

    images = extract_images_from_content(content)
    image_mapping: Dict[str, str] = {}

    if images:
        logger.info("Found %s images to download", len(images))

    for index, image_url in enumerate(images, start = 1):
        local_name = download_image(image_url = image_url, save_dir = content_dir, index = index)
        if local_name:
            image_mapping[image_url] = local_name

    updated_content = content
    for original_url, local_name in image_mapping.items():
        updated_content = updated_content.replace(original_url, local_name)

    metadata = (
        f"---\n"
        f"title: {resolved_title}\n"
        f"url: {url}\n"
        f"saved_at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"images: {len(image_mapping)}\n"
        f"---\n\n"
    )

    markdown_path = content_dir / "content.md"
    with open(markdown_path, "w", encoding = "utf-8") as file:
        file.write(metadata + updated_content)

    logger.info("Saved content to %s", content_dir)
    return {
        "success": True,
        "dir": str(content_dir),
        "md_file": str(markdown_path),
        "images": len(image_mapping),
        "title": resolved_title,
    }


def parse_args() -> argparse.Namespace:
    """
    Parse command line arguments.

    Args:
        None.

    Returns:
        Parsed command line arguments.
    """
    parser = argparse.ArgumentParser(description = "保存 Markdown 内容和图片到本地目录")
    parser.add_argument("source", help = "Markdown 文件路径，或者直接传入 Markdown 内容")
    parser.add_argument("url", nargs = "?", default = "unknown", help = "原始 URL")
    parser.add_argument(
        "--output-dir",
        default = None,
        help = "自定义输出目录",
    )
    parser.add_argument(
        "--title",
        default = None,
        help = "手动指定保存标题",
    )
    return parser.parse_args()


def main() -> None:
    """
    Run the content saver CLI.

    Args:
        None.

    Returns:
        None.
    """
    add_project_root_to_path()
    args = parse_args()

    logger.info("=" * 80)
    logger.info("Save content")
    logger.info("=" * 80)

    source_path = Path(args.source)
    if source_path.is_file():
        with open(source_path, "r", encoding = "utf-8") as file:
            content = file.read()
    else:
        content = args.source

    result = save_content(
        content = content,
        url = args.url,
        output_dir = args.output_dir,
        title = args.title,
    )
    print(result["dir"])


if __name__ == "__main__":
    logging.basicConfig(
        level = logging.INFO,
        format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers = [logging.StreamHandler()],
    )
    main()
