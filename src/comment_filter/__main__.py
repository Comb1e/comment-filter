import threading

import uvicorn

from comment_filter.app.api import create_app
from comment_filter.poll import run_forever


def main() -> None:
    app = create_app()
    threading.Thread(target=run_forever, args=(app,), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=8787)


if __name__ == "__main__":
    main()
