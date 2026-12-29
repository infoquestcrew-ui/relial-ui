"""Fail closed on invalid metadata, missing pages, assets or anchor targets."""
from collections import defaultdict
from urllib.parse import unquote, urldefrag, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree

from bs4 import BeautifulSoup

LIVE = "https://relial.jp/"
PREVIEW = "https://infoquestcrew-ui.github.io/relial-ui/"


def check_anchors(html, anchors, url):
    for anchor in anchors:
        if not html.find(id=anchor) and not html.find("a", attrs={"name": anchor}):
            raise ValueError(f"リンク先の見出しがありません: {url}#{anchor}")


class SecureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("HTTPS 以外への転送です")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_remote(url, anchors):
    # Only public HTTPS reads, in the build step without FTP credentials.
    request = Request(url, headers={"User-Agent": "RELIAL-Column-LinkCheck/1.0"})
    try:
        with build_opener(SecureRedirect).open(request, timeout=15) as response:
            if not 200 <= response.status < 300:
                raise ValueError("HTTP エラー")
            if anchors:
                check_anchors(BeautifulSoup(response.read(), "html.parser"), anchors, url)
    except (OSError, ValueError) as error:
        raise ValueError(f"リンクを確認できません: {url} ({error})") from error


def validate(files, root, production):
    base = LIVE if production else PREVIEW
    prefix = base + "column/"
    pages = {}
    links = defaultdict(set)
    for name, content in files.items():
        if production and "noindex" in content.lower():
            raise ValueError(f"{name}: noindex が含まれています")
        if not name.endswith("index.html"):
            continue
        canonical = prefix + name.removesuffix("index.html")
        page = BeautifulSoup(content, "html.parser")
        pages[canonical] = page
        if not page.title or not page.title.get_text(strip=True):
            raise ValueError(f"{name}: title が空です")
        description = page.select_one('meta[name="description"]')
        if not description or not description.get("content", "").strip():
            raise ValueError(f"{name}: description が空です")
        if [tag.get("href") for tag in page.select('link[rel~="canonical"]')] != [canonical]:
            raise ValueError(f"{name}: canonical が正しくありません")
        if not production and not page.select_one('meta[name="robots"][content*="noindex"]'):
            raise ValueError(f"{name}: 確認用の noindex がありません")
        for node in page.select("[href], [src], meta[property='og:image']"):
            target = node.get("href", node.get("src", node.get("content", "")))
            if not target.strip():
                raise ValueError(f"{name}: 空のリンクがあります")
            url, fragment = urldefrag(urljoin(canonical, target))
            if urlsplit(url).scheme != "https":
                raise ValueError(f"{name}: HTTPS 以外のリンクです")
            anchors = links[url]
            if fragment:
                anchors.add(unquote(fragment))

    if production:
        sitemap = ElementTree.fromstring(files["sitemap.xml"])
        urls = [item.text for item in sitemap.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        if sorted(urls) != sorted(pages):
            raise ValueError("sitemap.xml と公開対象が一致しません")

    for url, anchors in links.items():
        location = url.split("?", 1)[0]
        if location.startswith(prefix):
            # Never resolve against a stale file from an earlier deployment.
            if location in pages:
                check_anchors(pages[location], anchors, location)
            elif location != prefix + "column.css" or "column.css" not in files or anchors:
                raise ValueError(f"生成対象にないリンクです: {url}")
        elif production:
            if url.startswith(LIVE) and location.endswith(".html"):
                raise ValueError(f"本番サイトに .html のリンクがあります: {url}")
            check_remote(url, anchors)
        elif location.startswith(base):
            path = (root / unquote(location.removeprefix(base))).resolve()
            if location.endswith("/"):
                path /= "index.html"
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError(f"確認用ファイルがありません: {location}")
            if anchors:
                check_anchors(BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser"), anchors, url)
