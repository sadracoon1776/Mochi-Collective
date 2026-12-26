"""Fetch web pages, strip the HTML, and add the text to input.txt.

Usage:  python stripper.py https://example.com [more URLs...]
        python stripper.py sources.txt
"""
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

SKIP = {"script", "style", "noscript", "svg", "nav", "header", "footer", "aside", "form", "button", "title"}
BREAK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "pre", "section", "article"}
LIMIT = 5_000_000  # largest page to read, in bytes


class Stripper(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skipping = [], []

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skipping.append(tag)
        elif tag in BREAK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.skipping:
            while self.skipping.pop() != tag:
                pass
        elif tag in BREAK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def strip_html(html):
    parser = Stripper()
    parser.feed(html)
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line)


def fetch(url):
    if not url.startswith("https://"):
        raise ValueError("only https:// addresses are allowed")
    request = urllib.request.Request(url, headers={"User-Agent": "tiny-llm-stripper/1.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        kind = response.headers.get_content_type()
        if kind not in ("text/html", "text/plain"):
            raise ValueError(f"not a text page ({kind})")
        raw = response.read(LIMIT).decode(response.headers.get_content_charset() or "utf-8", "replace")
    return strip_html(raw) if kind == "text/html" else raw


def main(args):
    urls = []
    for arg in args:
        if arg.startswith("http"):
            urls.append(arg)
        else:
            lines = Path(arg).read_text(encoding="utf-8").splitlines()
            urls += [l.strip() for l in lines if l.strip() and not l.startswith("#")]

    out = Path("input.txt")
    saved = out.read_text(encoding="utf-8") if out.exists() else ""
    for url in dict.fromkeys(urls):
        try:
            text = fetch(url)
        except Exception as error:
            print(f"FAILED {url}: {error}")
            continue
        if not text or text in saved:
            print(f"skipped (empty or already saved): {url}")
            continue
        saved += text + "\n\n"
        out.write_text(saved, encoding="utf-8")
        print(f"added {len(text):,} characters from {url}")


if __name__ == "__main__":
    main(sys.argv[1:])
