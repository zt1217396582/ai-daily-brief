"""Inline publisher previews. Never download, proxy or grant rights to a candidate."""
import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlsplit, parse_qsl, urlencode

# Per-publisher media origins. Shared CDNs must also match the publisher's container.
ORIGINS = {
    "www.ithome.com": ("img.ithome.com/newsuploadfiles/",),
    "m.ithome.com": ("img.ithome.com/newsuploadfiles/",),
    "www.leiphone.com": ("static.leiphone.com/uploads/new/images/",),
    "vllm.ai": ("vllm.ai/blog-assets/figures/",),
    "techcrunch.com": ("techcrunch.com/wp-content/uploads/",),
    "news.cocoloop.cn": ("news.cocoloop.cn/images/posts/",),
    "blog.github.com": ("blog.github.com/media/changelog/",),
    "github.blog": ("github.blog/wp-content/uploads/",),
    "blog.google": ("storage.googleapis.com/gweb-uniblog-publish-prod/",),
    "research.google": ("storage.googleapis.com/gweb-research2023-media/",),
    "huggingface.co": ("huggingface.co/blog/assets/",),
    "openai.com": ("images.ctfassets.net/kftzwdyauwt9/",),
    "finance.sina.com.cn": ("n.sinaimg.cn/",),
    "www.theverge.com": ("platform.theverge.com/wp-content/uploads/",),
    "newsroom.amd.com": ("newsroom.amd.com/images/",),
    "about.roblox.com": ("cms-media.roblox.com/assets/",),
    "www.info.gov.hk": ("gia.info.gov.hk/general/",),
    "www.minimax.io": ("filecdn.minimax.chat/public/",),
    "www.anthropic.com": ("assets.claude.com/",),
    "9to5mac.com": ("9to5mac.com/wp-content/uploads/",),
    "time.com": ("static.time.com/v3/assets/",),
    "m.thepaper.cn": ("imgpai.thepaper.cn/newpai/image/",),
    "www.hkong.cn": ("cdn.hkong.cn/img/",),
    "blogs.microsoft.com": ("blogs.microsoft.com/wp-content/uploads/",),
    "news.microsoft.com": ("news.microsoft.com/source/wp-content/uploads/",),
    "www.datologyai.com": ("www.datologyai.com/api/media/file/",),
    "nvidianews.nvidia.com": ("iprsoftwaremedia.com/219/files/",),
    "www.cna.com.tw": ("imgcdn.cna.com.tw/www/webphotos/",),
    "research.ibm.com": ("research-website-prod-cms-uploads.s3.us.cloud-object-storage.appdomain.cloud/",),
    "cyberq.tw": ("cyberq.tw/wp-content/uploads/",),
    "the-decoder.com": ("the-decoder.com/wp-content/uploads/",),
    "mistral.ai": ("mistral.ai/_astro/",),
    "satnet.news": ("satnet.news/static/thumbs/",),
    "isovalent.com": ("cdn.sanity.io/images/xinsvxfu/production/",),
    "hunan.voc.com.cn": ("img2.voc.com.cn/",),
    "cj.sina.com.cn": ("k.sinaimg.cn/n/",),
    "commandline.microsoft.com": ("commandline.microsoft.com/wp-content/uploads/",),
}
# Extra containers available only to the reviewed index. Never trust a scraped
# article to nominate a different publisher, a generic CDN or a file repository.
REVIEWED = {
    "community.openai.com": ("us1.discourse-cdn.com/openai1/optimized/4X/",),
    "www.apple.com.cn": ("www.apple.com.cn/apple-intelligence/images/overview/",),
    "commons.wikimedia.org": ("thumb.wikimedia.org/wikipedia/commons/thumb/",),
    "www.whitehouse.gov": ("www.whitehouse.gov/wp-content/uploads/",),
    "www.axios.com": ("images.axios.com/",),
    "fal.ai": ("ir7z8qsacw4tk54b.public.blob.vercel-storage.com/happy-wan/",),
    "www.itpro.com": ("cdn.mos.cms.futurecdn.net/",),
    "huggingface.co": ("cdn-thumbnails.huggingface.co/social-thumbnails/",
                       "www.datocms-assets.com/64837/", "cdn-uploads.huggingface.co/production/uploads/"),
    "code.minimax.io": ("cdn.hailuo.ai/mavis-chat/",),
    "github.com": ("images.ctfassets.net/8aevphvgewt8/",),
    "aws.amazon.com": ("d2908q01vomqb2.cloudfront.net/22d200f8670dbdb3e253a90eee5098477c95c23d/",),
    "store.steampowered.com": ("media.cdn.queniuqe.com/store/about/",),
    "group.mercedes-benz.com": ("group.mercedes-benz.com/bilder/technologie/",),
    "www.pchome.tech": ("img.pchome.tech/2026/",),
    "www.jiemian.com": ("img.jiemian.com/101/original/",),
    "www.mirrordaily.news": ("statics-prod.mirrordaily.news/images/",),
    "robots-last-exam.com": ("robots-last-exam.com/blog/media/",),
    "www.channelnewsasia.com": ("dam.mediacorp.sg/image/upload/",),
    "www.sensetime.com": ("oss.sensetime.com/strapi/uploads/",),
    "zcode.z.ai": ("zcode.z.ai/images/",),
    "thinkingmachines.ai": ("thinkingmachines.ai/news/",),
    "www.wired.com": ("media.wired.com/photos/",),
    "www.sanyau.edu.cn": ("www.sanyau.edu.cn/_upload/article/images/",),
    "9to5google.com": ("9to5google.com/wp-content/uploads/sites/4/",),
    "docs.github.com": ("docs.github.com/assets/",),
    "openai.com": ("cdn.openai.com/mdx-assets/",),
}
REJECT = re.compile(r"(?:^|[./_-])(?:[a-z]*logo|avatar|profile|pixel|icon|favicon|tracking|placeholder|default|sponsor|advert|qr(?:code)?|badge|spinner|noimage|headshot|gravatar|blank|loading|promo|author|related|og-default)(?:$|[./_-])",re.I)
CREDIT={"www.ithome.com":"IT之家","m.ithome.com":"IT之家","www.leiphone.com":"雷峰网","vllm.ai":"vLLM",
        "blog.google":"Google","research.google":"Google Research","techcrunch.com":"TechCrunch",
        "openai.com":"OpenAI","huggingface.co":"Hugging Face","blog.github.com":"GitHub","github.blog":"GitHub",
        "finance.sina.com.cn":"新浪","www.theverge.com":"The Verge","newsroom.amd.com":"AMD",
        "about.roblox.com":"Roblox","www.info.gov.hk":"香港政府新闻公报","time.com":"TIME"}
INDEX=Path(__file__).with_name("art")/"press.json"


def origin_image(article, raw, *, reviewed=False):
    """Only static raster files on named origins, without tracking or signed query fields."""
    if not isinstance(raw,str) or not raw or len(raw)>750 or re.search(r"[\s\\<>\"']",raw):
        return ""
    try:
        origin=urlsplit(article)
        host=origin.netloc.lower()
        parts=urlsplit(urljoin(article,raw))
        path=parts.path
        if reviewed and article=="https://github.com/microsoft/copilot-sdk" and re.fullmatch(
                r"https://repository-images\.githubusercontent\.com/1133883850/[0-9a-f-]{36}",raw):
            return raw
        if reviewed and article.startswith("https://github.com/"):
            repo="/".join(origin.path.strip("/").split("/")[:2])
            if re.fullmatch(r"https://opengraph\.githubassets\.com/[0-9a-f]{64}/"+re.escape(repo),raw):
                return raw
        if reviewed and article=="https://www.microsoft.com/en-us/ai/responsible-ai" and raw==(
                "https://cdn-dynmedia-1.microsoft.com/is/image/microsoftcorp/1068098-Responsible-AI-Ethical-policies-and-practices"):
            return raw
        origins=ORIGINS.get(host,()) + (REVIEWED.get(host,()) if reviewed else ())
        checked_path=path.replace("%20","_")
        if reviewed and host in {"www.axios.com","www.wired.com","www.channelnewsasia.com"}:
            checked_path=re.sub(r"[=:,]","_",checked_path)
        if reviewed and host=="commons.wikimedia.org":
            checked_path=re.sub(r"%(?:28|29|2C)","_",checked_path)
        if (origin.scheme!="https" or parts.scheme!="https" or not (parts.netloc+path).startswith(origins)
                or not re.fullmatch(r"[/a-zA-Z0-9_.+~-]+\.(?:webp|png|jpe?g|avif)",checked_path,re.I)
                or ".." in path or (not reviewed and REJECT.search(path))):
            return ""
        if host=="huggingface.co" and parts.netloc==host and not path.startswith("/blog/assets/"+origin.path.strip("/").split("/")[-1]+"/"):
            return ""
        if host=="blog.github.com" and not origin.path.rstrip("/").endswith(path.split("/")[-2]):
            return ""
        if host=="www.leiphone.com" and re.fullmatch(r"imageView2/2/w/\d+",parts.query):
            query=parts.query
        else:
            kept=[]
            for key,val in parse_qsl(parts.query):
                if key in ("w","h","fit","quality","q","fm","format","width","height","strip","crop","rect","resize","v","auto","branch") and re.fullmatch(r"[\d,.:]+|webp|jpg|jpeg|auto|png|crop|all|fit|fill|scale|production",val):
                    kept.append((key,val))
                elif key.lower() in ("token","key","expires","signature","auth","sig") or key.lower().startswith(("x-amz-","x-goog-")):
                    return ""
            query=urlencode(kept)
        return parts._replace(query=query,fragment="").geturl()
    except (TypeError,ValueError,UnicodeError):
        return ""


def detect(soup, root, url):
    """Rank an article's own hero, figures and link card. Never use related stories."""
    host=urlsplit(url).netloc.lower()
    if host not in ORIGINS:
        return []
    body=soup.select_one("#paragraph,.lph-article-comView,.single-post__content,.entry-content,.post-content") or root or soup
    picks={}
    def add(raw,score,kind):
        clean=origin_image(url,raw)
        if clean and score>picks.get(clean,(-1,))[0]:
            picks[clean]=(score,kind)
    for i,node in enumerate(body.select("img",limit=45)):
        if any(re.search(r"avatar|footer|(?:^|[-_ ])ad(?:s?[-_ ]|$)|related|recommend|author|sidebar|share-|more-post|comments|navigation",
                         " ".join(tag.get("class",[])),re.I) for tag in node.parents if getattr(tag,"name",None)):
            continue
        def dimension(name):
            word=str(node.get(name,"")).strip().removesuffix("px")
            return int(word) if word.isdigit() and word.isascii() and len(word)<6 else 0
        w,h=dimension('w') or dimension("width"),dimension('h') or dimension("height")
        if (w and w<280) or (h and h<130) or (w and h and not .48<=w/h<=3.5):
            continue
        figure=node.find_parent("figure")
        if host=="techcrunch.com" and not figure:
            continue
        # Whole-page fallbacks must not sweep through site chrome.
        if body is soup and not (figure or node.find_parent(["article","main"]) or host in ("www.ithome.com","m.ithome.com")):
            continue
        score=72-min(i,24)
        if w>=720:
            score+=6
        if figure and figure.find("figcaption"):
            score+=8
        if re.search(r"hardware|overview|screenshot|launch|architecture|benchmark|diagram|产品|实拍|截图|架构",str(node.get("alt",""))+" "+str(node.get("src","")),re.I):
            score+=10
        if re.search(r"fill-300x|related|_\d{2}x\d{2}\b",str(node),re.I):
            continue
        for attr in ("data-original","data-src","data-lazy-src","src"):
            raw=node.get(attr)
            if origin_image(url,raw):
                add(raw,score,"body")
                break
        else:
            for entry in str(node.get("srcset","")).split(",")[:10]:
                item=entry.strip().split()
                if item and (len(item)==1 or not item[-1].endswith("w") or re.fullmatch(r"[4-9]\d\dw|1[012]\d\dw",item[-1])):
                    add(item[0],score-1,"body")
    for tag in soup.select('meta[property="og:image"],meta[property="og:image:secure_url"],meta[name="twitter:image"]',limit=5):
        add(tag.get("content"),83 if host in ("techcrunch.com","blog.google","openai.com","www.theverge.com","time.com","finance.sina.com.cn","research.google") else 68,"share")
    result=[]
    for url_image in sorted(picks,key=lambda u:-picks[u][0])[:3]:
        row={"url":url_image,"origin":picks[url_image][1],"review":"pending"}
        if host=="blog.google":
            # An exact matching publisher-provided width from the source picture, never a related image.
            stem=re.split(r"\.(?:width-|max-|height-|fill-)",url_image)[0]
            options=[]
            for element in soup.select("[srcset]",limit=45):
                for entry in element["srcset"].split(",")[:15]:
                    match=re.fullmatch(r"\s*(\S+)\s+(\d{3,4})w\s*",entry)
                    if match and match[1].startswith(stem+".width-") and 440<=int(match[2])<=850:
                        small=origin_image(url,match[1])
                        if small:
                            options.append((int(match[2]),small))
            if options:
                row["preview"]=min(options)[1]
        result.append(row)
    return result


def index():
    try:
        records=json.loads(INDEX.read_text(encoding="utf8"))
        return records if isinstance(records,dict) else {}
    except (OSError,ValueError):
        return {}


def _source_photo(story, source, pinned, excluded):
    url=source.get("url","")
    candidates=[pinned] if pinned else source.get("visual_candidates") or []
    if not isinstance(candidates,list):
        return None
    for row in candidates:
        if not isinstance(row,dict) or row.get("origin") not in ("body","share"):
            continue
        source_url=row.get("via",url) if pinned else url
        if source_url!=url and not (row.get("event") and row.get("label") and row.get("credit") and row.get("caption")):
            continue
        path=origin_image(source_url,row.get("url"),reviewed=bool(pinned))
        if not path or path in excluded:
            continue
        host=urlsplit(source_url).netloc.lower()
        label=(row.get("credit") if pinned else None) or CREDIT.get(host,host.removeprefix("www."))
        caption=row.get("caption") if pinned else ""
        preview=path
        if host=="openai.com" and path.startswith("https://images.ctfassets.net/"):
            preview=path.partition("?")[0]+"?w=640&q=75&fm=webp"
        if host=="blog.google" and (small:=origin_image(source_url,row.get("preview"))):
            if small.startswith(re.split(r"\.(?:width-|max-|height-|fill-)",path)[0]+".width-"):
                preview=small
        return dict(url=path,preview=preview,source=source_url,credit=label,caption=caption or "",
                    label=row.get("label","") if pinned else "",
                    alt=caption or label+"原文配图 · "+story["title"],origin=row["origin"],
                    layout=row.get("layout","regular") if pinned else "regular",
                    teaser=row.get("teaser") if pinned else None)
    return None


def choose(story, records, excluded=()):
    """Prefer the representative article, then verified coverage of this same story."""
    source=story.get("source") or {}
    pinned=records.get(source.get("url",""))
    if not isinstance(pinned,dict) or pinned.get("event",story.get("share_path"))!=story.get("share_path"):
        pinned=None
    if (story.get("correction") or {}).get("clarifies_original"):
        # A later correction invalidates the original choice. Recheck the revised headline.
        if not pinned or not pinned.get("event") or pinned.get("checked_title")!=story.get("title"):
            return None
        return _source_photo(story,source,pinned,excluded)
    image=_source_photo(story,source,pinned,excluded)
    if image:
        return image
    for ref in story.get("sources") or []:
        if ref.get("kind") not in {"primary","independent"} or ref.get("url")==source.get("url"):
            continue
        image=_source_photo(story,ref,None,excluded)
        if image:
            image["label"]="官方配图" if ref["kind"]=="primary" else "相关报道"
            return image
    return None


def _backup_photo(story, records, used):
    """Allow one more body image from that article, without displacing another lead."""
    item=story.get("photo")
    source=story.get("source") or {}
    if not item or item["source"]!=source.get("url") or item["source"] in records:
        return
    candidates=source.get("visual_candidates")
    if not isinstance(candidates,list):
        return
    for row in candidates:
        if not isinstance(row,dict) or row.get("origin")!="body":
            continue
        url=origin_image(item["source"],row.get("url"))
        if not url or url in used or url==item["preview"]:
            continue
        if urlsplit(url).netloc!=urlsplit(item["url"]).netloc:
            continue
        item["backup"]=url
        used.add(url)
        break


def attach(editions,front):
    records=index()
    paired={}
    for edition in editions:
        seen=set()
        for story in edition["stories"]:
            item=None if (story.get("visual") or {}).get("kind")=="official" else choose(story,records,seen)
            if item:
                seen.add(item["url"])
            story["photo"]=paired[story["share_path"]]=item
        edition["photo_count"]=len(seen)
        for story in edition["stories"]:
            _backup_photo(story,records,seen)
    for story in front["stories"]:
        story["photo"]=paired.get(story["share_path"])
    front["photo_count"]=sum(bool(s["photo"]) for s in front["stories"])
    for number,story in enumerate(front["stories"],1):
        photo=story["photo"]
        if photo and (photo["teaser"] or (photo["origin"]=="share" and
                       photo["credit"] in {"TechCrunch","TIME","The Verge","AMD"})):
            front["spotlight"]=dict(photo, number=number, title=photo["teaser"] or story["title"])
            break
