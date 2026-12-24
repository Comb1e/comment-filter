from pathlib import Path

from comment_filter.sites.login import LoginSettings, login_state


class PlaywrightOpener:
    def __init__(self, wait_seconds: int, headless: bool) -> None:
        self.wait_seconds = wait_seconds
        self.headless = headless

    def open(self, profile_dir: Path, url: str, marker: str, locale: str) -> tuple[str, str]:
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
        from playwright.sync_api import sync_playwright

        profile_dir.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as playwright:
            context = playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir.resolve()),
                headless=self.headless,
                locale=locale,
            )
            try:
                page = context.pages[0] if context.pages else context.new_page()
                page.goto(url, wait_until="domcontentloaded")
                if marker:
                    try:
                        page.get_by_text(marker).first.wait_for(timeout=self.wait_seconds * 1000)
                    except PlaywrightTimeout:
                        pass
                return page.url, page.inner_text("body")
            finally:
                context.close()


def confirm_login(site: str, opener, settings: LoginSettings) -> tuple[bool, str]:
    target = settings.sites[site]
    final_url, body = opener.open(settings.profile_root / site, target.start_url, target.marker, target.locale)
    ok = login_state(final_url, body, target)
    return ok, "已登录" if ok else "未登录"
