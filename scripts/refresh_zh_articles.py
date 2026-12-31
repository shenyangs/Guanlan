"""Prepare a reviewed article-index update, never a runtime or installation step.

By default this is an offline audit against existing local snapshots. For a new
edition pass --download and a new private folder. Reuse the same folder to
resume. Only reviewed seeds and article paths returned by those seeds qualify.
Never download or execute a page's resources. No user queries are accepted.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from guanlan.explore.net import fetch
from guanlan.web import zh_directory as directory
from scripts import build_zh_articles as index

if TYPE_CHECKING:
    from collections.abc import Iterable

_AGENT = "Guanlan"
_PAUSE = re.compile(r"HTTP (?:401|403|429|503)\b")
_HTML = re.compile(r"(?:text/(?:html|plain)|application/xhtml\+xml)\b", re.I)


def _rules(host: str):
    """Fail closed on a broken or inaccessible policy. Only a real 404 is empty."""
    from protego import Protego

    url = f"https://{host}/robots.txt"
    try:
        final, data, _ = fetch(url, limit=512_000, timeout=10, allow_redirects=False)
    except ValueError as exc:
        if str(exc) == f"{host} HTTP 404":
            return Protego.parse("")
        raise
    if final != url or re.search(rb"<(?:html|!doctype|script|body)\b", data, re.I):
        raise ValueError("policy not readable")
    rules = Protego.parse(data.decode("utf-8-sig"))
    if rules.request_rate(_AGENT) or rules.visit_time(_AGENT):
        raise ValueError("custom request schedule needs review")
    return rules


@dataclass
class Origin:
    host: str
    stopped: bool = False
    ready: float = 0.0
    failures: int = 0

    def retrieve(self, folder: Path, urls: list[str]) -> dict[str, str]:
        """One sequential worker per host. Never reset a block between phases."""
        from guanlan.web.china import _network

        if self.host not in directory.SITES or any(
            not (directory.site_for(u) or directory.site_for(u, directory=True))
            or urlsplit(u).netloc != self.host
            for u in urls
        ):
            raise ValueError("Unreviewed origin or path")
        log: dict[str, str] = {}
        pending = [url for url in urls if not index.snapshot(folder, url).exists()]
        if not pending:
            return log
        if self.stopped:
            return dict.fromkeys(pending, "paused")
        time.sleep(max(0, self.ready - time.monotonic()))
        try:
            rules = _rules(self.host)
        except (OSError, ValueError, UnicodeError):
            self.stopped = True
            return dict.fromkeys(pending, "robots_unavailable")
        delay = max(6.0, rules.crawl_delay(_AGENT) or 0.0)
        self.ready = time.monotonic() + delay
        for url in pending:
            if self.stopped:
                log[url] = "paused"
                continue
            if not rules.can_fetch(url, _AGENT) or delay > 60:
                log[url] = "excluded"
                continue
            time.sleep(max(0.0, self.ready - time.monotonic()))
            try:
                last, raw, kind = fetch(url, timeout=9.0, limit=1_800_000, allow_redirects=False)
                is_data = directory.is_data_index(url)
                pattern = (
                    re.compile(r"(?:text|application)/(?:javascript|plain)\b", re.I)
                    if is_data
                    else _HTML
                )
                if last != url or (kind and not pattern.match(kind)):
                    raise ValueError("Unexpected type")
                page = (
                    raw.decode("utf-8") if is_data else _network()._decode_response_body(raw, kind)
                )
                if (
                    not any(directory.entries(url, page))
                    if is_data
                    else directory._parse(page) is None
                ):
                    self.stopped = True
                    log[url] = "access_or_format"
                    continue
                with index.snapshot(folder, url).open("x", encoding="utf-8") as f:
                    f.write(page)
                log[url] = "downloaded"
                self.failures = 0
            except (OSError, ValueError, RecursionError) as exc:
                self.failures += 1
                self.stopped = bool(_PAUSE.search(str(exc))) or self.failures >= 3
                log[url] = "blocked" if self.stopped else "unavailable"
            finally:
                self.ready = time.monotonic() + delay
        return log


def _group(urls: Iterable[str], *, seeds: bool) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for url in dict.fromkeys(urls):
        spec = directory.seed_site(url) if seeds else directory.site_for(url)
        if not spec:
            raise ValueError("Unreviewed path in input")
        grouped[urlsplit(url).netloc].append(url)
    return grouped


def _batch(
    folder: Path, urls: list[str], origins: dict[str, Origin], *, download: bool, seeds: bool
) -> dict[str, str]:
    grouped = _group(urls, seeds=seeds)
    status: dict[str, str] = {}
    if download:
        with ThreadPoolExecutor(max_workers=4) as pool:
            tasks = [
                pool.submit(origins.setdefault(host, Origin(host)).retrieve, folder, paths)
                for host, paths in grouped.items()
            ]
            for task in tasks:
                status.update(task.result())
    for u in urls:
        path = index.snapshot(folder, u)
        if path.is_symlink():
            raise ValueError("Unexpected snapshot symlink")
        status.setdefault(u, "cached" if path.exists() else "missing")
    return status


def prepare(
    folder: Path,
    seeds: list[str],
    output: Path,
    *,
    download: bool = False,
    per_site: int = index.MAX_BODIES_PER_SITE,
) -> None:
    if not 0 <= per_site <= index.MAX_BODIES_PER_SITE or not seeds or len(seeds) > 3000:
        raise ValueError("Check refresh limits")
    _group(seeds, seeds=True)
    if output.exists():
        raise FileExistsError(output)
    if download:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError("Choose a private snapshot directory")
    origins: dict[str, Origin] = {}
    state = _batch(folder, seeds, origins, download=download, seeds=True)
    available = {"cached", "downloaded"}
    active: list[str] = []
    entries: list[directory.Entry] = []
    for url in sorted(set(seeds)):
        if state[url] not in available:
            continue
        rows = list(directory.entries(url, index.read(folder, url)))
        if not rows:
            state[url] = "empty_directory"
            continue
        active.append(url)
        entries.extend(rows)
    unique = index.dedup(entries)
    targets = index.body_candidates(unique.values(), cap=per_site)
    state.update(_batch(folder, targets, origins, download=download, seeds=False))
    accepted = []
    for url in targets:
        if state[url] not in available:
            continue
        if index.extract(unique[url], index.read(folder, url)):
            accepted.append(url)
        else:
            state[url] = "no_article"
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    for name, urls in (("seeds", active), ("bodies", accepted)):
        (output / f"zh_article_{name}.txt").write_text(
            "".join(u + "\n" for u in sorted(urls)), encoding="utf-8"
        )
    with (output / "audit.tsv").open("x", encoding="utf-8") as f:
        f.write("url\tstatus\tsha256\n")
        for u, st in sorted(state.items()):
            path = index.snapshot(folder, u)
            digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "-"
            f.write(f"{u}\t{st}\t{digest}\n")
    print(
        len(active),
        "directories or fixed pages,",
        len(unique),
        "articles,",
        len(accepted),
        "readable bodies",
    )
    print(dict(Counter(state.values())))
    if not active:
        raise ValueError("No usable directories. Review audit.tsv")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--per-site", type=int, default=index.MAX_BODIES_PER_SITE)
    parser.add_argument(
        "--download", action="store_true", help="Fetch missing pages (requires Protego)"
    )
    args = parser.parse_args()
    prepare(
        args.folder,
        args.manifest.read_text("utf-8").splitlines(),
        args.output,
        download=args.download,
        per_site=args.per_site,
    )


if __name__ == "__main__":
    main()
