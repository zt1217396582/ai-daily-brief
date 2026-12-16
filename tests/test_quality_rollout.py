from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from ai_brief.brief import read, save
from ai_brief.evidence import Finding, distinct, follow, shortlist, refs_for, unresolved
from ai_brief.observations import identity
from ai_brief.sources import HK
from ai_brief.supplements import merge_issues

ROOT = Path(__file__).resolve().parents[1]


class Reclassification(TestCase):
    def test_archive_positives_reach_review_if_supplied_during_window(self):
        issue = read(ROOT/"editions/2026-12-10.json")
        checked = read(ROOT/"evidence/2026-12-10.json")["items"]
        rows = []
        for result in checked:
            r = result["ref"]
            if r.get("title"):
                rows.append(dict(id=identity(r["url"]), title=r["title"], url=r["url"], at=r["published"],
                                 first=issue["updated"], kind="publication", official=True, sources=[]))
        batch = shortlist(issue,rows,{"attempts":{}},datetime.fromisoformat(issue["updated"])+timedelta(hours=2))
        candidates = {row["url"] for _,_,row,_ in batch}
        self.assertTrue(all(e["ref"]["url"] in candidates for e in checked if e["method"]=="editor"))

    def test_reclassify_retains_one_link_rechecks_quotes_and_never_edits_edition(self):
        day = "2026-12-10"
        now = datetime(2026,12,11,5,tzinfo=HK)
        main = dict(kind="primary",url="https://publisher.org/update",title="Studio")
        other = dict(kind="unknown", url="https://daily.org/news",title="New tools",
                     published=day+"T15:00:00+08:00")
        story = dict(title="Studio 7", summary="New release", source=main, sources=[main, other],count=1)
        issue = dict(date=day,updated=now.isoformat(),stories=[story])
        fact="Studio 7 is now available for Windows."
        proof="We tested it on two laptops in our lab."
        api=Mock()
        api.call.return_value=Finding(same_action=True,separate_team=True,method="test",publisher="Daily",
                                      basis="测试 Windows 版",fact_quote=fact,reporting_quote=proof)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            save(root/"editions"/(day+".json"),issue)
            for _ in range(2):
                follow(root, now, factory=lambda record:api,loader=Mock(return_value=dict(other,body=fact+" "+proof)))
            api.call.assert_called_once()
            merged=read(root/"editions"/(day+".json"))
            self.assertEqual(merged,issue)
            merge_issues(root,[merged])
            result=merged["stories"][0]
            self.assertEqual((len(result["sources"]), distinct(refs_for(result)),result["count"]),(2,2,1))
            self.assertFalse(list(unresolved(result)))
        for row in [dict(other,kind="syndicated"),dict(other,url=main["url"]),dict(other,url="https://us.publisher.org/b")]:
            self.assertFalse(list(unresolved(dict(story,sources=[row]))))
