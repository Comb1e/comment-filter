from fastapi import FastAPI, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

from comment_filter.app.desk import Desk, NotLoggedIn
from comment_filter.app.pages import render_home
from comment_filter.domain.policy import Policy
from comment_filter.llm.client import LlmSettings, load_llm_settings
from comment_filter.poll import live_poll
from comment_filter.sites.browser import PlaywrightOpener, confirm_login
from comment_filter.sites.login import LoginSettings, load_login_settings
from comment_filter.store.db import Store, store_path


def create_app(
    desk: Desk | None = None,
    opener=None,
    settings: LoginSettings | None = None,
    poller=None,
    llm_settings: LlmSettings | None = None,
) -> FastAPI:
    app = FastAPI()
    app.state.desk = desk if desk is not None else Desk(store=Store(store_path()))
    llm = llm_settings if llm_settings is not None else load_llm_settings()
    app.state.llm = llm
    app.state.desk.llm_configured = llm.configured
    app.state.desk.llm_base_url = llm.base_url.strip()
    app.state.login_settings = settings or load_login_settings()
    app.state.opener = opener or PlaywrightOpener(
        app.state.login_settings.wait_seconds,
        app.state.login_settings.headless,
    )
    app.state.poller = poller or live_poll

    @app.get("/", response_class=HTMLResponse)
    def home():
        return render_home(app.state.desk)

    @app.post("/sites/{site}/preview")
    def set_preview(site: str, preview: str | None = Form(default=None)):
        desk_state = _desk(app)
        if site not in desk_state.preview:
            raise HTTPException(status_code=404)
        desk_state.set_preview(site, preview == "1")
        return RedirectResponse("/", status_code=303)

    @app.post("/sites/{site}/login")
    def login(site: str):
        desk_state = _desk(app)
        if site not in desk_state.preview:
            raise HTTPException(status_code=404)
        logged_in, detail = confirm_login(site, app.state.opener, app.state.login_settings)
        desk_state.set_login(site, logged_in, detail)
        return RedirectResponse("/", status_code=303)

    @app.post("/sites/{site}/poll")
    def poll_site(site: str):
        desk_state = _desk(app)
        if site not in desk_state.preview:
            raise HTTPException(status_code=404)
        if not desk_state.logged_in[site]:
            raise HTTPException(status_code=409)
        app.state.poller(site, desk_state)
        return RedirectResponse("/", status_code=303)

    @app.post("/items/{item_id}/dismiss")
    def dismiss(item_id: str):
        _change(app, item_id, "dismiss")
        return RedirectResponse("/", status_code=303)

    @app.post("/items/{item_id}/act")
    def act(item_id: str):
        _change(app, item_id, "act")
        return RedirectResponse("/", status_code=303)

    @app.post("/policy")
    def save_policy(ads: str = Form(""), vulgar: str = Form("")):
        desk_state = _desk(app)
        desk_state.policy = Policy(
            ad_keywords=_lines(ads),
            vulgar_keywords=_lines(vulgar),
            whitelist_user_ids=desk_state.policy.whitelist_user_ids,
        )
        return RedirectResponse("/", status_code=303)

    return app


def _desk(app: FastAPI) -> Desk:
    return app.state.desk


def _change(app: FastAPI, item_id: str, choice: str) -> None:
    desk_state = _desk(app)
    try:
        if choice == "dismiss":
            desk_state.dismiss(item_id)
        else:
            desk_state.act(item_id)
    except KeyError:
        raise HTTPException(status_code=404) from None
    except NotLoggedIn:
        raise HTTPException(status_code=409) from None


def _lines(text: str) -> tuple[str, ...]:
    return tuple(line.strip() for line in text.splitlines() if line.strip())
