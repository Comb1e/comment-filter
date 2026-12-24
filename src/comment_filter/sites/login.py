from dataclasses import dataclass
from pathlib import Path
import tomllib


@dataclass(frozen=True)
class SiteLogin:
    start_url: str
    host: str
    marker: str
    logged_out_url_part: str
    blocked_text: tuple[str, ...]
    locale: str


@dataclass(frozen=True)
class LoginSettings:
    wait_seconds: int
    profile_root: Path
    headless: bool
    sites: dict[str, SiteLogin]


def load_login_settings(config: Path | None = None) -> LoginSettings:
    path = config or Path("config/default.toml")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    section = data["login"]
    sites = {
        name: SiteLogin(
            start_url=item["start_url"],
            host=item["host"],
            marker=item["marker"],
            logged_out_url_part=item.get("logged_out_url_part", ""),
            blocked_text=tuple(item.get("blocked_text", ())),
            locale=item.get("locale", "zh-CN"),
        )
        for name, item in section["sites"].items()
    }
    return LoginSettings(
        wait_seconds=int(section["wait_seconds"]),
        profile_root=Path(section["profile_root"]),
        headless=bool(section["headless"]),
        sites=sites,
    )


def login_state(final_url: str, body: str, target: SiteLogin) -> bool:
    if target.host not in final_url:
        return False
    if target.logged_out_url_part and target.logged_out_url_part in final_url:
        return False
    if any(text and text in body for text in target.blocked_text):
        return False
    return bool(target.marker) and target.marker in body
