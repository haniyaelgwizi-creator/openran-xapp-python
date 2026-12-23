"""Browser integration test for both native Grafana panels."""
import os
import re

from playwright.sync_api import sync_playwright


def main():
    base = "http://localhost:" + os.environ.get("WEB_PORT", "8080")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(base, wait_until="domcontentloaded", timeout=30000)
            grafana = page.frame_locator("#grafana-frame")
            grafana.get_by_text("Historique de la charge (%)", exact=True).wait_for(timeout=90000)
            grafana.get_by_text("Charge des cellules et handovers", exact=True).first.wait_for()
            for label in ["Cellule A", "Cellule B", "Cellule C", "Cellule D"]:
                grafana.get_by_text(label, exact=True).first.wait_for(timeout=30000)
            # Native Canvas field values must actually render from Prometheus.
            grafana.get_by_text(r"Trafic : 5 s", exact=False).first.wait_for(timeout=30000)
            grafana.get_by_text(" / 50 UE", exact=False).first.wait_for(timeout=30000)
            assert grafana.locator('iframe[src="/topology"]').count() == 0
            # At least one genuine handover should be displayed by value mappings.
            grafana.get_by_text(
                re.compile(r"[ABCD] → [ABCD] · (?:[1-9]|10) UE")
            ).first.wait_for(timeout=60000)
            print("OK : Canvas natif, données Prometheus, handover et graphique visibles.")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
