# App Store 评论页面 DOM 参考

目标页面结构基于 CN App Store (apps.apple.com/cn) 的实际 DOM 分析。

## 评论页面 URL

```
https://apps.apple.com/{country}/app/{app_name}/id{app_id}?see-all=reviews
```

示例: `https://apps.apple.com/cn/app/workout-for-women-home-gym/id839285684?see-all=reviews`

## CSS 选择器参考

App Store 使用 Web Components / Svelte 渲染评论卡片，关键选择器:

| 元素 | 选择器 | 说明 |
|:---|:---|:---|
| 评论容器 | `.we-customer-review` | 每一条评论卡片 |
| 评论标题 | `h3.we-customer-review__title` | 如 "很棒的App" |
| 星级评分 | `figure.we-star-bar-gallery__custom-ratings` | aria-label 含 "X 星" |
| 日期 | `time` | datetime 属性 |
| 作者 | `.we-customer-review__user span` | 用户名 |
| 正文 | `.we-customer-review__body` | 评论内容预览(截断) |

## accessibility-tree 快照（agent-browser）

使用 `agent-browser snapshot --full` 获取到的可访问性树结构:

```
RootWebArea "App Store"
  main
    heading "Workout for Women: Home Gym"
    StaticText "评分与评论"
    StaticText "4.8 / 5"
    StaticText "527 个评分"
    button "撰写评论"
    list → listitem → group → StaticText "最有用"
      heading "不好用"              ← 评论标题
      list "5 星"                   ← 星级
      time "2024-12-20"            ← 日期
      StaticText "username"        ← 作者
      paragraph "内容..."          ← 评论正文
    ...
    button "下一页"                  ← 分页
```

## 反爬注意事项

1. **地区限制**: 国内 IP 访问 US 商店会被重定向到 CN 商店
2. **反自动化检测**: 需设置真实 `user_agent` 和 `--disable-blink-features=AutomationControlled`
3. **滚动加载**: 评论是通过 IntersectionObserver 懒加载的，需持续滚动触发
4. **rate limit**: 请求间隔建议 ≥ 1 秒
5. **未登录限制**: 未登录只能看到部分评论，部分内容截断

## iTunes RSS Feed API

```
# 格式
https://itunes.apple.com/{country}/rss/customerreviews/page={n}/id={app_id}/sortBy=mostRecent/json

# 特性
- 无需 API Key，无需认证
- 每页 50 条，最多 10 页 (共 500 条)
- 仅包含有文字内容的评论
- 新评论有约 24 小时延迟

# iTunes Lookup API (元数据)
https://itunes.apple.com/lookup?id={app_id}&country={country}

# 返回字段
trackName, artistName, primaryGenreName,
averageUserRating, userRatingCount, version,
currentVersionReleaseDate, bundleId, description
```

## Playwright 反爬配置

```python
browser = p.chromium.launch(
    headless=True,
    args=[
        '--disable-blink-features=AutomationControlled',
        '--no-sandbox',
        '--disable-dev-shm-usage',
    ]
)
context = browser.new_context(
    user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
               'AppleWebKit/537.36 (KHTML, like Gecko) '
               'Chrome/131.0.0.0 Safari/537.36',
    locale='zh-CN',
    viewport={'width': 1280, 'height': 800},
)
```

## 已知限制

| 限制 | 影响 | 缓解 |
|:---|:---|:---|
| RSS 最多 500 条 | 无法获取全部评论 | Playwright 补充 |
| 国内 IP 只能访问 CN 区 | 无法获取 US 评论 | 专注 CN 区 |
| 网页版不显示所有评论 | 部分评论可能遗漏 | 多源并行 |
| 选择器依赖 CSS 类名 | 结构变更会失效 | 缓存兜底 |
