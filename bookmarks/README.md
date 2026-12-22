# 常用网站同步

## 跨设备续读

在手机和电脑各自连接 GitHub 后，可以在「我的收藏 → 跨设备续读」分别开启。速读页会提示上次主动打开的条目和设备，点击「接着读」才跳转。自动恢复不会启动三秒计时。只开启进度同步时，可用已同步时间找回最近标为已读的条目，无法恢复具体段落。

独立的 `/resume` 仅写入私有仓库的 `reader-resume.json`。响应头 `X-Brief-Resume: 3` 的服务按更新时间保留最近三个不同条目的位置，包括条目标识、正文分段、设备类型和筛选范围。速读位置可附有序的公开内容标识，最多 480 条，收藏筛选列表除外。仅第一条另附七天的公共索引标识。接力时会跳过已离开七天窗口或在本机被屏蔽的条目。旧记录继续按之前的范围恢复。离线时在浏览器保留最近三条待发送位置。Git 历史会保留旧版本。停止同步不删除云端文件。「这台设备单独设置」允许保留本机布局和字号，同时同步主题与关键词。

同时开启「阅读进度」时，本机使用已有进度记录补足「最近阅读」的空位，最多显示三条。补位只使用七天内有时间戳的单条已读，忽略整期进度，标注「已读记录」。它只能打开对应条目，不能推断设备或段落，也不会产生额外上传。关闭进度同步会清空这份备用索引。

新闻、项目或快讯连续显示满三秒后更新位置。点击「留到电脑试」会收藏并设为「准备尝试」。在两端分别开启「收藏与笔记」后，这份清单可在电脑上继续处理。点击「完成试用」只更新处理状态，保留收藏与原有笔记。

## 网站清单

「我的收藏 → 我的网站」和首页常用栏共用一份清单。固定的网站排在前面，桌面最多展示六个，窄屏展示两个。点「全部」可以编辑名称、分组、网址和顺序。只有授权的本人能读取或修改。更新无需重建早报，也不调用 OpenAI API。

## 一次性配置

1. 用站主账号在 [GitHub 新建仓库](https://github.com/new)，名称用 `ai-brief-bookmarks`，选 **Private**，关闭 README、许可证和 .gitignore 初始化。首次读取空仓库不会写文件。第一次成功添加网站时会在默认分支创建 `bookmarks.json`。
2. 打开[预填好的 GitHub App 注册页](https://github.com/settings/apps/new?name=zt1217396582-brief-links&url=https%3A%2F%2Fzt1217396582.github.io%2Fai-daily-brief%2F&callback_urls%5B%5D=https%3A%2F%2Fzt1217396582.github.io%2Fai-daily-brief%2Fsaved%2F&contents=write&public=false&webhook_active=false&request_oauth_on_install=false)，核对下表。注册后在 **Install App** 选择 **Only select repositories**，只选私有收藏仓库。保留用户令牌过期设置。可参阅 [GitHub App 注册参数](https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-using-url-parameters)和[用户授权流程](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app)。

| 设置 | 值 |
|---|---|
| Homepage URL | `https://zt1217396582.github.io/ai-daily-brief/` |
| Redirect URI | `https://zt1217396582.github.io/ai-daily-brief/saved/`，取消勾选 Allow wildcard matching |
| Repository permissions | Contents 读写、Metadata 只读，其余关闭 |
| Webhook 与安装时自动授权 | 关闭 |
| 可安装范围 | 仅此账号 |

3. 核对 [wrangler.jsonc](wrangler.jsonc) 中的站点和仓库。在项目根目录执行下面的命令。首次部署后，服务会拒绝请求，直至三项配置齐全。按 [Cloudflare Secrets 说明](https://developers.cloudflare.com/workers/configuration/secrets/)在本机交互式输入。用 GitHub 站主账号的数字 ID 填 `OWNER_ID`，已登录 GitHub CLI 时可用 `gh api user --jq .id` 查看。其余两项用 GitHub App 的 Client ID 和新生成的 Client secret。无需 GitHub App 私钥，密钥无需写进文件或发到聊天中。

```powershell
Set-Location -LiteralPath bookmarks
npx wrangler@4 login
npx wrangler@4 deploy
npx wrangler@4 secret put OWNER_ID
npx wrangler@4 secret put CLIENT_ID
npx wrangler@4 secret put CLIENT_SECRET
```

4. 在[早报仓库的 Actions 变量](https://github.com/zt1217396582/ai-daily-brief/settings/variables/actions)添加 `BOOKMARK_SERVICE_URL`，只填第 3 步输出的 Worker HTTPS 根地址。新版代码进入默认分支后运行 [AI 资讯早报](https://github.com/zt1217396582/ai-daily-brief/actions/workflows/daily.yml)，勾选 `publish_only`，使用已有归档。移除变量并重新发布可停用前端，私有清单保留。

## 使用与验收

1. 在[我的收藏](https://zt1217396582.github.io/ai-daily-brief/saved/#websites)连接 GitHub。私人设备可勾选「在这台设备保持连接 30 天」。默认只保留当前标签页的短期连接。选择 30 天时需要浏览器支持 IndexedDB、Web Crypto 和 Web Locks，以及 GitHub 签发可续期的令牌。无法保存时会提示本次连接仅对当前标签页有效。
2. 粘贴网址，按需加名称和分组。点星标可以固定到首页。在同一固定状态的网站间拖动手柄，手机和键盘可用「••• → 向前移 / 向后移」。也可以从首页「＋」直接添加。选择「官网图标」后浏览器会从各网站的 HTTPS 根路径请求图标，不发送收藏链接的路径和查询参数。图标加载失败时继续显示首字。
3. 在另一浏览器连接同一 GitHub 账号，核对网址、顺序和分组。「备份」只导出网站清单为 JSON。移除记录后，私有仓库历史仍包含旧内容，请避免收藏带访问密钥的链接。
4. 新闻与项目默认只保存在本机。每台设备单独在收藏页选择「查看同步范围」，核对两端数量后点「开启并合并」。同步内容包括收藏标识、收藏时间、标签、笔记、处理状态、等待条件与相关进展确认时间。不会同步浏览历史、文章已读状态、搜索、个人推荐偏好和首页布局。未开启前不请求 `/library`。
5. 编辑后先保存本机，停止输入片刻再合并。两台设备修改同一记录时，去「我的收藏」核对并选择版本。删除使用单独的移除标记。在空浏览器开启同步会拉取现有记录。切换设备前检查「已同步」提示，必要时点「立即同步」。停止同步保留两端已有副本。断开连接会同时停止该设备的阅读同步并隐藏网站，本机阅读收藏与笔记仍可见。

## 跨设备阅读进度

快讯在进度和收藏中共用 `references/` 加 18 位十六进制来源标识。新版通过 Accept 声明支持该类型。旧页面收到的结果仅包含它们可识别的记录，写入时仍保留快讯。

在每个浏览器进入「我的收藏」，连接同一 GitHub 账号，点「跨设备阅读进度」里的「开启进度同步」。已连接网站收藏的浏览器直接复用登录。进度与「收藏与笔记」分开开启，未开启进度同步时不会请求 `/progress`。

- 首次合并两端记录。旧版记录缺少修改时间时合并已读范围，优先保留云端已有的明确修改。之后只上传发生变化的条目，以设备记录的修改时间判断先后。两端时钟应保持自动校准。恢复未读、批量标记、撤销、整期标记及清除均会同步。
- 新闻使用本站文章标识，项目使用仓库 ID 和读到的更新时刻。新版本仍会重新提示，单纯 Star 变化不会重置进度。整期标记保留确认时刻，后来补入的报道仍可见。进度文件只记录条目标识、状态和修改时间，不包含标题、正文、网站、笔记、搜索、滚动位置、偏好或登录凭据。
- 阅读后先存本机，短暂停顿后批量提交。返回前台和重新联网时自动检查，页面停留在前台时约每 45 秒检查一次。离线或关闭页面前未完成的写入会留待下次联网打开时处理。可在收藏页查看状态或点「立即同步进度」。
- 在本机停止同步或断开连接会停用进度同步。已有本机和云端记录、私有仓库中的 Git 历史仍保留。关闭前如有待上传的更改，可先确认已同步。

## 关注和阅读偏好

在每台设备单独点「开启偏好同步」。前端复用 GitHub 连接，通过受保护的 /preferences 读写私有仓库的 reader-preferences.json。默认关闭。偏好、阅读进度与收藏和笔记的开关相互独立，关闭任一项不会删除本机、云端和提交历史中的已有副本。

- 关键词、仓库、模型、公司和技术方向按条目合并。用途、兴趣学习、首页速读或经典布局、字号和正文阅读模式分别记录。首次遇到冲突保留已有云端值，其后按修改时间合并。取消关注会留下删除记录，防止离线旧设备把它加回来。
- 只合并最近七个推荐日的条目标识，每天最多 48 个。同一用途主动打开上手指南的影响最多计一次，为期七天。有用和隐藏的兴趣权重最多影响十四天，隐藏标记仍可手动恢复。
- 不提交原始访问网址、滚动位置、离开期间清单、屏幕宽度和浏览时长。当前页面不强制切换布局。未上传的改动可在联网后继续合并，停止前请确认已同步。首次写入空仓库沿用现有空书签文件初始化逻辑。

## 更新已有服务

先更新 Worker，再发布静态前端。沿用原私有仓库、GitHub App、站点和密钥，无需新增权限。网站和收藏沿用 `bookmarks.json`。阅读进度单独写入 `reading-progress.json`，最多 512 KiB，每次最多合并 200 项，版本冲突时读回再合并。全空仓库首次写入进度时会先初始化空的网站清单。网页构建不读取私有文件，公开仓库不包含个人进度。

## 故障处理

- 默认连接最长 8 小时。受信任设备在授权日起最多 30 天内可自动[轮换 GitHub 令牌](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/refreshing-user-access-tokens)。原始令牌不返回浏览器。服务签发用途独立的加密票据，浏览器用本机不可导出的密钥再加密后保存在 IndexedDB。服务使用 PKCE、校验用户 ID、仓库归属和私有状态。断开时清理本机连接并尝试撤销当前访问令牌。需要彻底停用时可在 GitHub 撤销该应用授权。
- 写入使用 [GitHub Contents API](https://docs.github.com/en/rest/repos/contents#create-or-update-file-contents) 的文件版本校验。网站变更逐项应用，阅读收藏按记录版本批量合并。文件版本冲突时，服务会读取最新文件再试。同一条笔记出现不同修改时由本人选择。已有分支却找不到文件、格式异常或文件超过 512 KiB 时会停止写入，请先核对仓库历史。
- 未配置服务时，首页不加载连接脚本，收藏页保留本机功能。离线验证可在项目根目录执行 `node --test bookmarks/worker.test.mjs` 和 `python -m unittest discover -s tests`，两者均不需要真实收藏或密钥。

## 可选浏览器回归

本机有 Playwright 和 Chromium 时，从包含真实归档的项目根目录运行以下命令。也可用环境变量 `BRIEF_CHROME` 指向本机 Chrome。测试拦截网络请求，在两个独立浏览器环境中运行真实前端和 Worker。GitHub 登录、令牌、仓库及其写入均在内存中模拟。

```powershell
python -c "from pathlib import Path; import os; from ai_brief.render import render; os.environ['BOOKMARK_SERVICE_URL']='http://127.0.0.1:8748'; render(Path.cwd(), Path('build/reader-check'))"
node tests/reader.browser.mjs
```
