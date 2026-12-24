def enforce_danger(logged_in: bool, adapter, ref: str) -> None:
    if not logged_in:
        return
    adapter.delete_comment(ref)
    adapter.block_user(ref)
