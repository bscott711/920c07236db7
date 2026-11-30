import os
import re
from urllib.parse import urlparse

import bs4
import requests
from simple_loggers import SimpleLogger
from webrequests import WebRequest

from paper_dl.util.browser_cookies import fetch_session_with_cookies
from paper_dl.util.host import check_host, reveal


class CaptchaNeedError(Exception):
    def __init__(self, message: str):
        super().__init__(message)


class PaperFetcher:
    def __init__(
        self,
        url: str | None = None,
        timeout: int = 30,
        *,
        browser_headless: bool = True,
    ):
        self.timeout = timeout
        self.browser_headless = browser_headless
        self.logger = SimpleLogger("PaperFetcher")
        self._sessions: dict[str, requests.Session] = {}
        self.url = self._normalize_url(url) if url else self._default_url()

    @staticmethod
    def _normalize_url(url: str) -> str:
        cleaned = url.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            cleaned = f"https://{cleaned}"
        return cleaned

    def _default_url(self) -> str:
        hosts, _ = check_host()
        if hosts:
            return self._normalize_url(next(iter(hosts.keys())))
        base = reveal()
        return f"https://{base[:3]}-{base[3:]}.se"

    def _session_for(self, target_url: str) -> requests.Session | None:
        parsed = urlparse(target_url)
        key = f"{parsed.scheme or 'https'}://{parsed.netloc}" if parsed.netloc else target_url
        return self._sessions.get(key)

    def _refresh_session(self, target_url: str) -> requests.Session:
        parsed = urlparse(target_url)
        key = f"{parsed.scheme or 'https'}://{parsed.netloc}" if parsed.netloc else target_url
        timeout_ms = max(self.timeout * 1000, 15000)
        session = fetch_session_with_cookies(
            target_url,
            headless=self.browser_headless,
            timeout_ms=timeout_ms,
        )
        self._sessions[key] = session
        return session

    def _request(
        self,
        url: str,
        *,
        method: str = "GET",
        data: dict | None = None,
        stream: bool = False,
    ) -> requests.Response | None:
        session = self._session_for(url)
        kwargs: dict = {
            "method": method,
            "timeout": self.timeout,
            "stream": stream,
        }
        if data is not None:
            kwargs["data"] = data
        if session is not None:
            kwargs["session"] = session

        resp = WebRequest.get_response(url, **kwargs)
        if resp is not None and resp.status_code == 403:
            self.logger.warning(f"403 challenge detected for {url}; running browser cookie handoff")
            session = self._refresh_session(url)
            kwargs["session"] = session
            resp = WebRequest.get_response(url, **kwargs)

        return resp

    @staticmethod
    def _extract_pdf_url(html: str, base_url: str) -> str | None:
        soup = bs4.BeautifulSoup(html, "html.parser")
        for tag_name, attr in (("embed", "src"), ("iframe", "src"), ("object", "data")):
            el = soup.find(tag_name)
            if el and el.get(attr):
                candidate = str(el[attr]).strip()
                if candidate.startswith("//"):
                    scheme = urlparse(base_url).scheme or "https"
                    return f"{scheme}:{candidate}"
                if candidate.startswith("/"):
                    return f"{base_url.rstrip('/')}{candidate}"
                return candidate

        match = re.search(r"""['"](https?://[^'"]+\.pdf(?:\?[^'"]*)?)['"]""", html, re.IGNORECASE)
        if match:
            return match.group(1)
        return None

    def search(self, query: str) -> str | None:
        query = query.strip()
        if not query:
            return None

        self.logger.debug(f"search pdf url for: {query}")
        target = f"{self.url.rstrip('/')}/{query.lstrip('/')}"
        resp = self._request(target, method="GET")
        if resp is None or not resp.text:
            self.logger.error(f"your searching has no result, please check! [{query}]")
            return None

        pdf_url = self._extract_pdf_url(resp.text, self.url)
        if pdf_url:
            return pdf_url

        soup = bs4.BeautifulSoup(resp.text, "html.parser")
        form = soup.select_one('form[method="POST"]')
        if form is not None:
            action = form.get("action") or "/"
            post_url = action if str(action).startswith("http") else f"{self.url.rstrip('/')}/{str(action).lstrip('/')}"
            payload: dict[str, str] = {}
            for inp in form.find_all("input"):
                name = inp.get("name")
                if name:
                    payload[str(name)] = str(inp.get("value") or "")
            payload["request"] = query
            post_resp = self._request(post_url, method="POST", data=payload)
            if post_resp is not None and post_resp.text:
                pdf_url = self._extract_pdf_url(post_resp.text, self.url)
                if pdf_url:
                    return pdf_url

        self.logger.error(f"your searching has no result, please check! [{query}]")
        return None

    def download(
        self,
        pdf_url: str,
        outdir: str = "pdf",
        filename: str | None = None,
        overwrite: bool | None = None,
        show_progress: bool = True,
    ) -> str | None:
        os.makedirs(outdir, exist_ok=True)
        parsed = urlparse(pdf_url)
        default_name = os.path.basename(parsed.path) or "paper.pdf"
        if not default_name.lower().endswith(".pdf"):
            default_name = f"{default_name}.pdf"

        out_path = os.path.join(outdir, filename or default_name)
        if os.path.exists(out_path) and overwrite is False:
            self.logger.info(f"skip existing file: {out_path}")
            return out_path

        resp = self._request(pdf_url, method="GET", stream=True)
        if resp is None or resp.status_code != 200:
            self.logger.error(f"failed to download pdf: {pdf_url}")
            return None

        content_type = resp.headers.get("Content-Type", "").lower()
        if "text/html" in content_type and "pdf" not in content_type:
            raise CaptchaNeedError(f"Received HTML instead of PDF from {pdf_url}")

        total_bytes = 0
        with open(out_path, "wb") as handle:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    handle.write(chunk)
                    total_bytes += len(chunk)
                    if show_progress and total_bytes % (512 * 1024) < 8192:
                        self.logger.debug(f"downloaded {total_bytes} bytes to {out_path}")

        self.logger.info(f"saved {total_bytes} bytes to {out_path}")
        return out_path
