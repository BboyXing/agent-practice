# 课程文档来源与抓取方式

4 篇飞书文档（2026-12-07 已抓全文到 `docs/ch01.md`~`ch04.md`，另留副本于 `/tmp/feishu_{1..4}.txt`）：

1. 第一章：https://geekbang.feishu.cn/docx/IuiUdRYI6oargixn9rFcDGVNnLb
2. 第二章：https://geekbang.feishu.cn/docx/PuMGdIt0fohNwGxElBkctcesnnd
3. 第三章：https://geekbang.feishu.cn/docx/NWQ5dNl5jokX6jx5VfCchw7mn6g
4. 第四章：https://geekbang.feishu.cn/docx/Bim9d2egRontp5xgkSRc6h6BnWg

若本地 `docs/` 与 `/tmp` 都丢失，需要重新抓取：飞书正文懒加载在内部滚动容器里，必须用 Playwright 类浏览器打开，先找到 `overflowY=auto/scroll` 且 `scrollHeight>clientHeight` 的 div 作为滚动容器，再小步滚动 + 逐行去重累积 `document.body.innerText`（不能直接读，滚出视口的内容会被卸载）。
