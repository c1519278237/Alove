"""Read-only layout QA for the first home-page review."""
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
out = root / "qa" / "portal-home-review"
out.mkdir(parents=True, exist_ok=True)
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("http://127.0.0.1:8018", wait_until="networkidle")
    page.wait_for_timeout(1600)
    page.screenshot(path=str(out / "home-first-screen.png"))
    page.screenshot(path=str(out / "home-desktop.png"), full_page=True)
    assert page.locator("h1").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#mode").click()
    assert page.locator("body").evaluate("e => e.classList.contains('elder-mode')")
    page.screenshot(path=str(out / "home-elder.png"))
    page.locator("#mode").click()
    page.locator("[data-story='0']").click()
    assert page.locator("#modal").is_visible()
    page.locator(".dialog-close").click()
    page.locator("#account").click()
    assert page.locator("#phone").is_visible()
    page.locator(".dialog-close").click()
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("http://127.0.0.1:8018", wait_until="networkidle")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(out / "home-mobile.png"), full_page=True)
    icon_page = browser.new_page(viewport={"width": 256, "height": 256}, device_scale_factor=1)
    icon_page.set_content('<style>html,body{margin:0;width:256px;height:256px;background:transparent}img{width:256px;height:256px}</style><img src="http://127.0.0.1:8018/assets/logo.svg">')
    icon_page.locator("img").wait_for()
    icon_page.wait_for_timeout(300)
    icon_path = out / "logo-256.png"
    icon_page.screenshot(path=str(icon_path), omit_background=True)
    from PIL import Image
    Image.open(icon_path).save(out / "guiyin.ico", sizes=[(16, 16), (32, 32), (48, 48), (128, 128), (256, 256)])
    browser.close()
assert not errors, errors
print(json.dumps({"javascript_errors": errors, "layout": "desktop/mobile/elder checked", "screenshots": str(out)}, ensure_ascii=False))
