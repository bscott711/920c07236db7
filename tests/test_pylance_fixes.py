import unittest
from unittest import mock

from paper_dl.core import PaperFetcher
from paper_dl.util import browser_cookies


def _fake_playwright(cookies: list[dict], page_url: str = "https://example.com/paper"):
    """Build a stand-in for sync_playwright() whose context returns the given cookies."""
    page = mock.MagicMock()
    page.url = page_url
    page.evaluate.return_value = "TestAgent/1.0"

    context = mock.MagicMock()
    context.new_page.return_value = page
    context.cookies.return_value = cookies

    browser = mock.MagicMock()
    browser.new_context.return_value = context

    playwright = mock.MagicMock()
    playwright.chromium.launch.return_value = browser

    manager = mock.MagicMock()
    manager.__enter__.return_value = playwright
    return mock.MagicMock(return_value=manager)


class FetchSessionCookiesTest(unittest.TestCase):
    def test_cookie_without_name_is_skipped(self):
        cookies = [
            {"name": "cf_clearance", "value": "abc", "domain": ".example.com", "path": "/"},
            {"value": "orphan", "domain": ".example.com"},  # no "name": must not raise KeyError
        ]
        with mock.patch.object(browser_cookies, "sync_playwright", _fake_playwright(cookies)):
            session = browser_cookies.fetch_session_with_cookies("https://example.com/paper")

        self.assertEqual(session.cookies.get("cf_clearance"), "abc")
        self.assertEqual(len(session.cookies), 1)

    def test_cookie_without_value_defaults_to_empty_string(self):
        cookies = [{"name": "flag", "domain": "example.com"}]
        with mock.patch.object(browser_cookies, "sync_playwright", _fake_playwright(cookies)):
            session = browser_cookies.fetch_session_with_cookies("https://example.com/paper")

        self.assertEqual(session.cookies.get("flag"), "")

    def test_cookie_for_other_domain_is_ignored(self):
        cookies = [{"name": "x", "value": "1", "domain": ".other.org"}]
        with mock.patch.object(browser_cookies, "sync_playwright", _fake_playwright(cookies)):
            session = browser_cookies.fetch_session_with_cookies("https://example.com/paper")

        self.assertEqual(len(session.cookies), 0)


class SearchFormActionTest(unittest.TestCase):
    FORM_PAGE = """
        <form method="POST" action="{action}">
            <input name="token" value="t0k">
            <input name="request" value="">
        </form>
    """

    def _search_post_url(self, action: str) -> str:
        fetcher = PaperFetcher(url="https://sci.example")
        first = mock.Mock(text=self.FORM_PAGE.format(action=action))
        second = mock.Mock(text="<embed src='https://cdn.example/x.pdf'>")
        with mock.patch.object(fetcher, "_request", side_effect=[first, second]) as req:
            result = fetcher.search("10.1000/xyz")

        self.assertEqual(result, "https://cdn.example/x.pdf")
        post_call = req.call_args_list[1]
        post_url = post_call.args[0]
        self.assertIsInstance(post_url, str)
        self.assertEqual(post_call.kwargs["method"], "POST")
        self.assertEqual(post_call.kwargs["data"], {"token": "t0k", "request": "10.1000/xyz"})
        return post_url

    def test_relative_action_is_joined_to_base_url(self):
        self.assertEqual(self._search_post_url("/submit"), "https://sci.example/submit")

    def test_absolute_action_is_used_as_is(self):
        self.assertEqual(self._search_post_url("https://other.example/go"), "https://other.example/go")


if __name__ == "__main__":
    unittest.main()
