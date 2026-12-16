"""Script to export HTML banner concepts to high-res PNGs via Playwright."""

from pathlib import Path
from playwright.sync_api import sync_playwright

def export_banners():
    html_path = Path("assets/banners/frs-studio/index.html").resolve()
    out_dir = Path("assets/banners/frs-studio")

    print(f"Loading {html_path.as_uri()}...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 2100, "height": 3200})
        page.goto(html_path.as_uri(), wait_until="networkidle")
        
        # Wait for web fonts (Inter, Space Grotesk, JetBrains Mono) to fully load
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(1000)

        concepts = [
            ("banner-concept-1", out_dir / "kinetic-wireframe-1920x720.png"),
            ("banner-concept-2", out_dir / "swiss-matrix-1920x720.png"),
            ("banner-concept-3", out_dir / "minimal-hud-1920x720.png"),
        ]

        for elem_id, out_file in concepts:
            locator = page.locator(f"#{elem_id}")
            locator.screenshot(path=str(out_file))
            size_kb = out_file.stat().st_size / 1024
            print(f"Exported {out_file.name} ({size_kb:.1f} KB)")

        browser.close()
    print("SUCCESS: All 3 banners exported successfully.")

if __name__ == "__main__":
    export_banners()

