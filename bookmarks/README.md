# 常用网站同步

「我的收藏 → 我的网站」和首页常用栏共用一份清单。首页按最近添加的顺序显示，桌面最多六个，窄屏显示两个，点「全部」进入管理页。只有授权的本人能读取或修改。更新无需重建早报，也不调用 OpenAI API。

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

1. 电脑从[我的收藏](https://zt1217396582.github.io/ai-daily-brief/saved/#websites)连接 GitHub，添加一个带路径和锚点的公开网址。看到「已同步至 GitHub」后，在首页点快捷入口，检查新标签页中的完整网址。
2. 在手机或另一浏览器登录同一 GitHub 账号，确认能读取并打开该网址。移除后刷新电脑端。未连接时首页不展示私人清单。点「断开连接」应立即隐藏网站。
3. 确认原有新闻、项目、笔记和 Markdown 导出仍在本机。需要备份网站时，可从私有仓库下载 `bookmarks.json`。移除网站会更新当前清单，历史提交仍能查到旧网址，请避免收藏带访问密钥的链接。

## 故障处理

- 连接仅在当前标签页的会话中有效，最长 8 小时，过期或新开标签页时可能需要再次连接。浏览器只保存短期加密票据和授权过程所需的临时信息。服务使用 PKCE 核验授权，校验用户 ID、仓库归属和私有状态。断开时尝试撤销当前令牌。需要彻底停用时可在 GitHub 撤销该应用授权。
- 写入使用 [GitHub Contents API](https://docs.github.com/en/rest/repos/contents#create-or-update-file-contents) 的文件版本校验。每次仅应用一次新增或移除操作，遇到冲突会读取最新文件并重试。读取失败可点「重试」。有分支但文件丢失、格式异常或文件超过 512 KiB 时停止写入，先核对仓库历史。
- 未配置服务时，首页不加载收藏脚本，收藏页保留本机功能。离线验证可在项目根目录执行 `node --test bookmarks/worker.test.mjs` 和 `python -m unittest discover -s tests`，两者均不需要真实收藏或密钥。
