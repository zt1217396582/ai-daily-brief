import unittest
import json
from datetime import date
from html import escape

from ai_brief.sources import ArticleRejected, clean_url, evidence_excerpt, inspect_article, passage_url
from ai_brief.brief import reference_candidates, source_record


class EvidenceTests(unittest.TestCase):
    def test_dated_issuer_update_only_supports_the_specific_addendum(self):
        from ai_brief.sources import inspect_update
        url="https://openai.com/index/meet-skydive/"
        day=date(2026,12,19)
        line="<p><strong>Update on December 18, 2026:</strong> Skydive is now available in the Windows application.</p>"
        html="<main><p>Old release about other products</p>"+line+"<aside>"+line+"</aside></main>"
        result=inspect_update(html,url,day)
        self.assertEqual(result["published"],"2026-12-18")
        self.assertNotIn("Old release",result["body"])
        for bad in (html.replace("18,", "17,"),html.replace("18,", "20,"),
                    html.replace("Update on", "Published on"),html.replace(line,line+line.replace("18,","19,"))):
            with self.assertRaises(ArticleRejected):
                inspect_update(bad,url,day)
        with self.assertRaises(ArticleRejected):
            inspect_update(html,"https://other.example/index/test/",day)

    def test_chinese_news_datelines_match_printed_title_path_and_credit(self):
        day = date(2026, 12, 1)
        title = "同日发布示例"
        body = "<p>" + "出版方在报道中给出了新闻的发布范围和具体条件。" * 12 + "</p>"
        science = (f'<title>{title}—新闻—科学网</title><table id="content"><tr><td><div>'
                   '作者：甲 来源：中国科学报 发布时间：2026/12/1 14:35:35</div></td></tr>'
                   f'<tr><td><div id="content1"><table><tr><td class="style1">{title}</td></tr></table>'
                   + body + '<div class="bq"><p>版权声明</p></div></div></td></tr></table>')
        address = "https://news.sciencenet.cn/htmlnews/2026/12/575642.shtm"
        article = inspect_article(science, address, day)
        self.assertEqual((article["title"], article["credited_publisher"]), (title, "中国科学报"))
        self.assertNotIn("版权声明", article["body"])
        with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
            inspect_article(science, address.replace("/12/", "/11/"), day)
        hong_kong = (f'<title>{title}_香港新聞社</title><div class="a"><div class="hd"><h1>{title}</h1>'
                     '<div class="flex1 hidden-xs"><div>来源：香港新闻网</div><div>2026年12月01日 15:21</div></div>'
                     '<div class="visible-xs"><div class="datetime">2026年12月01日 15:21</div></div></div>'
                     '<div class="bd">' + body + '</div></div>')
        address = "https://www.hkong.cn/2026/1201/79206.shtml"
        self.assertEqual(inspect_article(hong_kong, address, day)["published"], "2026-12-01T15:21:00+08:00")
        with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
            inspect_article(hong_kong.replace("15:21", "19:21", 1), address, day)

    def test_only_cited_unambiguous_notes_become_candidate_sources(self):
        url = "https://example.org/daily"
        proof = "https://publisher.test/news/first"
        html = ('<head><meta property="article:published_time" content="2026-12-01T07:00:00Z"></head>'
                '<article><h1>Afternoon brief</h1><p>' + "The column reports the new announcement. " * 8
                + '<sup><a href="#ref1">1</a> <a href="#ref2">2</a></sup></p></article>'
                '<article><p>Other edition <sup><a href="#ref3">3</a></sup></p></article>'
                f'<ol><li id="ref1"><a href="{proof}">Original</a><a href="#text">Back</a></li>'
                '<li id="ref2"><a href="https://a.test/one">A</a><a href="https://b.test/two">B</a></li>'
                '<li id="ref3"><a href="https://c.test/three">Another edition</a></li></ol>')
        item = inspect_article(html, url, date(2026, 12, 1))
        self.assertEqual(item["references"], [proof])

    def test_cross_day_edit_belongs_to_article_and_uses_hong_kong_midnight(self):
        url = "https://example.org/news/item"
        initial = "2026-12-01T14:30:00Z"
        late = "2026-12-01T16:36:40Z"
        day = date(2026, 12, 1)
        def read(modified, schema_url=url, head_edit=""):
            nodes = [{"@type": "NewsArticle", "url": schema_url, "datePublished": initial, "dateModified": modified},
                     {"@type": "Comment", "datePublished": initial, "dateModified": late}]
            html = (f'<html><head><meta property="article:published_time" content="{initial}">{head_edit}'
                    f'<script type="application/ld+json">{json.dumps({"@graph": nodes})}</script></head>'
                    '<body><article><h1>Release notes</h1><p>' + "The newsroom reviewed the statement. " * 12
                    + '</p></article></body></html>')
            return inspect_article(html, url, day)
        marked = read(late)
        self.assertEqual(marked["updated_after_issue"], "2026-12-02T00:36:40+08:00")
        self.assertEqual(source_record(marked, "independent")["updated_after_issue"], marked["updated_after_issue"])
        self.assertNotIn("updated_after_issue", read("2026-12-01T15:59:59Z"))
        self.assertNotIn("updated_after_issue", read("2026-12-02T00:36:40"))
        self.assertNotIn("updated_after_issue", read(late, url + "-another"))
        self.assertNotIn("updated_after_issue", read(late, head_edit='<meta property="article:modified_time" content="2026-12-02T07:00:00Z">'))

    def test_project_links_use_named_resources_inside_the_publishers_article(self):
        url = "https://huggingface.co/blog/lab/example"
        markup = ('<html><head><title>Project launch</title><meta property="article:published_time" content="2026-12-01T10:00:00Z">'
                  '</head><body><main><h1>Project launch</h1><div class="blog-content"><div class="overflow-clip"><article>'
                  '<p>' + "The team published the complete training code and evaluation results. " * 6
                  + '<a href="https://github.com/lab/example">Code</a><a href="/lab/model">Models</a>'
                  '<a href="https://example.org/download">Data</a><a href="https://github.com/other/baseline">comparison</a>'
                  '</p></article></div></div><a href="https://github.com/outside/footer">Code</a></main></body></html>')
        item = inspect_article(markup, url, date(2026, 12, 1))
        self.assertEqual([link["href"] for link in item["project_links"]],
                         ["https://github.com/lab/example", "https://huggingface.co/lab/model"])
        self.assertEqual(source_record(item, "primary")["project_links"], item["project_links"])

    def test_atyun_binds_its_day_and_source_credit_to_the_article(self):
        url = "https://www.atyun.com/84764.html"
        markup = ('<title>语音模型发布 | ATYUN.COM</title><div class="article_cont"><div class="article_tit">'
                  '<h2>语音模型发布</h2><div class="article_tit_info"><span>2026年11月30日 由 ATYUN编辑部 发表</span></div></div>'
                  '<div class="article_details"><p>' + '用户可以在处理任务的过程中继续对话。' * 20
                  + '</p><div>文章来源：AI Agent</div></div><div>相邻报道不得进入正文</div></div>')
        day = date(2026, 11, 30)
        item = inspect_article(markup, url, day)
        self.assertEqual((item["published"], item["credited_publisher"]), (str(day), "AI Agent"))
        self.assertNotIn("相邻报道", item["body"])
        for html, when, reason in [(markup, date(2026, 11, 29), "outside_date"),
                                   (markup.replace("<h2>语音模型发布", "<h2>其他标题"), day, "missing_publication_time"),
                                   (markup.replace("由 ATYUN编辑部 发表", "活动举行"), day, "missing_publication_time")]:
            with self.assertRaisesRegex(ArticleRejected, reason):
                inspect_article(html, url, when)

    def test_qilu_print_date_matches_issue_path_visible_date_and_print_section(self):
        url = "https://epaper.qlwb.com.cn/qlwb/content/20261125/ArticelA04003SA.htm"
        html = ('<title>齐鲁晚报 -A04版:要闻-2026年11月25日</title><h2>平台上线</h2>'
                '<p class="shijian">齐鲁晚报　2026年11月25日</p><div id="contenttext">记者现场报道。<br>'
                + "十一月二十四日下午，项目在济南公开展示技术服务和使用情况。" * 8 + '<br>'
                '平台介绍了供本地团队使用的功能。</div><p>其他版面的推广内容</p>')
        article = inspect_article(html, url, date(2026, 11, 25))
        self.assertEqual(article["published"], "2026-11-25")
        self.assertNotIn("推广内容", article["body"])
        for wrong in (url.replace("1125", "1124"), url.replace("A04", "A03")):
            with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
                inspect_article(html, wrong, date(2026, 11, 25))
        with self.assertRaisesRegex(ArticleRejected, "outside_date"):
            inspect_article(html, url, date(2026, 11, 24))

    def test_steam_matches_requested_announcement_among_adjacent_posts(self):
        note = {"gid": "102", "clanid": 7, "headline": "Festival dates", "posttime": 1796072721,
                "body": "[h2]Publication schedule[/h2][p]" + "An update for participating developers. " * 6 +
                        '[url="https://example.org/calendar"]Read the calendar[/url][/p]'}
        event = {"gid": "101", "event_name": note["headline"], "published": 1, "hidden": 0, "announcement_body": note}
        other = {**event, "gid": "99", "announcement_body": {**note, "gid": "100", "body": "[p]Previous promotion[/p]"}}
        def page(events):
            return ('<html lang="en"><meta property="article:published_time" content="2026-11-30T21:05:21Z">'
                    '<meta property="og:url" content="https://store.steampowered.com/news/group/7/view/101">'
                    '<div data-partnereventstore="' + escape(json.dumps(events)) + '"></div></html>')
        url = "https://steamcommunity.com/groups/steamworks/announcements/detail/102"
        article = inspect_article(page([other, event]), url, date(2026, 12, 1))
        self.assertNotIn("Previous promotion", article["body"])
        self.assertNotIn("[url", article["body"])
        self.assertEqual(article["references"], ["https://example.org/calendar"])
        with self.assertRaisesRegex(ArticleRejected, "unverified_announcement"):
            inspect_article(page([other]), url, date(2026, 12, 1))
        with self.assertRaisesRegex(ArticleRejected, "conflicting_publication_time"):
            inspect_article(page([{**event, "announcement_body": {**note, "posttime": note["posttime"] - 60}}]), url, date(2026, 12, 1))

    def test_ministry_uses_publication_not_webpage_build_time(self):
        path = "/zwgk/zcfb/art/2026/art_" + "a" * 32 + ".html"
        url = "https://www.mofcom.gov.cn" + path
        html = ('<meta name="SiteDomain" content="www.mofcom.gov.cn"><meta name="ArticleTitle" content="部门公告">'
                '<meta name="Url" content="' + path + '"><meta name="PubDate" content="2026-11-30 20:01">'
                '<meta name="MakeTime" content="2026-12-02 02:43:32"><div class="jgLBox"><div class="art-title">部门公告</div>'
                '<div class="art-con"><p>发布单位和发文日期等元数据。</p></div><div class="art-con"><p>' +
                "通知正文与发布事项。" * 30 + '</p></div><p>旁栏推荐内容不属于正文。</p></div>')
        article = inspect_article(html, url, date(2026, 11, 30))
        self.assertEqual(article["published"], "2026-11-30T20:01:00+08:00")
        self.assertIn("通知正文", article["body"])
        self.assertNotIn("旁栏", article["body"])
        with self.assertRaisesRegex(ArticleRejected, "outside_date"):
            inspect_article(html, url, date(2026, 12, 1))

    def test_google_scopes_links_and_keeps_list_items_with_their_model_heading(self):
        text = "The publisher announced the changes available to eligible subscribers. " * 3
        url = "https://blog.google/products/project-update/"
        html = ('<html lang="en"><meta property="article:published_time" content="2026-11-18T18:00:00Z">'
                '<main><article><h1>Project update</h1><p>Auto-generated summary outside the article</p>'
                '<div class="uni-content uni-blog-article-container"><div class="rich-text">'
                f'<p>{text}</p><h2>Updates to the earlier model</h2><ul><li>In the earlier model:'
                '<ul><li><a href="https://example.com/limits">Explore up to three minutes per session</a></li></ul>'
                '</li></ul></div><p><a href="https://example.com/signup">Subscribe to newsletter</a></p>'
                '</div></article></main></html>')
        article = inspect_article(html, url, date(2026, 11, 19))
        self.assertEqual(article["body"].splitlines(), [text.strip(), "Updates to the earlier model",
                         "In the earlier model: Explore up to three minutes per session"])
        self.assertEqual(article["references"], ["https://example.com/limits"])
        self.assertEqual((article["title"], article["language"]), ("Project update", "en"))

    def test_cna_keeps_publication_time_and_credited_newsroom_with_the_article(self):
        url = "https://www.channelnewsasia.com/asia/report-6584351"
        body = "A buyer described the terms of the order in an interview. " * 5
        html = ('<html lang="en"><meta property="article:published_time" content="2026-11-26T14:11:04+08:00">'
                '<article class="node--article-content" data-node-id="6584351" data-node-title="The report" about="/asia/report-6584351">'
                '<h1>The report</h1><div class="article-publish">26 Nov 2026 02:11PM <span>(Updated: 01 Dec 2026 07:25PM)</span></div>'
                '<div class="block-field-blocknodearticlefield-content"><div class="in-article-games"><p>Play the daily word puzzle</p></div>'
                f'<p>{body}</p></div><div class="source--with-label">Source: Financial Times/aj</div>'
                '<p>Subscribe to our newsletter for more headlines.</p></article></html>')
        for display, expected in (("Financial Times/aj", "Financial Times"), ("CNA/fb(mi)", "CNA"),
                                  ("CNA/Reuters", "CNA/Reuters")):
            actual = inspect_article(html.replace("Financial Times/aj", display), url, date(2026, 11, 26))
            self.assertEqual((actual["body"], actual["credited_publisher"]), (body.strip(), expected))
            self.assertEqual(actual["published"], "2026-11-26T14:11:04+08:00")
        with self.assertRaisesRegex(ArticleRejected, "outside_date"):
            inspect_article(html, url, date(2026, 12, 1))
        with self.assertRaisesRegex(ArticleRejected, "conflicting_publication_time"):
            inspect_article(html.replace("T14:11:04", "T15:11:04"), url, date(2026, 11, 26))
        self.assertNotIn("credited_publisher", inspect_article(html, url.replace("6584351", "123"), date(2026, 11, 26)))
        footer = '<p>This story was first published in <a href="https://example.org/news/report">The Financial Times</a>.</p>'
        reprint = html.replace(f"<p>{body}</p>", f"<p>{body}</p>" + footer)
        self.assertEqual(inspect_article(reprint, url, date(2026, 11, 26))["first_published_url"], "https://example.org/news/report")
        for unrelated in (reprint.replace("first published in", "also discusses"), reprint.replace("The Financial Times</a>", "Another publication</a>"),
                          reprint.replace("https://example.org/news/report", "https://example.org/")):
            self.assertNotIn("first_published_url", inspect_article(unrelated, url, date(2026, 11, 26)))

    def test_beijing_portal_checks_visible_credit_title_and_date_against_metadata(self):
        url = "https://www.beijing.gov.cn/ywdt/gzdt/202612/t20261201_12345.html"
        html = ('<html lang="zh-CN"><meta name="ArticleTitle" content="试验平台工作动态">'
                '<meta name="PubDate" content="2026-12-01 11:11"><meta name="ContentSource" content="发布单位">'
                '<div class="header"><h1>试验平台工作动态</h1><div id="othermessage"><span>日期：2026-12-01 11:11</span>'
                '<span>来源：发布单位</span></div></div><div id="mainText"><div class="trs_editor_view"><p>' +
                "研究团队公布了开放试验的对象与研究范围。" * 20 + '</p></div></div><p>推荐站外阅读。</p></html>')
        article = inspect_article(html, url, date(2026, 12, 1))
        self.assertEqual((article["published"], article["credited_publisher"]), ("2026-12-01T11:11:00+08:00", "发布单位"))
        self.assertNotIn("推荐站外阅读", article["body"])
        for altered in [html.replace("来源：发布单位", "来源：另一家媒体"), html.replace("日期：2026-12-01 11:11", "日期：2026-12-01 12:11"),
                        html.replace("<h1>试验平台工作动态", "<h1>其他报道")]:
            with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
                inspect_article(altered, url, date(2026, 12, 1))
        with self.assertRaisesRegex(ArticleRejected, "outside_date"):
            inspect_article(html, url, date(2026, 11, 30))

    def test_sohu_mobile_requires_matching_story_account_and_visible_publication_minute(self):
        url = "https://m.sohu.com/a/12345_678"
        text = "参与测试的团队公开了模拟工作场景的评估结果。" * 12
        html = ('<html lang="zh-cn"><meta itemprop="datePublished" content="2026-11-28 08:25:14">'
                '<div id="article-12345_678"><h1 class="title-info">评估结果</h1><div class="info-box">'
                '<a class="info" href="/media/678"><footer class="info-footer"><div class="time">2026-11-28 08:25</div>'
                '</footer></a></div><article><section id="articleContent"><div class="display-content">'
                f'<p>（来源：机器之心）</p><p>{text}</p></div></section></article></div><aside>其他消息</aside>')
        a = inspect_article(html, url, date(2026, 11, 28))
        self.assertEqual((a["published"], a["credited_publisher"]), ("2026-11-28T08:25:14+08:00", "机器之心"))
        self.assertNotIn("其他消息", a["body"])
        for changed in (html.replace("/media/678", "/media/99"), html.replace('08:25</div>', '10:25</div>'),
                        html.replace("article-12345_678", "article-99999_678")):
            with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
                inspect_article(changed, url, date(2026, 11, 28))

    def test_source_language_uses_article_declaration_and_readable_body(self):
        english = "The publisher describes an artificial intelligence research result in this article. " * 4
        chinese = "研究团队在本文披露了最新的评估流程，并且列举了具体的实验结果。" * 9
        for outer, inner, text, expected in [
            ("en-GB", "", english, "en"), ("en", ' lang="zh-Hant"', chinese, "zh"),
            ("zh", ' lang="en"', english, "en"), ("en", "", chinese, None),
            ("zh", "", english, None), ("ja", "", chinese, None), ("", "", english, None),
        ]:
            with self.subTest(outer=outer, inner=inner, expected=expected):
                html = (f'<html lang="{outer}"><meta property="article:published_time" content="2026-11-30T11:00:00+08:00">'
                        f'<article{inner}><h1>Report</h1><p>{text}</p></article></html>')
                article = inspect_article(html, "https://example.org/report", date(2026, 11, 30))
                self.assertEqual(source_record(article, "primary").get("language"), expected)

    def test_media_byline_takes_priority_over_dates_in_related_headlines(self):
        text = "这段报道介绍了当日的更新和记者的采访。" * 15
        url = "https://www.jiemian.com/article/123.html"
        html = ('<div class="article-view"><div class="article-header"><h1>记者报道</h1></div>'
                '<div class="article-info"><p class="info-s"><span>2026/11/30 18:40</span><span>来源：界面新闻</span></p></div>'
                f'<div class="article-main"><div class="article-content"><p>{text}</p></div></div></div>'
                '<aside>2026/11/29 12:00</aside>')
        a = inspect_article(html, url, date(2026, 11, 30))
        self.assertEqual((a["published"], a["credited_publisher"]), ("2026-11-30T18:40:00+08:00", "界面新闻"))
        self.assertEqual(a["body"], text)
        single_day = inspect_article(html.replace("2026/11/30 18:40", "2026/12/1 9:05"), url, date(2026, 12, 1))
        self.assertEqual(single_day["published"], "2026-12-01T09:05:00+08:00")
        with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
            inspect_article(html.replace("2026/11/30 18:40", ""), url, date(2026, 11, 29))

    def test_locator_favors_a_verifiable_claim_over_introductory_words(self):
        opening = "Today the team is pleased to share the latest news."
        detail = "Two variants ship under the Apache 2.0 license."
        body = opening + "\n" + detail
        excerpt = evidence_excerpt([opening, detail], body, "两款模型采用 Apache 2.0 许可")
        self.assertIn("Apache 2.0", excerpt)
        self.assertIn(excerpt, detail)
        self.assertLessEqual(len(excerpt.split()), 8)
        self.assertEqual(evidence_excerpt([detail], body + "\n" + detail.upper(), "Apache 2.0"), "")

    def test_seed_blog_uses_date_next_to_the_article_in_either_language(self):
        day = date(2026, 11, 30)
        html = ('<main><div class="mw-container"><h1>Seed Audio</h1><section><div class="sticky">'
                '<div><p>日期</p><p>2026-11-30</p></div></div><div class="markdown-body"><p>'
                + "本文介绍新模型与适用平台。" * 22 + '</p></div></section><p>其他动态</p></div></main>')
        for lang, label in (("zh", "日期"), ("en", "Date")):
            url = f"https://seed.bytedance.com/{lang}/blog/seed-audio"
            page = html.replace("日期", label)
            result = inspect_article(page, url, day)
            self.assertEqual((result["published"], result["title"]), ("2026-11-30", "Seed Audio"))
            self.assertNotIn("其他动态", result["body"])
            with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
                inspect_article(page.replace(label, "Updated"), url, day)
            with self.assertRaisesRegex(ArticleRejected, "outside_date"):
                inspect_article(page, url, date(2026, 12, 1))

    def test_reader_comments_and_biographies_are_not_coverage_or_references(self):
        html = ('<meta property="article:published_time" content="2026-11-19T05:34:27+08:00"><h1>模型报道</h1>'
                '<main><div class="post-content"><p>' + "已刊发的报道正文" * 35 + '</p>'
                '<div class="top-comment"><p>读者个人试用感想 <a href="https://example.org/comment">读者推荐</a></p></div>'
                '<blockquote><p>发布方在文章中接受采访并说明了适用范围。</p></blockquote></div>'
                '<div class="author-bio"><p>作者个人简介以及联系方式。</p></div></main>')
        article = inspect_article(html, "https://9to5google.com/2026/11/18/release/", date(2026, 11, 19))
        self.assertIn("接受采访", article["body"])
        self.assertNotIn("个人", article["body"])
        self.assertEqual(article["references"], [])

    def test_editorial_lists_keep_picker_options_without_shopping_links(self):
        html = ('<meta property="article:published_time" content="2026-11-19T05:34:27+08:00"><h1>Picker update</h1>'
                '<main><div class="post-content"><p>' + "The new picker is available to subscribers. " * 5 + '</p>'
                '<ul class="wp-block-list"><li>Deeper analysis uses <a href="https://example.org/model">Neon</a>'
                '</li></ul><h4 class="wp-block-heading">Worth checking out on Amazon</h4>'
                '<ul class="wp-block-list"><li><a href="https://amazon.com/shop">Shopping</a></li></ul>'
                '<div class="ad-disclaimer-container"><p>We use income earning affiliate links.</p></div></div></main>')
        article = inspect_article(html, "https://9to5google.com/update/", date(2026, 11, 19))
        self.assertIn("Deeper analysis uses Neon", article["body"])
        self.assertNotIn("affiliate", article["body"])
        self.assertEqual(article["references"], ["https://example.org/model"])

    def test_decoder_reads_editorial_body_and_its_declared_source(self):
        html = ('<meta property="article:published_time" content="2026-11-19T03:26:25+08:00"><article><h1>Genie</h1>'
                '<div class="entry-content"><div class="content-wrapper"><p>' + "The previous model supports longer sessions. " * 5 +
                '</p></div><p>Sign in to read additional subscriber material.</p></div>'
                '<span>Source: <a class="button" href="https://blog.google/original/">Google</a></span>'
                '<span><a class="button" href="https://example.org/signup">Subscribe</a></span></article>')
        article = inspect_article(html, "https://the-decoder.com/genie/", date(2026, 11, 19))
        self.assertIn("previous model", article["body"])
        self.assertNotIn("Sign in", article["body"])
        self.assertEqual(article["references"], ["https://blog.google/original/"])
        self.assertNotIn("first_published_url", article)

    def test_short_unique_evidence_and_text_fragment_encoding(self):
        repeated = "The same introductory sentence."
        unique = "Shipping now for Alpha-Beta, Gamma & Delta users across three new regions."
        body = repeated + "\n" + repeated.upper() + "\n" + unique
        excerpt = evidence_excerpt([repeated, unique], body)
        self.assertEqual(excerpt, "Shipping now for Alpha-Beta, Gamma & Delta users")

        self.assertEqual(passage_url("https://example.org/post#release", excerpt),
                         "https://example.org/post#release:~:text=Shipping%20now%20for%20Alpha%2DBeta%2C%20Gamma%20%26%20Delta%20users")
        self.assertEqual(evidence_excerpt([repeated], body), "")
        chinese = "该服务目前已向所有订阅用户开放"
        self.assertEqual(evidence_excerpt(["团队表示，" + chinese + "。"], chinese), chinese)
        self.assertEqual(passage_url("javascript:alert(1)", chinese), "")

    def test_english_excerpt_keeps_the_number_and_unit_together(self):
        sentence = ("That isn’t a flaw in ExampleModel, which reads 64 tokens by design, "
                    "but it affects longer queries.")
        quote = evidence_excerpt([sentence], sentence, "ExampleModel 的 64 词元限制", keep_sentence=True)
        self.assertEqual(quote, "ExampleModel, which reads 64 tokens by design")

    def test_article_title_matches_visible_heading_and_publisher_metadata(self):
        stamp = '<meta property="article:published_time" content="2026-11-19T10:00:00+08:00">'
        text = '<p>' + "真实原文内容" * 45 + '</p>'
        cases = [
            ('<title>法案名称 | 出版物编号</title><h1>法案名称</h1><article><h1>AGENCY:</h1>' + text + '</article>', '法案名称'),
            ('<meta property="og:title" content="新闻标题 - 编辑部"><h1>Media</h1><main><h1>新闻标题</h1>' + text + '</main>', '新闻标题'),
            ('<meta property="og:title" content="推荐文章"><h1>栏目</h1><article><h1>实际标题</h1>' + text + '</article>', '实际标题'),
        ]
        for content, expected in cases:
            source = inspect_article(stamp + content, "https://example.org/a", date(2026, 11, 19))
            self.assertEqual(source["title"], expected)

    def test_hk_press_release_uses_issuing_line_and_article_body(self):
        url = "https://www.info.gov.hk/gia/general/202611/30/P2026113000262.htm"
        self.assertEqual(clean_url(url.replace(".htm", "p.htm")), url)
        body = '<span id="pressrelease">' + "已核实的会议正文" * 35 + '<br/><a href="/previous">上期材料</a>'
        prefix = '<meta name="date" content="2013-03-01T19:32:03+08:00"><span id="PRHeadlineSpan">致辞</span>'
        for stamp in ("Ends/Monday, November 30, 2026<br/>Issued at HKT 11:30",
                      "2026年11月30日（星期一）<br/>香港時間11時30分"):
            html = prefix + body + '<div class="mB15 f15">' + stamp + '</div><div>相关稿件</div></span>'
            article = inspect_article(html, url, date(2026, 11, 30))
            self.assertEqual(article["published"], "2026-11-30T11:30:00+08:00")
            self.assertNotIn("相关稿件", article["body"])
            self.assertEqual(article["publisher_citations"], ["https://www.info.gov.hk/previous"])
            with self.assertRaisesRegex(ArticleRejected, "outside_date"):
                inspect_article(html, url, date(2026, 12, 1))
        with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
            inspect_article(prefix + body + "</span>", url, date(2026, 11, 30))

    def test_followup_budget_is_shared_across_articles(self):
        articles = [{"references": ["x", "b", "c", "d"]}, {"references": ["q", "b"]},
                    {"references": ["y", "z"]}]
        self.assertEqual(reference_candidates(articles, {"x"}, 4), ["q", "y", "b", "z"])

    def test_article_container_excludes_footer_sources(self):
        html = ('<meta property="article:published_time" content="2026-11-19T02:00:00+08:00">'
                '<body><h1>公告</h1><div id="artibody"><p>' + "发布正文" * 50 +
                '<a href="/prior">前一期进展</a><a href="#notes">本页注释</a>'
                '<a href="https://example.net/release">原始发布</a></p></div>'
                '<div class="footer-wrap"><p><a href="https://other.test/signup">注册</a></p></div></body>')
        article = inspect_article(html, "https://example.org/article", date(2026, 11, 19))
        self.assertEqual(article["references"], ["https://example.net/release"])
        self.assertEqual(article["publisher_citations"], ["https://example.org/prior"])
        self.assertEqual(reference_candidates([article], set()), ["https://example.net/release"])
        self.assertNotIn("注册", article["body"])

    def test_article_body_can_mark_its_paragraphs_with_classes(self):
        html = ('<meta property="article:published_time" content="2026-11-30T11:20:48+08:00">'
                '<h1>峰会报道</h1><div itemprop="articleBody"><div class="paragraph">' + "会场报道" * 60 +
                '<a href="https://example.org/notes">发布记录</a></div></div>'
                '<p>无关推荐</p><div class="paragraph">栏目导航</div>')
        article = inspect_article(html, "https://example.net/press", date(2026, 11, 30))
        self.assertIn("会场报道", article["body"])
        self.assertNotIn("推荐", article["body"])
        self.assertNotIn("栏目导航", article["body"])
        self.assertEqual(article["references"], ["https://example.org/notes"])

    def test_campus_and_hainan_reports_require_the_article_byline(self):
        day = date(2026, 11, 27)
        body = "<p>" + "评测基准由研究团队整理发布。" * 26 + "</p>"
        url = "https://ses.ustc.edu.cn/2026/1129/c1694a761055/page.htm"
        campus = ('<div class="single"><h1 class="single_title">评测基准</h1>'
                  '<div class="metas">发布时间：2026-11-27</div><div class="wp_articlecontent">' + body + '</div></div>')
        material = inspect_article(campus + "<p>无关新闻</p>", url, day)
        self.assertEqual(material["published"], "2026-11-27")
        self.assertNotIn("无关新闻", material["body"])
        with self.assertRaisesRegex(ArticleRejected, "outside_date"):
            inspect_article(campus, url, date(2026, 11, 29))
        for invalid in (campus.replace("发布时间", "修改时间"), campus.replace("2026-11-27", "2026-11-40")):
            with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
                inspect_article(invalid, url, day)
        with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
            inspect_article(campus, url.replace("ses.ustc.edu.cn", "example.com"), day)
        paper = ('<div id="title"><h1>现场报道</h1></div><div class="page-info">'
                 '<span id="time">2026-11-27 21:22:25</span><span id="source">海南日报客户端</span></div>'
                 '<div id="content" class="page-content">' + body + '</div>')
        report = inspect_article(paper, "https://res.hndaily.cn/file/news/20261127/cid_102_702739.html", day)
        self.assertEqual((report["credited_publisher"], report["published"]), ("海南日报客户端", "2026-11-27T21:22:25+08:00"))

    def test_chinese_agency_byline_uses_publication_time_and_scoped_body(self):
        text = "<p>" + "政策公告正文" * 50 + "</p>"
        samr = ('<meta name="MakeTime" content="2026-12-02 01:00"><li class="Three_xilan_03">公告</li>'
                '<li class="Three_xilan_04">发布时间：2026-12-01 00:05 信息来源：市场监管总局</li>'
                '<div id="zoom">' + text + '</div>')
        cac = ('<div class="main-title"><h1 class="title">通知</h1><span id="pubtime">2026年12月01日 00:05</span></div>'
               '<div class="main-content"><div id="BodyLabel">' + text + '</div></div>')
        day = date(2026, 12, 1)
        for html, url, label in ((samr, "https://www.samr.gov.cn/xw/sj/art/2026/art_" + "a" * 32 + ".html", "公告"),
                                 (cac, "https://www.cac.gov.cn/2026-12/01/c_112233.htm", "通知")):
            material = inspect_article(html + "<p>无关栏目</p>", url, day)
            self.assertEqual(material["published"], "2026-12-01T00:05:00+08:00")
            self.assertEqual(material["title"], label)
            self.assertNotIn("无关栏目", material["body"])
            with self.assertRaisesRegex(ArticleRejected, "outside_date"):
                inspect_article(html, url, date(2026, 11, 30))
            with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
                inspect_article(html, url.rsplit("/", 1)[0] + "/index.html", day)
            with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
                inspect_article(html.replace("00:05", "25:99"), url, day)

    def test_xinhua_wire_and_client_use_dated_bylines_and_keep_the_credited_newsroom(self):
        from ai_brief.brief import distinct_articles
        day = date(2026, 11, 27)
        body = "<p>" + "署名记者在会议现场采访。" * 25 + "</p>"
        wire = ('<div class="mheader"><div class="info">2026-11-27 17:55:47 <span>来源：新华社</span></div></div>'
                '<div class="head-line"><h1><span class="title">会议发布消息</span></h1></div>'
                '<span id="detailContent">' + body + '</span>')
        path = "/tech/20261127/" + "a" * 32 + "/c.html"
        records = [inspect_article(wire, "https://" + host + path, day)
                   for host in ("www.news.cn", "www2.xinhuanet.com", "www3.xinhuanet.com")]
        self.assertEqual(records[0]["credited_publisher"], "新华社")
        unique, mirrors = distinct_articles(records)
        self.assertEqual(unique, records[:1])
        self.assertEqual(mirrors[records[0]["url"]], [r["url"] for r in records[1:]])
        with self.assertRaisesRegex(ArticleRejected, "outside_date"):
            inspect_article(wire, records[0]["url"], date(2026, 11, 28))
        with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
            inspect_article(wire, "https://www.news.cn/tech/", day)
        app = ('<div class="article_auth"><span class="name_nolink">人民日报</span> 2026-11-27 07:54:02</div>'
               '<div class="article_title">经济观察</div><div id="detail-content">' + body + '</div>')
        source = inspect_article(app, "https://app.xinhuanet.com/news/article.html?articleId=20261127" + "b"*32, day)
        self.assertEqual(source["credited_publisher"], "人民日报")
        self.assertEqual(source["published"], "2026-11-27T07:54:02+08:00")

    def test_36kr_payload_belongs_to_current_article(self):
        data = {"articleDetailData": {"itemId": 1234, "publishTime": 1796055916452,
                "widgetTitle": "带原始发布时间的发布稿", "widgetContent": "<p>" + "正文内容" * 60 + "</p>"}}
        html = "<script>window.initialState=" + json.dumps(data) + ";</script>"
        day = date(2026, 12, 1)
        article = inspect_article(html, "https://eu.36kr.com/zh/p/1234", day)
        self.assertEqual(article["title"], data["articleDetailData"]["widgetTitle"])
        self.assertEqual(article["published"], "2026-12-01T00:25:16.452000+08:00")
        with self.assertRaisesRegex(ArticleRejected, "outside_date"):
            inspect_article(html, "https://eu.36kr.com/zh/p/1234", date(2026, 11, 30))
        for url in ("https://example.org/p/1234", "https://eu.36kr.com/zh/p/5678"):
            with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
                inspect_article(html, url, day)

    def test_date_body_and_article_exclusions_are_distinguishable(self):
        day = date(2026, 11, 19)
        article = '<article><h1>Genie 4</h1><p>' + "公开报道的正文" * 55 + '</p></article>'
        stamp = '<meta property="article:published_time" content="{}">'
        for html, reason in [
            (article, "missing_publication_time"),
            (stamp.format("2026-11-19T16:00:00Z") + article, "outside_date"),
            (stamp.format("2026-11-18T18:00:00Z") + "<article>片段</article>", "missing_body")
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ArticleRejected, reason):
                inspect_article(html, "https://example.org/story", day)
        accepted = inspect_article(stamp.format("2026-11-18T18:00:00Z") + article,
                                   "https://example.org/story", day)
        self.assertEqual(accepted["published"], "2026-11-19T02:00:00+08:00")

    def test_byline_unix_time_does_not_pick_up_recommended_stories(self):
        stamp = '<span data-article-publish-time="1796035247"></span>'
        body = '<article><h1>发布</h1><p>' + "报道正文" * 60 + '</p></article>'
        url, day = "https://www.jiemian.com/article/123.html", date(2026, 11, 30)
        html = '<div class="article-info">' + stamp + '</div>' + body
        self.assertEqual(inspect_article(html, url, day)["published"], "2026-11-30T18:40:47+08:00")
        with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
            inspect_article('<aside>' + stamp + '</aside>' + body, url, day)

    def test_seed_release_date_must_match_article_and_language(self):
        data = {"ArticleMeta": {"PublishDate": 1795968000000, "UpdateTime": 1796055916452},
                "ArticleSubContentZh": {"Title": "模型发布", "TitleKey": "模型-发布"},
                "ArticleSubContentEn": {"Title": "Model release", "TitleKey": "model-release"}}
        state = {"loaderData": {"(locale$)/blog/(id)/page": {"data": {"article": {"SubArticle": data}}}}}
        html = ('<script>window._ROUTER_DATA = ' + json.dumps(state) + ';</script>' +
                '<h1>模型发布</h1><div class="markdown-body"><p>' + "发布正文" * 65 + '</p></div>')
        url, day = "https://seed.bytedance.com/zh/blog/model-release", date(2026, 11, 30)
        self.assertEqual(inspect_article(html, url, day)["published"], "2026-11-30")
        for other in (url + "-other", url.replace("/zh/", "/en/")):
            with self.assertRaisesRegex(ArticleRejected, "missing_publication_time"):
                inspect_article(html, other, day)
