# AI 资讯早报

每天香港时间 00:17 生成上一完整自然日的中文早报，05:43 核对并补发，目标 08:00 前可读。GitHub Actions 运行 Python，OpenAI Responses API 搜索中英文报道并逐篇生成摘要，GitHub Pages 提供静态页面。访问网页无需 API 密钥。

## 部署

1. 将本项目推送至独立的 GitHub 仓库 `ai-daily-brief` 的默认分支。工作流需有提交日报数据的权限。
2. 在领取额度的 OpenAI API 组织中选择项目。将项目密钥保存为仓库的 Actions Secret `OPENAI_API_KEY`。密钥仅注入生成步骤。组织余额和有效期见 [OpenAI 账单](https://platform.openai.com/settings/organization/billing/overview)。
3. 在仓库 Settings → Pages 选择 GitHub Actions。打开 Actions → AI 资讯早报 → Run workflow，默认分支上首次运行即可发布。任务摘要中可取得 Pages 地址。
4. 以后使用同一地址阅读。单期地址为 `issues/YYYY-MM-DD/`，每条新闻都有固定锚点。`archive.html` 支持关键词、日期和主题组合筛选，筛选地址可分享。`topics/` 展示最新刊期及其前六天的报道，每个主题页提供专属 RSS。总订阅 `feed.xml` 保留最近 60 项，含空刊通知。补跑旧日期会保留最新一期首页。

UTC 调度为 16:17 和 21:43。用运行创建时间还原最近一个对应的香港计划时段，避免任务排队跨午夜改变刊期。两次触发共用日报归档。刊期已生成时直接复用。定时任务核对公开首页、当期页面，以及由全部静态文件计算的站点版本。即使只有旧刊、搜索或 RSS 更新，也能检出需要补发的版本。手动补跑可显式指定日期，并重新部署站点。

每条报道的主题链接定位到该月时间线中的同一条新闻，可继续回看同主题前情。主题首页展示近七日进展，月份页可切换到上一或下一有报道的月份。读者还可在报道旁点击“收藏”，再到往期页选择“本机收藏”，与关键词、日期或主题组合筛选。收藏保存在当前浏览器的本地存储中，清除该站点数据会同时清除收藏。

首次生成完整刊期后，工作流按新闻日期备份 JSON。若归档推送碰到并行更新，工作流先合并更新并重新渲染。若推送仍失败，下次补跑可以从 Actions 缓存恢复已生成的刊期。生成步骤有独立的超时，为保存已落盘的搜索和摘要断点预留时间。

每次成功运行的 verify 步骤把计划时间、实际开工时间和公网核验时间写入任务摘要及 delivery 报告。从香港时间 2026-12-02 起，任务摘要也列出最近七个早晨的结果。每期取最早的成功核验，重复发布只计一次。尚未到 08:00 的当天暂不进入分母，缺少核验记录的日期单列。使用已登录的 GitHub CLI 可在本地运行 `python ops/punctuality.py` 查看同一报告。

## 本地运行

在仓库根目录使用 Python 3.12 或更新版本。安装依赖后，通过安全环境变量或本地已忽略的 `.env.local` 提供项目密钥。

```sh
python -m pip install -r requirements.txt
python -m ai_brief
python -m ai_brief --date 2026-11-18
python -m ai_brief --render-only
python -m unittest discover -s tests
```

`--root` 可指定数据与输出目录。生成结果位于 `dist/`。部署以目录方式提供服务；本地可用 `python -m http.server 8000 --directory dist` 预览。

## 选题和计费

- `gpt-6.2-astra` 使用内置 `web_search` 分别检索中英文报道，每次请求的 `max_tool_calls` 为 4。初筛后，在排名前八的候选中优先补查已核实出处最少的事件，每期合并最多两条缺少原始发布或交叉来源的线索。定向检索请求的 `max_tool_calls` 为 2，用量统计取 API 实际返回的搜索记录。采集器只接受有足够正文、可从带时区的时间或 Unix 时间戳核对香港刊发日期的文章。发布方只披露日期时保留日期精度。
- `gpt-6.2-sol` 根据文章材料判断目标日进展、聚合同一事件和同源转述。按入选来源的独立报道数排序，同分优先原始发布。逐篇摘要以原文为依据，校验摘要长度和证据摘录，最多展示 8 条。编辑判断包括模型推断，独立报道数限于本期检索样本。
- `progress/` 存放中断后可复用的链接、选题、已完成摘要与用量。`editions/` 保存完成的日报 JSON。Pages 提供静态 HTML、CSS、JavaScript 和 RSS。整期失败会保留上次站点，额度耗尽时工作流保留断点。成功检索但没有合格新闻时发布空刊。
- 新刊按证据区分原始发布、独立报道、转载或综述；类型不明确时仅展示来源。历史数据缺少分类时保留原始链接。刊期 JSON 的 `quality` 记录定向搜索前的覆盖情况、抓取量、重复链接数，以及按 URL 记录的时间、正文、同源等排除原因。
- 对含相同产品版本或直接引用旧原文的候选，选题时可参照近七个新闻日内最多六条旧闻，检查当日是否有新进展。刊期页、主题页和 RSS 可附上带原始材料的刊后说明。若核实的事件日期与刊期不同，按这两个日期均可搜回同一条报道。RSS 保留原刊发时间与条目标识，并标记后续核对时间。
- 每期 JSON 与 Actions 摘要记录分模型请求数、输入和输出 token 以及搜索动作数。新版同时记录检索、定向核查、选题和摘要各阶段用量，按同一口径列出定向核查前后的候选覆盖。可运行 `python ops/edition_report.py editions/YYYY-MM-DD.json` 重现已归档的统计，并按专用项目核对 [API Usage](https://platform.openai.com/usage)。未收到响应的请求无法由本地完整计量，以平台账单为准。[官方价格](https://developers.openai.com/api/docs/pricing) · [额度范围](https://developers.openai.com/api/docs/guides/chatgpt-api-credits)
