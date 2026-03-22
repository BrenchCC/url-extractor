---
name: url-extractor
description: 智能提取任意 URL 的核心内容，优先读取当前技能目录下的 config.local.json 获取 Firecrawl API Key 和 Conda 环境；若缺失则自动回退到 Jina 或 Playwright，并默认保存到调用时的当前工作目录。
---

# URL Extractor

用于从网页 URL 中提取正文内容、元信息和图片资源，并在需要时将结果保存为本地 Markdown。

## Core Rules

任何 Code Agent、脚本调用方或人工使用者拿到这个技能后，都必须先执行以下规则：

1. 先定位当前技能目录
2. 先读取当前技能目录下的 `config.local.json`
3. 优先从配置中获取 `firecrawl_api_key` 和 `conda_env_name`
4. 如果配置缺失，不要阻塞，继续走备选方案
5. 如果没有显式指定保存目录，默认保存到调用时的当前工作目录

## Config File

固定优先读取：

```text
./config.local.json
```

推荐格式：

```json
{
  "conda_env_name": "url-extractor",
  "firecrawl_api_key": "fc-YOUR_API_KEY"
}
```

## Config Resolution

### Firecrawl API Key

读取顺序：

1. `./config.local.json` 中的 `firecrawl_api_key`
2. 环境变量 `FIRECRAWL_API_KEY`
3. 如果都没有，则跳过 Firecrawl

回退动作：

1. 先尝试 Jina Reader
2. Jina 失败后再尝试 Playwright
3. 不要求用户先补 API Key 才能继续处理任务

### Conda Environment

读取顺序：

1. `./config.local.json` 中的 `conda_env_name`
2. 当前 shell 的 `CONDA_DEFAULT_ENV`
3. 默认值 `url-extractor`
4. 如果仍不可用，则退回 `python3`

## Save Behavior

默认保存规则：

1. 如果调用时传入 `--output-dir`，优先使用该目录
2. 如果没有传入，则默认保存到当前工作目录
3. 保存目录名格式为 `YYYY-MM-DD_标题`

这意味着：

- 技能在什么目录被调用
- 默认结果就保存到那个目录下

## Main Entry

主脚本：

```text
scripts/url_extractor.py
```

推荐调用方式：

```bash
python scripts/url_extractor.py "<url>"
python scripts/url_extractor.py "<url>" --save
python scripts/url_extractor.py "<url>" --save --output-dir "<dir>"
```

如果需要显式指定 Conda 环境：

```bash
conda run -n <conda_env_name> python scripts/url_extractor.py "<url>"
```

## Strategy Order

默认策略链路：

1. Firecrawl
2. Jina Reader
3. Playwright

说明：

- Firecrawl 是首选，高质量，但依赖 API Key
- Jina 是免费备选，不需要 API Key
- Playwright 是浏览器级兜底方案，适用于登录态或复杂页面

## Supported Platforms

- 微信公众号
- 小红书
- 今日头条
- 抖音
- 淘宝
- 天猫
- 京东
- 百度
- 知乎
- 微博
- B 站
- 通用网页

## Related Scripts

- `scripts/url_extractor.py`：主入口，负责策略调度与保存
- `scripts/url_identifier.py`：平台识别
- `scripts/save_content.py`：保存 Markdown 和图片
- `scripts/wechat_reader.py`：微信公众号登录态读取
- `scripts/wechat_reader_v2.py`：微信公众号增强读取
- `scripts/wechat_url_converter.py`：微信公众号长短链接转换

## Expected Agent Behavior

任意 Agent 使用本技能时，应遵循以下行为：

1. 不硬编码 API Key
2. 不硬编码唯一 Conda 环境名
3. 不硬编码保存目录
4. 先看 `config.local.json`
5. 缺少 `firecrawl_api_key` 时继续执行回退链路
6. 缺少 `conda_env_name` 时继续使用当前可用 Python 解释器
7. 默认把结果保存到当前工作目录，而不是写死到个人路径

## Output Expectation

输出内容通常应包含：

- 标题
- 来源平台
- 原始链接
- 正文 Markdown
- 使用的读取策略
- 如有保存操作，返回本地保存路径

## Notes

- `config.local.json` 是本技能的首选配置源
- 当前工作目录是默认保存目录
- 该技能已经统一使用项目名 `url-extractor`
