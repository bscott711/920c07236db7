from __future__ import annotations

import argparse
import contextlib
import io
import logging
import re
from pathlib import Path
from typing import Iterator
from urllib.parse import urlparse

from webrequests import WebRequest

from paper_dl.core import CaptchaNeedError, PaperFetcher
from paper_dl.util.cookie_cache import DEFAULT_COOKIE_FILE, session_from_cookie_file
from paper_dl.util.host import reveal

DOI_PATTERN = re.compile(r"\b10\.\d{4,9}/[^\s,;]+")


def default_target_url() -> str:
    revealed = reveal()
    return f"https://{revealed[:3]}-{revealed[3:]}.box"


def parse_doi_inputs(inputs: list[str]) -> list[str]:
    dois: list[str] = []
    seen: set[str] = set()

    for raw in inputs:
        candidate = raw.strip()
        if not candidate:
            continue
        path = Path(candidate)
        if path.is_file():
            text = path.read_text(encoding="utf-8")
        else:
            text = candidate

        for match in DOI_PATTERN.findall(text):
            doi = match.rstrip(".,;)")
            if doi not in seen:
                seen.add(doi)
                dois.append(doi)

    return dois


def _normalize_slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def find_existing_file(outdir: Path, doi: str) -> Path | None:
    if not outdir.exists():
        return None

    safe_doi = re.sub(r"[^\w.-]+", "_", doi)
    for ext in (".pdf", ""):
        candidate = outdir / f"{safe_doi}{ext}"
        if candidate.is_file() and candidate.stat().st_size > 0:
            return candidate

    suffix = doi.split("/", 1)[-1] if "/" in doi else doi
    norm_suffix = _normalize_slug(suffix)
    if norm_suffix:
        for path in outdir.glob("*.pdf"):
            if path.stat().st_size > 0 and norm_suffix in _normalize_slug(path.stem):
                return path

    return None


@contextlib.contextmanager
def _quiet_search(fetcher: PaperFetcher) -> Iterator[None]:
    for name in ("WebRequest", "webrequests", "urllib3"):
        logging.getLogger(name).setLevel(logging.ERROR)
    for obj in logging.root.manager.loggerDict.values():
        if isinstance(obj, logging.Logger) and "webrequest" in obj.name.lower():
            obj.setLevel(logging.ERROR)

    candidates = [fetcher.logger]
    web_req_logger = getattr(WebRequest, "logger", None)
    if web_req_logger is not None:
        candidates.append(web_req_logger)

    saved_levels: list[tuple[object, object]] = []
    for lg in candidates:
        if hasattr(lg, "level"):
            current = getattr(lg, "level")
            saved_levels.append((lg, current))
            target_level: object = logging.ERROR if isinstance(current, int) else "ERROR"
            try:
                lg.level = target_level
            except Exception:
                pass

    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            yield
    finally:
        for lg, prev_level in saved_levels:
            try:
                lg.level = prev_level
            except Exception:
                pass


def run_batch(
    inputs: list[str],
    *,
    outdir: str = "pdf",
    url: str | None = None,
    timeout: int = 60,
    overwrite: bool = False,
    cookie_file: Path = DEFAULT_COOKIE_FILE,
) -> tuple[list[str], list[str]]:
    target_url = url or default_target_url()
    dois = parse_doi_inputs(inputs)
    fetcher = PaperFetcher(
        url=target_url,
        timeout=timeout,
        auto_browser_fallback=False,
        cookie_file=cookie_file,
    )

    host_key = (
        f"{urlparse(target_url).scheme or 'https'}://{urlparse(target_url).netloc}"
        if urlparse(target_url).netloc
        else target_url
    )
    cached_session = session_from_cookie_file(
        cookie_file,
        fallback_host=urlparse(target_url).hostname or "",
    )
    if cached_session is not None:
        fetcher._sessions[host_key] = cached_session

    outdir_path = Path(outdir)
    outdir_path.mkdir(parents=True, exist_ok=True)

    succeeded: list[str] = []
    skipped: list[str] = []
    failed: list[str] = []

    for idx, doi in enumerate(dois, start=1):
        if not overwrite:
            existing = find_existing_file(outdir_path, doi)
            if existing is not None:
                fetcher.logger.info(
                    f"[{idx}/{len(dois)}] skipping {doi} (exists: {existing.name})"
                )
                skipped.append(doi)
                continue

        fetcher.logger.info(f"[{idx}/{len(dois)}] processing {doi}")
        try:
            with _quiet_search(fetcher):
                pdf_url = fetcher.search(doi)
            if not pdf_url:
                fetcher.logger.warning(f"No PDF found for {doi}")
                failed.append(doi)
                continue

            saved = fetcher.download(
                pdf_url,
                outdir=str(outdir_path),
                overwrite=overwrite,
                show_progress=False,
            )
            if saved:
                succeeded.append(doi)
            else:
                failed.append(doi)
        except CaptchaNeedError as exc:
            fetcher.logger.warning(f"Challenge/HTML response for {doi}: {exc}")
            failed.append(doi)
        except Exception as exc:
            fetcher.logger.error(f"Unexpected error for {doi}: {exc}")
            failed.append(doi)

    if succeeded:
        print(f"\nDownloaded ({len(succeeded)}/{len(dois)}):")
        for item in succeeded:
            print(f"  + {item}")

    if skipped:
        print(f"\nSkipped ({len(skipped)}/{len(dois)}):")
        for item in skipped:
            print(f"  = {item}")

    print(
        f"\nSummary: {len(succeeded)} downloaded, {len(skipped)} skipped, {len(failed)} failed"
    )
    if failed:
        print("Failed DOIs:")
        for item in failed:
            print(f"  - {item}")

    return succeeded, failed


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch download papers by DOI or file.")
    parser.add_argument(
        "sources",
        nargs="+",
        help="Path(s) to DOI text files or inline DOI strings.",
    )
    parser.add_argument(
        "-O", "--outdir", default="/tmp/paper_dl_batch", help="Output directory."
    )
    parser.add_argument("-u", "--url", default=None, help="Override target mirror URL.")
    parser.add_argument(
        "-t", "--timeout", type=int, default=60, help="Request timeout in seconds."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-search and overwrite even if a matching file already exists.",
    )
    args = parser.parse_args()
    run_batch(
        args.sources,
        outdir=args.outdir,
        url=args.url,
        timeout=args.timeout,
        overwrite=args.force,
    )


if __name__ == "__main__":
    main()
