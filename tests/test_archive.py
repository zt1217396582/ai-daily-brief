import json
import unittest
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bs4 import BeautifulSoup
from PIL import Image

from ai_brief.archive import anchor, index_editions, review_changes, review_time
from ai_brief.brief import previous_coverage, save
from ai_brief.covers import typeface
from ai_brief.feed import PUBLIC_ROOT
from ai_brief.render import render


def record(url, title, references=()):
    return {"title": title, "source": {"url": url}, "summary": title, "references": list(references)}


class ArchiveTests(unittest.TestCase):
    def test_story_typesetting_preserves_text_and_escapes_untrusted_content(self):
        day = "2026-11-20"
        text = '个人实测：约 70 分钟后 <b>未命中率</b> 升至约70%。'
        story = {**record("https://example.org/report", text), "sources": [], "count": 1, "impact": "影响"}
        with TemporaryDirectory() as temp:
            root = Path(temp)
            save(root / "editions" / f"{day}.json", dict(date=day, updated=day+"T01:00:00Z", stories=[story]))
            render(root, root / "site")
            page = BeautifulSoup((root / "site/index.html").read_text(encoding="utf-8"), "html.parser")
            title = page.select_one(".headline-link")
            self.assertIsNone(title.select_one("b"))
            self.assertEqual(title.get_text(), text)
            self.assertEqual([part.text for part in title.select(".measure")], ["约 70 分钟", "约70%"])

    def test_chronological_review_comparison_uses_real_instants_and_document_urls(self):
        original = {"date": "2026-11-22", "text": "这一版的说明",
                    "sources": [{"url": "https://example.org/a", "title": "公告", "kind": "primary"}]}
        earlier = {**original, "updated": "2026-11-21T18:00:00Z"}
        later = {**earlier, "updated": "2026-11-22T03:00:00+08:00", "impact": "测试用户可以申请",
                 "sources": [{"url": "https://example.org/a?utm_source=example", "title": "公告", "kind": "primary",
                              "language": "zh"},
                             {"url": "https://example.org/b#release", "title": "发布说明", "kind": "primary"}],
                 "related_dates": [{"date": "2026-11-21", "label": "技术文档", "url": "https://example.org/b#release"}]}
        self.assertEqual(sorted([later, original, earlier], key=review_time), [original, earlier, later])
        changes = review_changes(earlier, later)
        self.assertEqual(changes["fields"], [("核对后的影响", "", "测试用户可以申请")])
        self.assertEqual(changes["materials"], [("新增", later["sources"][1])])
        self.assertEqual(changes["dates"], [("新增", later["related_dates"][0])])
        self.assertEqual(review_changes(later, earlier)["materials"], [("移出", later["sources"][1])])

    def test_timeline_shares_common_background_without_linking_sibling_stories_as_successors(self):
        root = "https://example.org/policy"
        later = ["https://example.org/supply", "https://example.org/research"]
        days = [("2026-11-18", [root]), ("2026-11-25", [*later, "https://example.org/unrelated"])]
        editions = [{"date": day, "stories": [record(url, url.rsplit("/", 1)[1]) for url in urls]} for day, urls in days]
        notes = {url: {"edition_date": "2026-11-25", "previous": root, "previous_date": "2026-11-18",
                       "previous_reason": "报道说明了与该政策的关系。"} for url in later}
        with patch("ai_brief.archive.ARCHIVE_NOTES", notes):
            rows = index_editions(editions)
        self.assertEqual(sorted(row["timeline_size"] for row in rows if row.get("tracked")), [3, 3, 3])
        first = editions[0]["stories"][0]
        self.assertEqual(len(first["followups"]), 2)
        for branch in editions[1]["stories"][:2]:
            self.assertEqual([row["original"] for row in branch["previous"]], [root])
            self.assertEqual(branch["followups"], [])
            self.assertIs(branch["timeline"], first["timeline"])
            self.assertTrue(branch["previous"][0]["reason"])
        self.assertNotIn("timeline", editions[1]["stories"][-1])

    def test_clarified_headlines_preserve_original_search_and_topic_links(self):
        day, url = "2026-11-27", "https://example.org/model-release"
        old_title, new_title = "某团队开放示例模型权重", "示例产品的试用范围更新"
        note = {"date": "2026-11-29", "clarifies_original": True, "headline": new_title,
                "text": "已核对开放范围", "sources": []}
        story = record(url, old_title)
        data = [{"date": day, "stories": [story]}]
        with patch("ai_brief.archive.ARCHIVE_NOTES", {url: {"edition_date": day, "correction": note}}):
            for _ in range(2):
                row = index_editions(data)[0]
                self.assertEqual((row["title"], row["original_title"], row["topic"]), (new_title, old_title, "open"))
                self.assertEqual(row["href"], f"issues/{day}/#{anchor(url)}")

    def test_reused_publisher_urls_keep_manual_clarifications_and_verified_predecessors_on_their_issue(self):
        old, current = "https://example.org/old-releases", "https://example.org/new-releases"
        notes = {current: {"edition_date": "2026-11-27", "previous": old, "previous_date": "2026-11-20",
                           "correction": {"date": "2026-11-28", "text": "范围补充", "sources": []}}}
        days = {day: record(url, title) for day, url, title in (
            ("2026-11-20", old, "项目首发"), ("2026-11-25", old, "其他更新"),
            ("2026-11-27", current, "项目落地"), ("2026-11-29", current, "本周另一项目"))}
        with patch("ai_brief.archive.ARCHIVE_NOTES", notes):
            index_editions([{"date": day, "stories": [story]} for day, story in days.items()])
        self.assertEqual(days["2026-11-27"]["previous"][0]["date"], "2026-11-20")
        self.assertEqual(days["2026-11-25"]["followups"], [])
        self.assertEqual(days["2026-11-29"]["previous"], [])
        self.assertIsNone(days["2026-11-29"]["correction"])
        self.assertEqual(days["2026-11-27"]["correction"]["text"], "范围补充")

    def test_reviewed_materials_are_dated_and_separate_from_publication_counts(self):
        url = "https://commandline.microsoft.com/microsoft-decision-model-ga/"
        original = {**record(url, "微软公告"), "count": 1}
        later = {**record(url, "另一进展"), "count": 1}
        rows = index_editions([{"date": "2026-11-18", "stories": [original]}, {"date": "2026-11-26", "stories": [later]}])
        self.assertNotIn("materials", rows[0])
        self.assertNotIn("reviewed_publishers", rows[0])
        self.assertEqual(rows[1]["reviewed_publishers"], "Microsoft")
        self.assertEqual(rows[1]["materials"]["primary"]["href"], url)
        self.assertFalse(rows[1]["materials"]["primary"]["added"])
        self.assertEqual(original["source"]["review"]["publisher"], "Microsoft")
        self.assertNotIn("kind", original["source"])
        original["source"]["kind"] = "unknown"
        reread = index_editions([{"date": "2026-11-18", "stories": [original]}])[0]
        self.assertIn("primary", reread["materials"])
        self.assertEqual(original["source"]["kind"], "unknown")
        self.assertEqual(original["count"], 1)

    def test_home_history_preserves_each_issue_and_dated_bookmark_for_a_reused_url(self):
        days = ["2027-01-02", "2027-01-01", "2026-12-31", "2026-12-30", "2026-12-29",
                "2026-12-28", "2026-12-27", "2026-12-26", "2026-12-25"]
        url = "https://example.org/changelog"
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for day in days:
                stories = [] if day == "2026-12-30" else [
                    {**record(url, day + " 更新"), "sources": [], "count": 1, "impact": "影响"}]
                save(root / "editions" / f"{day}.json", dict(date=day, updated=day + "T18:00:00Z", stories=stories))
            site = root / "site"
            render(root, site)
            page = BeautifulSoup((site / "index.html").read_bytes(), "html.parser", from_encoding="utf-8")
            self.assertEqual(page.select_one("#latest")["data-update-day"], "2027-01-03")
            self.assertEqual([t["datetime"] for t in page.select(".day-divider time")], days[1:8])
            self.assertIn("2026 年", page.select_one("#day-2026-12-31 time").get_text())
            self.assertIn("没有入选资讯", page.select_one("#day-2026-12-30").get_text())
            ids = [item["id"] for item in page.select("[id]")]
            self.assertEqual(len(ids), len(set(ids)))
            for article in page.select(".past-story"):
                day = article["data-day"]
                self.assertEqual(article.select_one(".summary").text, day + " 更新")
                self.assertEqual(article.select_one(".headline-link")["href"], f"./issues/{day}/{anchor(url)}/")
                self.assertEqual(article.select_one(".item-link")["data-edition-link"], f"./issues/{day}/#{anchor(url)}")
                self.assertEqual(article.select_one(".past-source")["href"], url)
            self.assertEqual(len(page.select(".past-story")), 6)
            self.assertIsNotNone(page.select_one('.feed-end a[href="./issues/2026-12-25/"]'))
            single = (site / "issues" / days[0] / "index.html").read_text(encoding="utf8")
            self.assertNotIn('class="past-day"', single)

    def test_month_directory_preserves_every_title_and_navigation_across_year_and_empty_issues(self):
        posts = [("2028-02-29", ["甲 < 乙", "第二条"]), ("2028-02-28", []), ("2027-12-31", ["旧刊"])]
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for day, titles in posts:
                stories = [{**record(f"https://example.org/{day}/{i}", title), "sources": [], "count": 1,
                            "impact": "影响"} for i, title in enumerate(titles)]
                save(root / "editions" / f"{day}.json", dict(date=day, updated=day + "T05:00:00+08:00", stories=stories))
            site = root / "site"
            render(root, site)
            def page(path):
                return BeautifulSoup((site / path).read_bytes(), "html.parser", from_encoding="utf-8")
            self.assertIsNotNone(page("archive.html").select_one('a[href="archive/2028-02/"]'))
            latest = page("archive/2028-02/index.html")
            self.assertIsNotNone(latest.select_one('a[href="../2027-12/"]'))
            self.assertIsNotNone(page("archive/2027-12/index.html").select_one('a[href="../2028-02/"]'))
            self.assertIsNotNone(latest.select_one('a[href$="end=2028-02-29"]'))
            self.assertEqual({a["href"] for a in latest.select(".month-grid a")}, {"#day-2028-02-29", "#day-2028-02-28"})
            self.assertIsNotNone(latest.select_one('.empty-day[href="#day-2028-02-28"]'))
            self.assertIn("本期无入选资讯", latest.select_one("#day-2028-02-28").get_text())
            links = latest.select(".month-day li a")
            self.assertEqual([a.get_text() for a in links], posts[0][1])
            for link in links:
                self.assertTrue((site / "archive/2028-02" / link["href"] / "index.html").is_file())

    def test_date_directory_opens_the_source_when_evidence_belongs_to_a_month_without_issues(self):
        url, day = "https://example.org/a", "2028-02-29"
        story = {**record(url, "产品更新"), "sources": [], "count": 1, "impact": "影响"}
        note = {"date": "2028-03-02", "text": "已核对日期", "sources": [],
                "related_dates": [{"date": day, "label": "本刊收录", "edition": True},
                                  {"date": "2028-03-01", "label": "公司发布说明", "url": url + "#notice"}]}
        with TemporaryDirectory() as temp, patch("ai_brief.archive.ARCHIVE_NOTES", {url: {"edition_date": day, "correction": note}}):
            root = Path(temp)
            save(root / "editions" / (day + ".json"), {"date": day, "updated": day + "T05:00:00+08:00", "stories": [story]})
            site = root / "site"
            render(root, site)
            self.assertFalse((site / "archive/2028-03/index.html").exists())
            self.assertFalse((site / "archive/2028-02/dates/index.html").exists())
            html = BeautifulSoup((site / "archive/2028-03/dates/index.html").read_bytes(), "html.parser", from_encoding="utf-8")
            item, = html.select(".dated-material")
            self.assertEqual(item.select_one("h3").get_text(), "公司发布说明")
            self.assertEqual(item.select_one(".date-source")["href"], url + "#notice")
            self.assertEqual(item.select_one("p a")["href"], f"../../../issues/{day}/{anchor(url)}/#event-2028-03-01")
            self.assertIsNotNone(html.select_one('a[href="../../../archive/2028-02/"]'))

    def test_search_index_resolves_to_pages_with_a_legacy_anchor_and_unique_preview(self):
        day = "2026-11-30"
        stories = [{**record("https://example.org/" + slug, title), "sources": [], "count": 1, "impact": "影响"}
                   for slug, title in [("alpha", "甲方发布模型"), ("beta", "乙方发布模型")]]
        with TemporaryDirectory() as temp:
            root = Path(temp)
            save(root / "editions" / f"{day}.json", {"date": day, "updated": day + "T12:00:00+08:00", "stories": stories})
            site = root / "dist"
            render(root, site)
            edition_dir = site / "issues" / day
            online = BeautifulSoup((edition_dir / "index.html").read_bytes(), "html.parser")
            home = BeautifulSoup((site / "index.html").read_bytes(), "html.parser")
            self.assertEqual(home.select_one('[rel="canonical"]')["href"], PUBLIC_ROOT)
            self.assertEqual(online.select_one('[rel="canonical"]')["href"], f"{PUBLIC_ROOT}issues/{day}/")
            self.assertEqual(home.select_one('[property="og:image"]')["content"], online.select_one('[property="og:image"]')["content"])
            self.assertIn(stories[0]["title"], home.select_one('[property="og:title"]')["content"])
            download = online.select_one("a[download]")
            portable = BeautifulSoup((edition_dir / download["href"]).read_bytes(), "html.parser")
            self.assertTrue(portable.head.style.string.strip())
            self.assertFalse(portable.select("script,link[rel=stylesheet],img[src]"))
            self.assertEqual([h.get_text(strip=True) for h in portable.select(".story h2")],
                             [s["title"] for s in stories])
            for story in stories:
                self.assertIsNotNone(portable.find("a", href=story["source"]["url"]))
            archive = BeautifulSoup((site / "archive.html").read_bytes(), "html.parser")
            self.assertIsNone(archive.select_one("#story-index"))
            index = archive.select_one("form")["data-index"].split("?")[0]
            rows = json.loads((site / index).read_bytes())
            saved = BeautifulSoup((site / "saved/index.html").read_bytes(), "html.parser")
            self.assertEqual([(item["data-key"], item.a["href"]) for item in saved.select('li[data-value="saved"]')],
                             [("../" + row["href"], "../" + row["story_href"]) for row in rows])
            self.assertEqual([row["title"] for row in rows], [s["title"] for s in stories])
            for row in rows:
                path, fragment = row["href"].split("#")
                edition = site / path
                article = BeautifulSoup((edition / "index.html").read_bytes(), "html.parser").find(id=fragment).parent
                link = article.select_one(".item-link")
                self.assertTrue(link["data-edition-link"].endswith(row["href"]))
                single = BeautifulSoup((edition / link["href"] / "index.html").read_bytes(), "html.parser")
                self.assertEqual(single.h1.get_text(), row["title"])
                self.assertEqual(single.select_one('[property="og:title"]')["content"], row["title"])
                self.assertTrue(single.select_one('[rel="canonical"]')["href"].endswith(path + fragment + "/"))
                cover = single.select_one('[property="og:image"]')["content"].removeprefix(PUBLIC_ROOT).split("?")[0]
                with Image.open(site / cover) as image:
                    self.assertEqual(image.size, (1200, 630))
                    if typeface():
                        self.assertEqual(image.info["Title"], row["title"])
                    else:
                        self.assertEqual(cover, "share-cover.png")

    def test_dated_topic_links_survive_new_months_and_repeated_source_urls(self):
        url = "https://example.org/bulletin"
        days = ("2026-11-02", "2026-11-03", "2026-12-15", "2027-01-02")
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for day in days:
                story = {**record(url, "监管公告"), "impact": "影响", "count": 1, "sources": []}
                stories = [] if day == "2026-12-15" else [story]
                if day == "2026-11-02":
                    stories.append({**story, **record("https://example.org/benchmark", "评测结果发布")})
                save(root / "editions" / f"{day}.json", {"date": day, "updated": day + "T23:00:00+08:00",
                     "stories": stories})
            site = root / "dist"
            render(root, site)
            november = site / "topics/policy/2026-11"
            month = BeautifulSoup((november / "index.html").read_bytes(), "html.parser")
            research_link = month.select_one('[aria-label="同月其他主题"] a[href*="/research/"]')["href"]
            self.assertEqual((november / research_link).resolve(), site / "topics/research/2026-11")
            latest = BeautifulSoup((site / "topics/research/index.html").read_bytes(), "html.parser")
            self.assertIn("上次收录", latest.get_text())
            self.assertEqual(latest.select_one(".empty + p time")["datetime"], "2026-11-02")
            self.assertEqual(month.select_one('[rel="next"]')["href"], "../2027-01/")
            self.assertFalse((site / "topics/policy/2026-12").exists())
            self.assertEqual(len({li["id"] for li in month.select(".topic-timeline li")}), 2)
            for day in days[:2]:
                dated = site / "issues" / day
                article = BeautifulSoup((dated / "index.html").read_bytes(), "html.parser")
                path, fragment = article.select_one(".topic-link")["href"].split("#")
                self.assertEqual((dated / path).resolve(), november)
                self.assertEqual(month.find(id=fragment).time["datetime"], day)

    def test_verified_source_time_is_scoped_to_the_original_edition(self):
        url = "https://commandline.microsoft.com/microsoft-decision-model-ga/"
        original, other = record(url, "Microsoft Decision"), record(url, "另一项进展")
        index_editions([{"date": "2026-11-18", "stories": [original]}, {"date": "2026-11-26", "stories": [other]}])
        self.assertEqual(original["source"]["published"], "2026-11-18T02:10:02+08:00")
        self.assertNotIn("published", other["source"])

    def test_selection_sees_recent_matching_products_only(self):
        with TemporaryDirectory() as temp:
            editions = Path(temp)
            day = date(2026, 11, 26)
            same = record("https://example.org/robot", "公司发布 RoboRSI-27B")
            unrelated = record("https://example.org/app", "公司推出地图应用")
            save(editions / "2026-11-25.json", {"stories": [same, unrelated]})
            save(editions / "2026-11-15.json", {"stories": [same]})
            article = {"title": "每日简讯", "body": "公司介绍 RoboRSI-27B", "url": "https://example.org/news"}
            earlier = previous_coverage(day, editions, [article])
            self.assertEqual([(r["date"], r["title"]) for r in earlier], [("2026-11-25", same["title"])])

    def test_link_survives_reordering(self):
        records = [record("https://example.org/a", "甲"), record("https://example.org/b", "乙")]
        def links(rows):
            return {r["original"]: r["href"] for r in index_editions([{"date": "2026-11-18", "stories": rows}])}
        self.assertEqual(links(deepcopy(records)), links(deepcopy(records[::-1])))

    def test_dedup_uses_the_checked_story_and_prioritizes_a_direct_reference_over_version_matches(self):
        source = "https://example.org/product"
        prior = {"date": "2026-12-01", "headline": "天帧项目进入试点", "text": "11 月 18 日仅开放试点",
                 "event_date": "2026-11-18", "clarifies_original": True}
        notes = {source: {"edition_date": "2026-11-18", "product_names": ["天帧"], "prior_revisions": [prior],
                          "correction": {"date": "2026-12-02", "text": "补充采访", "sources": []}}}
        with TemporaryDirectory() as temp, patch("ai_brief.archive.ARCHIVE_NOTES", notes):
            root = Path(temp)
            for day in range(18, 25):
                stamp = f"2026-11-{day}"
                url = source if day == 18 else f"https://example.org/model/{day}"
                save(root / (stamp + ".json"), {"date": stamp, "stories": [record(url, "原刊写为全部开放" if day == 18 else "Beta12 更新")]})
            article = {"title": "Beta12 更新", "body": "整理资料", "url": "https://example.org/new", "references": [source]}
            target = date(2026, 11, 25)
            matches = previous_coverage(target, root, iter([article]))
            self.assertEqual(len(matches), 6)
            self.assertEqual(matches[0], {"date": "2026-11-18", "title": prior["headline"], "summary": prior["text"],
                                         "event_date": prior["event_date"], "checked_on": prior["date"]})
            word = previous_coverage(target, root, [{**article, "title": "天帧用户试读", "references": []}])
            self.assertEqual(word, matches[:1])
            unrelated = previous_coverage(target, root, [{**article, "title": "山东上线另一项服务", "references": []}])
            self.assertEqual(unrelated, [])

    def test_comparison_excludes_later_testing_added_to_an_older_edition(self):
        first = "https://example.org/inkling"
        launch = {"date": "2026-11-20", "label": "团队发布权重", "url": first}
        test = {"date": "2026-11-24", "label": "实验室实测量化版", "url": "https://lab.example/test"}
        earlier = {"date": "2026-12-01", "clarifies_original": True, "text": "当日开放权重",
                   "related_dates": [launch]}
        later = {"date": "2026-12-02", "clarifies_original": True, "text": "已实测量化版",
                 "related_dates": [launch, test]}
        notes = {first: {"edition_date": "2026-11-21", "prior_revisions": [earlier], "correction": later}}
        with TemporaryDirectory() as tmp, patch("ai_brief.archive.ARCHIVE_NOTES", notes):
            folder = Path(tmp)
            save(folder / "2026-11-21.json", {"stories": [record(first, "Inkling 2 Mini")]})
            source = {"url": test["url"], "title": "实测", "body": "正文", "references": [first]}
            row, = previous_coverage(date(2026, 11, 24), folder, [source])
            self.assertEqual(row["summary"], earlier["text"])
            self.assertEqual(row["earlier_materials"], [{"date": launch["date"], "label": launch["label"]}])
            following, = previous_coverage(date(2026, 11, 25), folder, [source])
            self.assertEqual(following["summary"], later["text"])
            self.assertEqual(len(following["earlier_materials"]), 2)

    def test_followup_requires_citation_and_specific_product(self):
        source = "https://example.org/first"
        old = record(source, "Google 在 Project Genie 推出 Genie 4")
        next_story = record("https://example.org/api", "Google 将 Genie 4 加入开发者 API", [source])
        unrelated = record("https://example.org/news", "Google 推出 Gemini 4 Neon", [source])
        same_brand = record("https://example.org/more", "Google 发布另一款产品", [source])
        uncited = record("https://example.org/unconfirmed", "Genie 4 的下一次更新")
        index_editions([{"date": "2026-11-19", "stories": [old]},
                        {"date": "2026-11-20", "stories": [next_story, unrelated, same_brand, uncited]}])
        self.assertEqual(next_story["previous"][0]["href"], "issues/2026-11-19/#" + anchor(source))
        self.assertEqual([r["href"] for r in old["followups"]], ["issues/2026-11-20/#" + anchor(next_story["source"]["url"])])
        for s in (unrelated, same_brand, uncited):
            self.assertEqual(s["previous"], [])
            self.assertEqual(s["followups"], [])

    def test_reviewed_name_and_confirmed_redirect_resolve_once_on_the_reviewed_date(self):
        original, alias = "https://example.org/release/", "https://example.org/release"
        old = record(original, "团队发布 Clipstral")
        reused = record(original, "同网址后来报道另一个模型")
        follow = record("https://example.net/trial", "实测 Clipstral", [alias + "?utm_source=feed", alias])
        unrelated = record("https://example.net/b", "Clipstral-Lite 实测", [alias])
        uncited = record("https://example.net/c", "Clipstral 实测", ["https://example.org/other"])
        notes = {original: {"edition_date": "2026-11-27", "product_names": ["Clipstral"],
                            "verified_citation_urls": [alias]}}
        with patch("ai_brief.archive.ARCHIVE_NOTES", notes):
            index_editions([{"date": "2026-11-27", "stories": [old]},
                            {"date": "2026-11-28", "stories": [reused]},
                            {"date": "2026-11-29", "stories": [follow, unrelated, uncited]}])
            with TemporaryDirectory() as folder:
                dest = Path(folder)
                for day, story in (("27", old), ("28", reused)):
                    save(dest / f"2026-11-{day}.json", {"stories": [record(original, story["title"])]})
                sample = {"url": follow["source"]["url"], "title": follow["title"], "body": "",
                          "references": follow["references"]}
                self.assertEqual([x["date"] for x in previous_coverage(date(2026, 11, 29), dest, [sample])], ["2026-11-27"])
        self.assertEqual([s["date"] for s in follow["previous"]], ["2026-11-27"])
        self.assertIn("Clipstral", follow["previous"][0]["reason"])
        self.assertIn("已核对后文引用", follow["previous"][0]["reason"])
        self.assertEqual(len(old["followups"]), 1)
        self.assertEqual((unrelated["previous"], uncited["previous"]), ([], []))
        self.assertEqual(reused["followups"], [])

    def test_citing_a_different_named_variant_does_not_join_its_timeline(self):
        for first, other, names in [("Qwen-Audio-3.1-Live", "Qwen-Audio-3.1-Instruct", []),
                                    ("Gemini 4 Neon", "Gemini 4 Mini", ["Gemini 4 Neon"])]:
            earlier = record("https://example.org/initial", first)
            later = record("https://example.org/independent", other, [earlier["source"]["url"]])
            with patch("ai_brief.archive.ARCHIVE_NOTES", {earlier["source"]["url"]: {
                    "edition_date": "2026-11-27", "product_names": names}}):
                index_editions([{"date": "2026-11-27", "stories": [earlier]}, {"date": "2026-11-28", "stories": [later]}])
            self.assertEqual(later["previous"], [])
