"""Parse public GitHub release metadata when the REST API is throttled."""

from html.parser import HTMLParser
import re
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree


BRANCH_TAG_PREFIX = "officezoo-head-"
ATOM = {"atom": "http://www.w3.org/2005/Atom"}


def tag_from_url(url, repo):
    parsed = urlsplit(url)
    prefix = f"/{repo}/releases/tag/"
    path = unquote(parsed.path)
    if parsed.scheme != "https" or parsed.netloc != "github.com":
        return None
    if path.casefold().startswith(prefix.casefold()):
        return path[len(prefix):] or None
    return None


def first_feed_tag(xml, repo):
    feed = ElementTree.fromstring(xml)
    for link in feed.findall("atom:entry/atom:link[@rel='alternate']", ATOM):
        tag = tag_from_url(link.get("href", ""), repo)
        if tag and not tag.startswith(BRANCH_TAG_PREFIX):
            return tag
    return None


def first_commit_sha(xml, repo):
    feed = ElementTree.fromstring(xml)
    prefix = f"https://github.com/{repo}/commit/"
    pattern = re.compile(re.escape(prefix) + r"([a-f0-9]{40})", re.IGNORECASE)
    for link in feed.findall("atom:entry/atom:link[@rel='alternate']", ATOM):
        match = pattern.fullmatch(link.get("href", ""))
        if match:
            return match[1].lower()
    return None


class ReleaseAssets(HTMLParser):
    def __init__(self, repo, tag):
        super().__init__()
        self.prefix = f"/{repo}/releases/download/{tag}/"
        self.assets = []
        self.row = None
        self.read_label = False

    def handle_starttag(self, tag, attrs):
        if tag == "li":
            self.row = {}
        if self.row is None:
            return
        attributes = dict(attrs)
        if tag == "a":
            href = attributes.get("href") or ""
            # Only links to this release on the original GitHub host are valid.
            if not href.startswith("/") or href.startswith("//"):
                return
            path = unquote(urlsplit(href).path)
            if not path.casefold().startswith(self.prefix.casefold()):
                return
            filename = path[len(self.prefix):]
            if "/" in filename or not filename.endswith(".deb"):
                return
            self.row.update(name=filename, browser_download_url=f"https://github.com{href}", label="")
            self.read_label = True
        elif tag == "clipboard-copy":
            digest = attributes.get("value") or ""
            if re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
                self.row["digest"] = digest

    def handle_data(self, data):
        if self.read_label:
            self.row["label"] += data

    def handle_endtag(self, tag):
        if tag == "a":
            self.read_label = False
        elif tag == "li":
            if self.row and "name" in self.row:
                self.row["label"] = self.row["label"].strip()
                self.row["state"] = "uploaded"
                self.assets.append(self.row)
            self.row = None
            self.read_label = False
