"""Screenshots of the Zensical docs, built with this UI, for VisualCI.

Serves a built site (the first argument, default "site"), then takes a
full-page screenshot of a set of docs pages and one of the search results, in
light and dark mode, into $VISUALCI_OUT. Requests to other hosts are blocked,
so every run sees the same page.
"""

import functools
import http.server
import os
import pathlib
import sys
import threading

from playwright.sync_api import sync_playwright

SITE = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "site").resolve()
OUT = pathlib.Path(os.environ.get("VISUALCI_OUT", "visualci-out")).resolve()

PAGES = [
    "",
    "get-started/",
    "customization/",
    "setup/colors/",
    "setup/navigation/",
    "authoring/admonitions/",
    "authoring/code-blocks/",
    "authoring/content-tabs/",
    "authoring/data-tables/",
    "usage/cli/",
]
QUERY = "navigation"


def settle(page):
    page.evaluate(
        """async () => {
            for (const img of document.images) img.loading = "eager";
            await Promise.all([...document.images].map((img) => img.decode().catch(() => {})));
            await document.fonts.ready;
        }"""
    )
    page.wait_for_timeout(300)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/"

    def route(route):
        if route.request.url.startswith(base):
            route.continue_()
        else:
            route.abort()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for scheme in ("light", "dark"):
            context = browser.new_context(
                viewport={"width": 1280, "height": 800},
                color_scheme=scheme,
                reduced_motion="reduce",
            )
            context.route("**/*", route)
            page = context.new_page()
            for path in PAGES:
                page.goto(base + path, wait_until="networkidle")
                settle(page)
                name = path.strip("/").replace("/", "_") or "index"
                page.screenshot(path=OUT / f"{name}-{scheme}.png", full_page=True, animations="disabled")

            # Search results, with their breadcrumbs.
            page.goto(base + "get-started/", wait_until="networkidle")
            settle(page)
            page.keyboard.press("/")
            page.keyboard.type(QUERY, delay=50)
            page.wait_for_timeout(2000)
            # Only the dialog: the blurred page behind it can differ by a few
            # pixels between runs.
            page.screenshot(
                path=OUT / f"search-{scheme}.png",
                animations="disabled",
                clip={"x": 270, "y": 110, "width": 740, "height": 580},
            )
            context.close()
        browser.close()
    server.shutdown()


if __name__ == "__main__":
    main()
