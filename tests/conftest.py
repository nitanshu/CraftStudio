"""Shared pytest fixtures for CraftStudio API & Capybara-style Playwright E2E specs."""
import os
import threading
import time
import urllib.request

import pytest


def _pick_free_port() -> int:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="session")
def live_server_url():
    """Spin up a real FastAPI/uvicorn instance on an ephemeral port for browser E2E specs."""
    import uvicorn
    from app import app

    port = _pick_free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 15.0
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=1.0) as r:
                if r.status == 200:
                    break
        except Exception:
            time.sleep(0.1)
    yield base_url
    server.should_exit = True
    thread.join(timeout=5.0)


@pytest.fixture()
def browser_page(live_server_url):
    """Capybara-style Playwright Chromium page capturing console/page errors automatically."""
    from playwright.sync_api import sync_playwright

    chrome_path = "/usr/bin/google-chrome"
    launch_kwargs = {"headless": True}
    if os.path.exists(chrome_path):
        launch_kwargs["executable_path"] = chrome_path

    with sync_playwright() as pw:
        browser = pw.chromium.launch(**launch_kwargs)
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        page_errors = []
        failed_requests = []
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on("response", lambda resp: failed_requests.append(f"{resp.status} {resp.url}") if resp.status >= 500 else None)
        page._craft_errors = page_errors  # type: ignore[attr-defined]
        page._craft_failed_requests = failed_requests  # type: ignore[attr-defined]
        page._craft_base_url = live_server_url  # type: ignore[attr-defined]
        try:
            yield page
        finally:
            browser.close()
