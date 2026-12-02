import json
from pathlib import Path
from urllib.parse import urlparse

import requests
from playwright.sync_api import sync_playwright

DEFAULT_PROFILE_DIR = Path.home() / ".cache" / "paper_dl" / "pw_profile"
DEFAULT_COOKIE_FILE = Path.home() / ".cache" / "paper_dl" / "cookies.json"


def capture_session_interactive(
    target_url: str,
    *,
    profile_dir: Path = DEFAULT_PROFILE_DIR,
    cookie_file: Path = DEFAULT_COOKIE_FILE,
    user_agent: str | None = None,
) -> requests.Session:
    profile_dir.mkdir(parents=True, exist_ok=True)
    cookie_file.parent.mkdir(parents=True, exist_ok=True)

    context_kwargs: dict = {"headless": False}
    if user_agent:
        context_kwargs["user_agent"] = user_agent

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(str(profile_dir), **context_kwargs)
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(target_url, wait_until="domcontentloaded")

        print(f"Opened {target_url}")
        print("Complete any challenges/captchas in the browser window, then press Enter here...")
        input()

        resolved_url = page.url
        resolved_host = urlparse(resolved_url).hostname or urlparse(target_url).hostname or ""
        ua = user_agent or page.evaluate("navigator.userAgent")
        cookies = context.cookies()
        context.close()

    payload = {
        "url": resolved_url,
        "host": resolved_host,
        "user_agent": ua if isinstance(ua, str) else "",
        "cookies": cookies,
    }
    cookie_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return session_from_cookie_file(cookie_file, fallback_host=resolved_host)


def session_from_cookie_file(
    cookie_file: Path = DEFAULT_COOKIE_FILE,
    *,
    fallback_host: str = "",
) -> requests.Session | None:
    if not cookie_file.exists():
        return None

    raw = json.loads(cookie_file.read_text(encoding="utf-8"))
    session = requests.Session()

    ua = raw.get("user_agent")
    if ua:
        session.headers["User-Agent"] = ua
    if raw.get("url"):
        session.headers.setdefault("Referer", raw["url"])

    target_host = (raw.get("host") or fallback_host).lstrip(".")
    for cookie in raw.get("cookies", []):
        domain = str(cookie.get("domain", "")).lstrip(".")
        if not target_host or not domain or target_host == domain or target_host.endswith(f".{domain}") or domain.endswith(f".{target_host}"):
            session.cookies.set(
                name=cookie["name"],
                value=cookie["value"],
                domain=cookie.get("domain") or target_host,
                path=cookie.get("path", "/"),
                secure=bool(cookie.get("secure", False)),
            )

    return session
