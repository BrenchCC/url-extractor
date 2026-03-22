# URL Extractor

智能读取任意 URL 内容，自动识别平台，并按 `Firecrawl -> Jina -> Playwright` 的顺序降级读取。

## 目标

- 优先读取当前技能目录下的 `config.local.json`
- 从配置中获取 `firecrawl_api_key` 和 `conda_env_name`
- 当配置缺失时，自动走备选方案，不让调用方卡死在单一依赖上

## 配置文件

本技能的配置文件固定为当前技能目录下的：

```text
./config.local.json
```

示例：

```json
{
  "conda_env_name": "url-extractor",
  "firecrawl_api_key": "fc-YOUR_API_KEY"
}
```

## 配置读取规则

无论是人手执行、脚本调用，还是任意 Code Agent 使用本技能，都应先查找当前技能目录下的 `config.local.json`。

### API Key 读取顺序

1. `./config.local.json` 中的 `firecrawl_api_key`
2. 环境变量 `FIRECRAWL_API_KEY`
3. 如果仍然没有，则跳过 Firecrawl，自动使用 Jina；必要时再降级到 Playwright

### Conda 环境读取顺序

1. `./config.local.json` 中的 `conda_env_name`
2. 当前激活环境 `CONDA_DEFAULT_ENV`
3. 约定默认环境名 `url-extractor`
4. 如果以上都不可用，则直接退回 `python3`

## 推荐执行约定

如果 `config.local.json` 里存在 `conda_env_name`，优先使用该环境执行 Python：

```bash
conda run -n url-extractor python scripts/url_extractor.py "https://example.com"
```

如果没有可用的 Conda 环境，则使用：

```bash
python3 scripts/url_extractor.py "https://example.com"
```

## 读取策略

### 1. Firecrawl

- 首选策略
- 需要 `firecrawl_api_key`
- 适合大多数动态网页

### 2. Jina

- 免费备选
- 不需要 API Key
- 当 Firecrawl 不可用或未配置时自动启用

### 3. Playwright

- 浏览器级兜底方案
- 适合登录态页面或强反爬页面
- 某些平台可能需要提前完成登录态配置

## Agent 使用要求

当任何 Code Agent 拿到这个技能时，必须遵循以下顺序：

1. 先定位技能目录
2. 先读取技能目录下的 `config.local.json`
3. 尝试获取 `firecrawl_api_key` 和 `conda_env_name`
4. 如果 `firecrawl_api_key` 缺失，不报阻塞错误，直接走 Jina / Playwright
5. 如果 `conda_env_name` 缺失或不可用，退回当前 shell 的 Python 执行方式

这条规则应被视为本技能的默认运行前置步骤。

## 使用示例

```bash
python scripts/url_extractor.py "https://mp.weixin.qq.com/s/xxxxx"
python scripts/url_extractor.py "https://www.xiaohongshu.com/explore/xxxxx"
python scripts/url_extractor.py "https://example.com/article"
```

保存输出：

```bash
python scripts/url_extractor.py "https://example.com/article" --save
```

## 支持平台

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

## 目录结构

```text
url-extractor/
├── README.md
├── SKILL.md
├── config.local.json
├── metadata.json
└── scripts/
    ├── url_extractor.py
    ├── url_identifier.py
    ├── save_content.py
    └── wechat_reader.py
```
