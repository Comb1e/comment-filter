from fastapi import FastAPI, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

from comment_filter.app.desk import Desk
from comment_filter.app.pages import render_home
from comment_filter.domain.policy import Policy
from comment_filter.store.db import Store, store_path


def create_app(desk: Desk | None = None) -> FastAPI:
    app = FastAPI()
    app.state.desk = desk if desk is not None else Desk(store=Store(store_path()))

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


def _lines(text: str) -> tuple[str, ...]:
    return tuple(line.strip() for line in text.splitlines() if line.strip())
