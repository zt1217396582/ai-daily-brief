# 常用网站同步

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

## 更新已有服务

先更新 Worker，再发布静态前端。沿用原私有仓库、GitHub App、站点和密钥，无需新增权限。服务读写同一个 `bookmarks.json`，原有 `version: 1` 和 `sites` 继续保留。新分组与星标字段可选，只有确认阅读同步并写入记录时才添加 `library`。网站接口不会返回笔记，阅读接口不会返回网址清单。发布页面不会写入私人数据。如需回退前端，保留新版 Worker 以兼容扩充后的文件。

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
