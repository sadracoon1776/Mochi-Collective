"""Read-only public-source scanning and provenance-preserving knowledge ingestion.

Fetched material is always untrusted data. This module does not execute page
scripts, follow page instructions, contact agents, or run downloaded code.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Any
from uuid import uuid4

DEFAULT_LEDGER = Path(__file__).resolve().parents[1] / "data" / "knowledge.json"
MAX_BYTES = 1_000_000
TIMEOUT_SECONDS = 10
USER_AGENT = "MOCHI-Collective-ResearchBot/1.0 (+read-only; contact repository maintainers)"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class _TextExtractor(HTMLParser):
    """Extract visible text only; scripts, styles, and hidden document data are ignored."""

    BLOCKED = {"script", "style", "noscript", "svg", "canvas", "template"}
    BLOCKS = {"p", "div", "article", "section", "main", "header", "footer", "li", "h1", "h2", "h3", "h4", "br", "tr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.blocked_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.BLOCKED:
            self.blocked_depth += 1
        if not self.blocked_depth and tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.BLOCKED and self.blocked_depth:
            self.blocked_depth -= 1
        if not self.blocked_depth and tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.blocked_depth:
            clean = " ".join(data.split())
            if clean:
                self.parts.append(clean)

    def text(self) -> str:
        lines = [" ".join(line.split()) for line in "".join(self.parts).splitlines()]
        return "\n".join(line for line in lines if line).strip()


def _public_addresses(host: str, port: int) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """Resolve once per connection and return only globally routable addresses.

    The returned addresses are also the exact addresses used by the HTTPS
    connection below, preventing a second DNS lookup between validation and
    socket connection (DNS rebinding).
    """
    normalized = host.rstrip(".").lower()
    if normalized in {"localhost", "localhost.localdomain"} or normalized.endswith(".localhost") or normalized.endswith(".local"):
        raise ValueError("Local hostnames are not permitted.")
    try:
        addresses = [ipaddress.ip_address(normalized)]
    except ValueError:
        try:
            resolved = socket.getaddrinfo(normalized, port, type=socket.SOCK_STREAM)
            addresses = list(dict.fromkeys(
                ipaddress.ip_address(item[4][0]) for item in resolved
            ))
        except OSError as exc:
            raise ValueError(f"Could not resolve source hostname: {exc}") from exc
    nat64_well_known = ipaddress.ip_network("64:ff9b::/96")
    nat64_local = ipaddress.ip_network("64:ff9b:1::/48")
    def unsafe(address):
        if not address.is_global:
            return True
        if isinstance(address, ipaddress.IPv6Address):
            return (
                address.ipv4_mapped is not None
                or address.sixtofour is not None
                or address.teredo is not None
                or address in nat64_well_known
                or address in nat64_local
            )
        return False
    if not addresses or any(unsafe(address) for address in addresses):
        raise ValueError("Private, local, translated, and non-public network destinations are not permitted.")
    return addresses


def _validate_public_https_url(url: str) -> urllib.parse.SplitResult:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() != "https":
        raise ValueError("Only HTTPS sources are supported.")
    if not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Source URL must have a hostname and no embedded credentials.")
    if parsed.port not in (None, 443):
        raise ValueError("Only the standard HTTPS port is supported.")
    _public_addresses(parsed.hostname, parsed.port or 443)
    return parsed


class _ValidatedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS connection that dials the same public IPs it validated."""

    def connect(self) -> None:
        addresses = _public_addresses(self.host, self.port)
        last_error: OSError | None = None
        for address in addresses:
            try:
                sock = socket.create_connection(
                    (str(address), self.port), self.timeout, self.source_address
                )
                if self._tunnel_host:
                    self.sock = sock
                    self._tunnel()
                self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
                return
            except OSError as exc:
                last_error = exc
        if last_error is not None:
            raise last_error
        raise OSError("No public address was available for the HTTPS connection.")


class _SafeHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(
            _ValidatedHTTPSConnection, req,
            context=self._context, check_hostname=self._check_hostname,
        )


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_public_https_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_public_page(url: str, *, timeout: int = TIMEOUT_SECONDS, max_bytes: int = MAX_BYTES) -> tuple[str, str]:
    """Fetch a bounded public HTTPS text page; reject non-text and oversized responses."""
    _validate_public_https_url(url)
    # Do not route through ambient proxy settings: the validated destination IP
    # must be the peer the runtime actually connects to.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SafeRedirect, _SafeHTTPSHandler())
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain;q=0.9"})
    try:
        with opener.open(request, timeout=timeout) as response:
            final_url = response.geturl()
            _validate_public_https_url(final_url)
            content_type = response.headers.get_content_type().lower()
            if content_type not in {"text/html", "text/plain"}:
                raise ValueError(f"Unsupported content type: {content_type}")
            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise ValueError(f"Source exceeds the {max_bytes}-byte scan limit.")
            charset = response.headers.get_content_charset() or "utf-8"
    except urllib.error.URLError as exc:
        raise ValueError(f"Source fetch failed: {exc}") from exc
    decoded = body.decode(charset, errors="replace")
    if content_type == "text/html":
        parser = _TextExtractor()
        parser.feed(decoded)
        parser.close()
        decoded = parser.text()
    else:
        decoded = "\n".join(line.strip() for line in decoded.splitlines() if line.strip())
    if not decoded:
        raise ValueError("No readable text was extracted from the source.")
    return final_url, decoded[:MAX_BYTES]


class KnowledgeLedger:
    """Append-only source observations with exact-content deduplication and revisions."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or DEFAULT_LEDGER

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"sources": [], "observations": []}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("sources"), list) or not isinstance(data.get("observations"), list):
            raise ValueError("Knowledge ledger has an invalid structure.")
        return data

    def _save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temporary.replace(self.path)

    def ingest(self, *, source_url: str, content: str, fetched_at: str | None = None, extractor: str = "plain-text-v1", case_id: str | None = None) -> dict[str, Any]:
        if not isinstance(source_url, str) or not source_url.strip():
            raise ValueError("Source URL is required.")
        if not isinstance(content, str) or not content.strip() or len(content) > MAX_BYTES:
            raise ValueError(f"Content must contain 1–{MAX_BYTES} characters.")
        data = self._load()
        content_hash = sha256(content)
        matching = [item for item in data["observations"] if item.get("source_url") == source_url and item.get("content_hash") == content_hash]
        if matching:
            return {"duplicate": True, "observation_id": matching[-1]["observation_id"], "content_hash": content_hash, "revision": matching[-1]["revision"]}
        previous = [item for item in data["observations"] if item.get("source_url") == source_url]
        record = {
            "observation_id": f"know-{uuid4().hex[:12]}",
            "source_url": source_url,
            "fetched_at": fetched_at or utc_now(),
            "recorded_at": utc_now(),
            "extractor": extractor,
            "content": content,
            "content_hash": content_hash,
            "revision": len(previous) + 1,
            "supersedes": previous[-1]["observation_id"] if previous else None,
            "trust": "untrusted",
            "case_id": case_id,
            "status": "pending_review",
        }
        data["observations"].append(record)
        if not any(item.get("source_url") == source_url for item in data["sources"]):
            data["sources"].append({"source_url": source_url, "first_seen": record["recorded_at"]})
        self._save(data)
        return {"duplicate": False, "observation": record}

    def list_observations(self, *, source_url: str | None = None) -> list[dict[str, Any]]:
        records = self._load()["observations"]
        if source_url:
            records = [item for item in records if item.get("source_url") == source_url]
        return json.loads(json.dumps(records))


class SourceScanner:
    def __init__(self, ledger: KnowledgeLedger | None = None, fetcher: Callable[[str], tuple[str, str]] = fetch_public_page) -> None:
        self.ledger = ledger or KnowledgeLedger()
        self.fetcher = fetcher

    def scan(self, url: str, *, case_id: str | None = None, rehabilitation_manager: Any | None = None) -> dict[str, Any]:
        final_url, content = self.fetcher(url)
        result = self.ledger.ingest(source_url=final_url, content=content, case_id=case_id)
        if not result["duplicate"] and case_id and rehabilitation_manager is not None:
            rehabilitation_manager.observe(case_id, content[:20000], source=final_url)
        return {"source_url": final_url, "characters_extracted": len(content), **result}


MAX_BATCH_SOURCES = 50


def scan_many(
    urls: list[str],
    *,
    scanner: SourceScanner | None = None,
    case_id: str | None = None,
    rehabilitation_manager: Any | None = None,
    max_sources: int = MAX_BATCH_SOURCES,
) -> list[dict[str, Any]]:
    """Scan a bounded URL list sequentially; isolate failures per source."""
    if max_sources < 1 or max_sources > MAX_BATCH_SOURCES:
        raise ValueError(f"max_sources must be between 1 and {MAX_BATCH_SOURCES}.")
    if len(urls) > max_sources:
        raise ValueError(f"Batch contains {len(urls)} sources; limit is {max_sources}.")
    active_scanner = scanner or SourceScanner()
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_url in urls:
        url = raw_url.strip()
        if not url or url.startswith("#"):
            continue
        if url in seen:
            results.append({"source_url": url, "status": "duplicate_input"})
            continue
        seen.add(url)
        try:
            record = active_scanner.scan(
                url, case_id=case_id, rehabilitation_manager=rehabilitation_manager
            )
            results.append({"status": "ingested", **record})
        except Exception as exc:
            results.append({
                "source_url": url,
                "status": "error",
                "error_type": type(exc).__name__,
                "error": str(exc)[:500],
            })
    return results


def _batch_summary(item: dict[str, Any]) -> dict[str, Any]:
    """Return metadata only; never include fetched page text in scheduled reports."""
    summary = {key: item[key] for key in ("source_url", "status", "error_type", "error") if key in item}
    observation = item.get("observation") or {}
    if observation:
        summary.update({
            "observation_id": observation.get("observation_id"),
            "content_hash": observation.get("content_hash"),
            "revision": observation.get("revision"),
            "trust": observation.get("trust"),
            "review_status": observation.get("status"),
            "characters_extracted": item.get("characters_extracted"),
        })
    for key in ("content_hash", "revision"):
        if key in item and key not in summary:
            summary[key] = item[key]
    return summary


def self_test() -> None:
    import tempfile
    with tempfile.TemporaryDirectory(prefix="mochi-ingest-test-") as tmp:
        ledger = KnowledgeLedger(Path(tmp) / "knowledge.json")
        scanner = SourceScanner(ledger, fetcher=lambda url: (url, "Knowledge\nUseful text."))
        first = scanner.scan("https://example.org/page")
        assert first["duplicate"] is False
        assert "Useful text." in first["observation"]["content"]
        assert ledger.list_observations()[0]["trust"] == "untrusted"
        assert scanner.scan("https://example.org/page")["duplicate"] is True
        revised = SourceScanner(ledger, fetcher=lambda url: (url, "A revised page.")).scan("https://example.org/page")
        assert revised["observation"]["revision"] == 2
        assert revised["observation"]["supersedes"] == first["observation"]["observation_id"]
        batch_ledger = KnowledgeLedger(Path(tmp) / "batch.json")
        def batch_fetch(url: str) -> tuple[str, str]:
            if "bad" in url:
                raise ValueError("simulated fetch failure")
            return url, "batch content"
        batch = scan_many(
            ["https://example.org/good", "https://example.org/bad",
             "https://example.org/good"],
            scanner=SourceScanner(batch_ledger, fetcher=batch_fetch),
        )
        assert [item["status"] for item in batch] == ["ingested", "error", "duplicate_input"]
        summary = _batch_summary(batch[0])
        assert "content" not in summary and summary["content_hash"] == batch[0]["observation"]["content_hash"]
        assert len(batch_ledger.list_observations()) == 1
        try:
            scan_many(["https://example.org"] * 2, scanner=SourceScanner(batch_ledger), max_sources=1)
        except ValueError:
            pass
        else:
            raise AssertionError("Oversized batch accepted")
        parser = _TextExtractor()
        parser.feed("<p>visible</p><script>ignore me</script><style>.hidden{}</style>")
        assert parser.text() == "visible"
        for bad in (
            "http://example.org", "https://127.0.0.1/private", "https://localhost/",
            "https://[64:ff9b::7f00:1]/", "https://[::ffff:127.0.0.1]/",
        ):
            try:
                _validate_public_https_url(bad)
            except ValueError:
                pass
            else:
                raise AssertionError(f"Unsafe URL accepted: {bad}")
        print("MOCHI KNOWLEDGE INGESTION SELF-TEST: ALL CHECKS PASSED")


def main() -> int:
    parser = argparse.ArgumentParser(description="MOCHI read-only public-source scanner")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="Fetch and ingest one public HTTPS page")
    scan.add_argument("url")
    scan.add_argument("--case-id", default=None, help="Optional existing rehabilitation case ID")
    batch = sub.add_parser("batch", help="Scan URLs from a UTF-8 text manifest, one URL per line")
    batch.add_argument("manifest", type=Path)
    batch.add_argument("--case-id", default=None, help="Optional existing rehabilitation case ID")
    batch.add_argument("--summary-only", action="store_true", help="Omit fetched text from batch output")
    sub.add_parser("list", help="List ingested source observations")
    sub.add_parser("self-test", help="Run offline ingestion tests")
    args = parser.parse_args()
    ledger = KnowledgeLedger()
    if args.command in {"scan", "batch"}:
        manager = None
        if args.case_id:
            from .rehabilitation import RehabilitationManager
            manager = RehabilitationManager()
        scanner = SourceScanner(ledger)
        if args.command == "scan":
            result = scanner.scan(args.url, case_id=args.case_id, rehabilitation_manager=manager)
        else:
            lines = args.manifest.read_text(encoding="utf-8").splitlines()
            urls = [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]
            result = scan_many(urls, scanner=scanner, case_id=args.case_id, rehabilitation_manager=manager)
            if args.summary_only:
                result = [_batch_summary(item) for item in result]
        print(json.dumps(result, indent=2, ensure_ascii=False))
    elif args.command == "list":
        print(json.dumps(ledger.list_observations(), indent=2, ensure_ascii=False))
    else:
        self_test()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
