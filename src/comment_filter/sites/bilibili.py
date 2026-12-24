from comment_filter.sites.adapter import (
    ActionResult,
    CommentPage,
    LoginStatus,
    PageStatus,
    RemoteComment,
    SyncReport,
)

ARCHIVES_URL = "https://member.bilibili.com/x/web/archives"
REPLY_URL = "https://api.bilibili.com/x/v2/reply"
DELETE_URL = "https://api.bilibili.com/x/v2/reply/del"
BLOCK_URL = "https://api.bilibili.com/x/relation/modify"
BLACKS_URL = "https://api.bilibili.com/x/relation/blacks"

RISK_CODES = {-412, -352, -509}


class RiskControl(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _remote(aid: str, title: str, reply: dict, parent_text: str) -> RemoteComment:
    return RemoteComment(
        remote_id=f"{aid}:{reply['rpid']}",
        author_id=str(reply["mid"]),
        text=str(reply["content"]["message"]),
        work_title=title,
        parent_text=parent_text,
    )


def payload_risk(payload: dict) -> bool:
    message = str(payload.get("message", ""))
    return payload.get("code") in RISK_CODES or "风控" in message or "频繁" in message


class BilibiliAdapter:
    def __init__(self, transport, csrf: str, self_mid: str, blacklist_cap: int) -> None:
        self.transport = transport
        self.csrf = csrf
        self.self_mid = str(self_mid)
        self.blacklist_cap = blacklist_cap

    def login_status(self) -> LoginStatus:
        return LoginStatus(logged_in=False, detail="由登录壳记录")

    def sync_keywords(self, managed: list[str]) -> SyncReport:
        return SyncReport(ok=False, detail="站点没有观众侧评论屏蔽词")

    def sync_toggles(self, toggles) -> SyncReport:
        return SyncReport(ok=False, detail="不支持")

    def fetch_comments(self, cursor: str | None) -> CommentPage:
        archives = self.transport.request(
            "GET",
            ARCHIVES_URL,
            params={"status": "pubed", "pn": "1", "ps": "10", "coop": "1"},
        )
        found: list[RemoteComment] = []
        for audit in archives.get("data", {}).get("arc_audits") or []:
            archive = audit["Archive"]
            aid = str(archive["aid"])
            title = str(archive.get("title") or "")
            page = self.transport.request(
                "GET",
                REPLY_URL,
                params={"type": "1", "oid": aid, "sort": "0", "pn": "1", "ps": "20"},
            )
            for reply in page.get("data", {}).get("replies") or []:
                found.append(_remote(aid, title, reply, ""))
                parent = str(reply["content"]["message"])
                for child in reply.get("replies") or []:
                    found.append(_remote(aid, title, child, parent))
        return CommentPage(comments=tuple(found))

    def fetch_held_comments(self, cursor: str | None) -> CommentPage:
        return CommentPage(status=PageStatus.UNSUPPORTED)

    def delete_comment(self, ref: str) -> ActionResult:
        aid, rpid = ref.split(":", 1)
        payload = self.transport.request(
            "POST",
            DELETE_URL,
            form={"type": "1", "oid": aid, "rpid": rpid, "csrf": self.csrf},
        )
        return self._result(payload)

    def hide_comment(self, ref: str) -> ActionResult:
        return ActionResult(ok=False, detail="不支持")

    def block_user(self, ref: str) -> ActionResult:
        payload = self.transport.request(
            "POST",
            BLOCK_URL,
            form={"fid": ref, "act": "5", "re_src": "11", "csrf": self.csrf},
        )
        return self._result(payload)

    def blacklist_remaining(self) -> int:
        payload = self.transport.request("GET", BLACKS_URL, params={"pn": "1", "ps": "1"})
        if payload_risk(payload):
            raise RiskControl(int(payload.get("code") or 0), str(payload.get("message", "")))
        total = int(payload["data"]["total"])
        return self.blacklist_cap - total

    def _result(self, payload: dict) -> ActionResult:
        if payload_risk(payload):
            raise RiskControl(int(payload.get("code") or 0), str(payload.get("message", "")))
        return ActionResult(ok=payload.get("code") == 0, detail=str(payload.get("message", "")))
