from urllib.parse import urlparse

import requests
from playwright.sync_api import sync_playwright


def fetch_session_with_cookies(
    target_url: str,
    *,
    headless: bool = True,
    timeout_ms: int = 20000,
    user_agent: str | None = None,
) -> requests.Session:
    """Load target_url in Chromium so JS challenges can settle, then return a requests.Session with its cookies."""
    parsed = urlparse(target_url)
    host = parsed.hostname or ""

    session = requests.Session()
    context_kwargs: dict = {}
    if user_agent:
        context_kwargs["user_agent"] = user_agent

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(**context_kwargs)
        page = context.new_page()
        page.set_default_timeout(timeout_ms)

        page.goto(target_url, wait_until="commit", timeout=15000)
        try:
            page.wait_for_function(
                "() => !document.title.toLowerCase().includes('ddos-guard')",
                timeout=12000,
            )
        except Exception:
            page.wait_for_timeout(5000)

        try:
            page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass


        resolved_url = page.url
        resolved_host = urlparse(resolved_url).hostname or host
        cookies = context.cookies()

        if not user_agent:
            ua = page.evaluate("navigator.userAgent")
            if isinstance(ua, str) and ua:
                session.headers["User-Agent"] = ua

        browser.close()

    session.headers.setdefault("Referer", resolved_url)

    for cookie in cookies:
        name = cookie.get("name")
        if not name:
            continue
        domain = cookie.get("domain", "").lstrip(".")
        if domain and (resolved_host == domain or resolved_host.endswith(f".{domain}")):
            session.cookies.set(
                name=name,
                value=cookie.get("value", ""),
                domain=cookie.get("domain") or resolved_host,
                path=cookie.get("path", "/"),
                secure=bool(cookie.get("secure", False)),
            )

    return session
