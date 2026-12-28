"""Record the README demo GIF: start the app, tour the four tabs, save docs/img/demo.gif.

Needs the dev tools (`pip install -r requirements-dev.txt` and `playwright install chromium`).
Uses only the free, pre-generated examples: no Claude call, no cost.
"""
from __future__ import annotations

import argparse
import io
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "img" / "demo.gif"
VIEWPORT = {"width": 1280, "height": 800}
GIF_WIDTH = 960


def wait_for_server(url: str, timeout: float = 90) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"{url}/_stcore/health", timeout=2)
            return
        except OSError:
            time.sleep(1)
    raise RuntimeError(f"App did not start at {url}")


def settle(page: Page, seconds: float = 2.5) -> None:
    """Let Streamlit finish its rerun and Plotly finish drawing."""
    page.wait_for_timeout(500)
    page.wait_for_function("!document.querySelector('[data-testid=stStatusWidget]')",
                           timeout=120_000)
    page.wait_for_timeout(seconds * 1000)


def scroll(page: Page, pixels: int) -> None:
    page.mouse.move(800, 500)
    page.mouse.wheel(0, pixels)
    page.wait_for_timeout(800)


def tour(page: Page) -> list[tuple[bytes, float]]:
    """Return (screenshot, seconds on screen) for each frame."""
    frames: list[tuple[bytes, float]] = []

    def snap(hold: float) -> None:
        frames.append((page.screenshot(), hold))

    page.get_by_text("Portfolio health").first.wait_for(timeout=120_000)
    settle(page, 4)
    snap(3.5)
    box = page.locator(".js-plotly-plot .point").nth(4).bounding_box()  # tooltip on a bubble
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_timeout(800)
    snap(2.5)

    page.get_by_role("tab", name="Early warning").click()
    settle(page)
    snap(2.5)
    page.locator("[data-testid=stButtonGroup]").get_by_text("PRG-EMB", exact=True).click()
    settle(page)
    snap(3.0)

    page.get_by_role("tab", name="Ask the lessons").click()
    settle(page)
    snap(3.5)
    scroll(page, 350)
    snap(2.5)

    page.get_by_role("tab", name="Steering brief").click()
    settle(page)
    page.get_by_role("tab", name="Steering brief").scroll_into_view_if_needed()
    snap(2.5)
    page.locator("[data-testid=stSelectbox]").last.click()
    page.get_by_role("option", name="Ember (PRG-EMB)").click()
    settle(page)
    snap(2.5)
    scroll(page, 700)
    snap(3.5)
    return frames


def to_gif(frames: list[tuple[bytes, float]], out: Path) -> None:
    images = []
    for png, _ in frames:
        img = Image.open(io.BytesIO(png)).convert("RGB")
        img = img.resize((GIF_WIDTH, round(img.height * GIF_WIDTH / img.width)),
                         Image.Resampling.LANCZOS)
        images.append(img.quantize(colors=128, method=Image.Quantize.MEDIANCUT,
                                   dither=Image.Dither.NONE))
    out.parent.mkdir(parents=True, exist_ok=True)
    images[0].save(out, save_all=True, append_images=images[1:], loop=0, optimize=True,
                   duration=[round(hold * 1000) for _, hold in frames])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8600)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()

    url = f"http://localhost:{args.port}"
    server = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(ROOT / "app" / "streamlit_app.py"),
         "--server.headless", "true", "--server.port", str(args.port)],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env={**os.environ, "APP_PASSWORD": ""})  # examples only, never live AI
    try:
        wait_for_server(url)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport=VIEWPORT, device_scale_factor=1)
            page.goto(url)
            frames = tour(page)
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)

    to_gif(frames, args.out)
    total = sum(hold for _, hold in frames)
    size = args.out.stat().st_size / 1e6
    print(f"Wrote {args.out.relative_to(ROOT)}: {len(frames)} frames, {total:.0f} s, {size:.1f} MB")


if __name__ == "__main__":
    main()
