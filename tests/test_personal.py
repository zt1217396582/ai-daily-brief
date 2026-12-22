import unittest
from ai_brief.developers import observed_releases
from ai_brief.personal import interests, reader_records, watch_changes


class ReaderTests(unittest.TestCase):
    def test_reader_localizes_only_a_known_pattern_or_a_checked_takeaway(self):
        from ai_brief.personal import attach_updates
        notes = {str(i):dict(kind="材料",flash="工具更新",title=t) for i,t in enumerate((
            "Unity 6010.1.5f2","An unknown tool", "Another tool"))}
        notes["2"].update(tutorial=True,summary="用实测数据定位请求延迟。")
        attach_updates(notes)
        self.assertIn("6010.1.5f2", notes["0"]["caption"][0])
        self.assertNotIn("caption",notes["1"])
        self.assertEqual(notes["2"]["title"],"Another tool")
        self.assertEqual(notes["2"]["caption"][0],"用实测数据定位请求延迟")

    def test_only_same_publisher_model_launch_is_attached(self):
        from ai_brief.personal import attach_updates
        story = dict(kind="报道", proof=1, title="谷歌发布 Gemini Sample：参数", day="2026-12-19")
        note = dict(kind="材料", flash="开发日志", title="Gemini API · Gemini Sample (id) generally available", day="2026-12-18")
        partner = dict(note, title=note["title"].replace("Gemini API", "Perplexity API"))
        old = dict(note, day="2026-12-14")
        attach_updates(dict(main=story, note=note, partner=partner, old=old))
        self.assertEqual(note["reportKey"], "main")
        self.assertNotIn("reportKey", partner)
        self.assertNotIn("reportKey", old)

    def test_flash_preserves_source_fragments_and_skips_unchecked_discussions(self):
        from ai_brief.observations import DOCS
        base = next(iter(DOCS.values()))
        release = dict(title="Tool · v1.2.3 MCP skills", label="开发日志", date="2026-12-20",
                       checked="2026-12-21T00:01:00+08:00", origin="log", kind="article", url=base+"#part-1")
        item = dict(title="IDE updates", url="https://example.org/log", group="工具更新",
                    time_label="发布", source="IDE", at="2026-12-20")
        radar = {"items":[item, dict(item, url=item["url"]+"?utm_source=x"),
                          dict(item, group="社区讨论", url="https://example.org/unverified")]}
        rows = reader_records([], [], radar, [release, dict(release, url=base+"#part-2"),
                                             dict(release, checked="", url=base+"#part-3")])
        live = [v for v in rows.values() if v.get("flash")]
        self.assertEqual(len(live), 3)
        self.assertEqual({r["url"] for r in live}, {item["url"], base+"#part-1", base+"#part-2"})
        self.assertTrue(all(not r.get("step") for r in live))
        self.assertTrue(all(r["context"]=="代理与工具" for r in live if r["url"].startswith(base)))

    def test_milestones_require_a_verified_product_change(self):
        from ai_brief.use_cases import milestone
        title="新助手在 Windows 上线，可跨应用点击和输入并操控电脑"
        action="AI 智能体可以用语音操作电脑。"
        self.assertIsNone(milestone(title,action,proof=0,primary=True))
        self.assertIsNone(milestone(title,action,proof=1))
        self.assertEqual(milestone(title,action,proof=2)["label"],"跨应用操控")
        self.assertIsNone(milestone('传闻 OpenAI 将推出下一代大模型',proof=2))
        self.assertEqual(milestone("DeepSeek 发布 V4.1-Flash-1214：强化并行工具调用",proof=2)["label"],"模型发布")
        self.assertIsNone(milestone("新一代 AI 模型发布，仅向企业团队开放",proof=2))

    def test_practical_facets_and_evidence(self):
        self.assertIn("desktop",interests("ChatGPT 推送 Skydive，支持语音操控电脑"))
        self.assertIn("models",interests("Running a model on a 12 GB GPU"))
        self.assertIn("creative",interests("3D character editor"))
        self.assertNotIn("game",interests("游戏公测，手游开启新赛季"))
        item=dict(title="Unity 插件",url="https://example.org/unity",source="AMD",group="渲染",at="2026-12-15")
        def eligible(row):
            return next(iter(reader_records([],[],{"items":[row]}).values()))["tutorial"]
        self.assertFalse(eligible(item))
        with_note=dict(item,note=dict(trial="对比帧时间",quote="frame timings",problem="图形分析"))
        self.assertTrue(eligible(with_note))
        self.assertFalse(eligible(dict(with_note,group="社区讨论")))

    def test_facets_can_overlap_without_partial_hits(self):
        self.assertEqual(interests("Godot shader rendering"), ["game", "graphics"])
        self.assertEqual(interests("Cloud client and video"), [])
        self.assertEqual(interests("Codex CLI"), ["coding", "tools"])
        self.assertEqual(interests("Kubernetes vLLM"), ["ml", "infra"])
        self.assertIn("graphics", interests("Blender asset tools for Codex"))
        self.assertNotIn("graphics", interests("vLLM GPU inference"))
        self.assertIn("graphics", interests("vLLM GPU inference for Vulkan rendering"))

    def test_notices_keep_repository_identity_and_skip_repeat_or_stale_observations(self):
        past = [dict(cards=[dict(id="21", observed="2026-12-10T17:00:00+08:00")])]
        release = dict(kind="stable", url="https://github.com/team/a/releases/tag/v2", tag="v2",
                       at="2026-12-11T01:00:00+08:00")
        rows = [dict(id="22", signals=[release]), dict(id="21", signals=[release, release])]
        notices = observed_releases(rows, past)
        self.assertEqual(notices, [{"id": "21", **release}])
        self.assertFalse(observed_releases(rows, past + [dict(cards=[], release_notices=notices)]))
        rows[-1]["basis_date"] = "2026-12-10"
        self.assertFalse(observed_releases(rows, past))

    def test_followups_use_saved_keys_and_read_only_new_evidence(self):
        post = dict(title="a", date="2026-12-11", summary="s", impact="i",
                    href="a", story_href="a/", original="https://example.org/test")
        next_post = dict(post, title="b", date="2026-12-12", href="b", story_href="b/", previous_hrefs=["a"])
        card = dict(id="2", name="a/x", reading={"purpose":"tools"}, topic="infra", description="",
                    url="https://github.com/a/x", developments=[])
        updated = dict(card, developments=[{"label":"正式版 1.1", "url":"https://github.com/a/x/releases/tag/v1.1"}])
        projects = [dict(latest=updated, day="2026-12-13", cards=[
            dict(day="2026-12-11", card=card), dict(day="2026-12-13", card=updated)])]
        rows = reader_records([next_post,post], projects, {})
        self.assertEqual(rows["a"]["updates"], [["2026-12-12","b","b/"]])
        self.assertFalse(rows["b"]["updates"])
        self.assertEqual(rows["developers/#saved:2"]["updates"][0][:2], ["2026-12-13","正式版 1.1"])

    def test_notice_and_pick_share_one_first_seen_timestamp_and_release_evidence(self):
        stamp = "2026-12-13T00:52:00+08:00"
        v = dict(kind="stable", at="2026-12-12T09:00:00+08:00", tag="v2",
                 url="https://github.com/team/a/releases/tag/v2")
        notice = dict(v, received=stamp, highlights="Added support for WebGPU")
        watch = watch_changes(dict(cards=[], releases=[notice]))
        self.assertEqual(watch[0]["at"], stamp)
        self.assertEqual(watch[0]["evidence"], notice["highlights"])
        self.assertTrue(watch[0]["stable"])
        c = dict(versions=[v], developments=[dict(label="正式版 v2", url=v["url"], text="新增 WebGPU 支持", major=True)])
        results = watch_changes(dict(cards=[dict(day="2026-12-14", card=c)], releases=[notice]))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["at"], stamp)
        self.assertTrue(results[0]["major"])
        self.assertEqual(results[0]["evidence"], notice["highlights"])

    def test_notice_prefers_evidence_when_one_signal_lacks_it(self):
        past = [dict(cards=[dict(id="21", observed="2026-12-10T17:00:00+08:00")])]
        release = dict(kind="preview", url="https://github.com/team/a/releases/tag/v3", tag="v3",
                       at="2026-12-11T01:00:00+08:00")
        rows = [dict(id="21", signals=[release, dict(release, highlights="Added support for Windows")])]
        notices = observed_releases(rows, past)
        changes = watch_changes(dict(cards=[], releases=notices))
        self.assertFalse(changes[0]["stable"])
        self.assertEqual(changes[0]["evidence"], "Added support for Windows")

    def test_profile_uses_the_actual_job_and_separates_hype(self):
        from ai_brief.use_cases import profile, project_profile
        db = project_profile(dict(name="sample/db", topics=["ai","sql"],
                             reading=dict(purpose="跨数据库查询客户端")))
        self.assertFalse(db["central"])
        shader = profile("WebGPU 场景渲染", "用着色器绘制场景")
        self.assertFalse(shader["ai"])
        self.assertIn("engine", shader["jobs"])
        self.assertFalse(profile("某 AI 公司宣布融资，发布财务报告")["frontier"])
        self.assertIn("automate", profile("Codex 桌面助手", "可通过语音操作电脑")["jobs"])
        self.assertIn("research", profile("发布会议转写 AI 工具")["jobs"])
        self.assertIn("memory", profile("本地大模型要多少显存？")["paths"])
        self.assertNotIn("engine", profile("AI 工具", "把结构化界面渲染为可交互组件")["jobs"])

    def test_checked_materials_keep_task_identity_but_unverified_notices_stay_out(self):
        notice = dict(url="https://example.org/info", origin="official")
        tool = dict(url="https://example.org/calc", origin="automatic", kind="tool", date="2026-12-14",
                    title="LLM Memory Calculator", label="工具首见", checked="2026-12-16T10:00:00+08:00",
                    tasks=["local","compare"])
        rows = reader_records([], [], {}, [notice, tool])
        self.assertEqual(len(rows), 1)
        r = next(iter(rows.values()))
        self.assertEqual(r["day"], "2026-12-14")
        self.assertTrue(r["tool"])
        self.assertFalse(r["tutorial"])
        self.assertEqual(r["jobs"], ["local","compare"])

    def test_use_conditions_are_from_the_article_not_the_assumed_reader(self):
        from ai_brief.use_cases import story_profile
        migration = story_profile("Hugging Face 推出新工具，从 S3 迁移 PB 级数据", "云端复制")
        self.assertFalse(migration["central"])
        self.assertTrue(migration["specialist"])
        flow = story_profile("向符合条件的订阅者开放 AI 视频创作工具", "可生成多镜头视频")
        self.assertEqual(flow["jobs"][0], "create")
        self.assertEqual(flow["access"], ["核对套餐"])
        self.assertNotIn("access", story_profile("Copilot 工具面向所有套餐开放", "无需订阅"))
        self.assertEqual(story_profile("新模型", "向美国、加拿大和韩国用户分批开放")["access"], ["核对地区","分批开放"])
        self.assertIn("build", story_profile("Hugging Face 发布 Tokenizers 1.0.0，单线程编码提速", "")["jobs"])
        self.assertTrue(story_profile("模型仅向获批合作伙伴开放", "")["specialist"])

    def test_site_suggestion_does_not_make_a_tool_an_ai_project(self):
        tool = dict(url="https://example.org/demo", title="WebGL demo", origin="automatic", kind="tool",
                    date="2026-12-15", checked="2026-12-15T10:01:00+08:00", label="工具首见",
                    tasks=["engine"], use="本站建议 · 比较 AI 画面")
        row = next(iter(reader_records([], [], {}, [tool]).values()))
        self.assertFalse(row["ai"])
        self.assertFalse(row["tutorial"])
        self.assertEqual(row["step"], tool["use"])

    def test_project_evidence_distinguishes_agent_plugins_from_repository_topics(self):
        from ai_brief.use_cases import project_profile, profile
        c = dict(name="team/example", topics=["ai", "codex", "agent-skills"],
                 reading=dict(purpose="把代码仓库整理为架构图"))
        self.assertFalse(project_profile(c)["central"])
        self.assertTrue(project_profile(dict(c, description="An Agent Skill for Codex"))["central"])
        ui = profile("UI", "把模型的流式输出渲染为界面组件")
        self.assertTrue(ui["central"])
        self.assertIn("connect", ui["jobs"])
        self.assertNotIn("engine", ui["jobs"])
        self.assertIn("research", profile("AI 智能体抓取网页并获取 Markdown")["jobs"])
        self.assertIn("connect", profile("基于 PyTorch 进行推理与训练")["jobs"])
