"""Exercise the published files against the CSVs, without a running development server."""

import csv
import os
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def records(name):
    with (ROOT / "results" / name).open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class PlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = partial(QuietHandler, directory=str(ROOT / "docs"))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.addClassCleanup(server.server_close)
        Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}/"
        playwright = cls.enterClassContext(sync_playwright())
        cls.browser = playwright.chromium.launch(channel=os.getenv("PLAYWRIGHT_CHANNEL"))
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page(has_touch=True)
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(4000)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("response", lambda r: self.errors.append(r.url) if not r.ok else None)
        self.page.goto(self.url)
        self.slider = self.page.get_by_role("slider", name="Inspections per shift")

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def text(self, key):
        return self.page.locator("#" + key).inner_text()

    def test_both_rules_at_every_limit(self):
        rows = records("budgets.csv")
        self.assertEqual([int(r["budget_per_shift"]) for r in rows], list(range(25)))
        for rule, column in (("Adjusted force", "centered_misses"), ("Raw force", "raw_misses")):
            self.page.get_by_role("radio", name=rule).check()
            self.slider.press("Home")
            for k, row in enumerate(rows):
                with self.subTest(rule=rule, slots=k):
                    if k:
                        self.slider.press("ArrowRight")
                    self.assertEqual(self.text("slots"), str(k))
                    missed = int(row[column])
                    found = int(row["defects"]) - missed
                    stats = self.page.locator(".stats dd").all_text_contents()
                    self.assertEqual(stats, [row["inspected"], str(found), str(missed), row["minimum_misses"]])
                    self.assertEqual(self.page.locator(".stack .hit").count(), found)
                    self.assertEqual(self.page.locator(".stack .miss").count(), missed)
                    self.assertEqual(self.text("random-count"), f'{float(row["uniform_misses"]):.1f}')
                    self.assertEqual(self.page.locator(".bars .active b").inner_text(), str(missed))
                    self.assertEqual(self.page.locator("#minus").is_disabled(), k == 0)
                    self.assertEqual(self.page.locator("#plus").is_disabled(), k == 24)

    def test_each_shift_with_keyboard(self):
        for rule, column in (("Adjusted force", "centered_misses"), ("Raw force", "raw_misses")):
            self.page.get_by_role("radio", name=rule).check()
            self.page.locator("#columns input").first.check()
            self.page.locator("#columns input").first.focus()
            for i, row in enumerate(records("shifts.csv")):
                if i:
                    self.page.keyboard.press("ArrowRight")
                self.assertEqual(self.text("selected"), "Shift " + row["shift"])
                missed = int(row[column])
                found = int(row["defects"]) - missed
                expected = f'{found} found · {missed} missed · {row["minimum_misses"]} unavoidable'
                self.assertEqual(self.text("details"), expected)
                self.assertEqual(self.page.locator("#columns label").nth(i).locator(".hit").count(), found)

    def test_budget_tradeoff_and_shareable_selection(self):
        self.assertIn("20 more", self.text("explanation"))
        self.page.get_by_role("button", name="Try 12 per shift").click()
        self.assertEqual(self.page.locator(".stats dd").all_text_contents(), ["288", "117", "99", "15"])
        self.assertIn("96 more checks and find 18 more defects", self.text("change"))
        self.page.get_by_role("radio", name="Raw force").check()
        self.page.locator("#next").click()
        self.assertEqual(parse_qs(urlsplit(self.page.url).query),
                         {"slots": ["12"], "rule": ["raw"], "shift": ["50"]})
        self.page.goto(self.page.url)
        self.assertEqual(self.text("missed"), "131")
        self.assertEqual(self.text("selected"), "Shift 50")
        self.page.get_by_role("button", name="Back to 8 per shift").click()
        self.assertEqual(self.text("missed"), "140")

    def test_unknown_settings_fall_back_to_the_default_example(self):
        self.page.goto(self.url + "?slots=-1&rule=logistic&shift=1")
        self.assertEqual(self.text("selected"), "Shift 49")
        self.assertEqual(self.text("slots"), "8")
        self.assertEqual(self.text("missed"), "117")

    def test_touch_controls_at_small_widths_and_layout_boundaries(self):
        for width in [320, 375, 390, 660, 661, 768, 920, 921, 1061, 1440]:
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 800})
                self.page.locator("#plus").tap()
                self.assertEqual(self.text("slots"), "9")
                self.page.locator("#minus").tap()
                self.page.get_by_role("radio", name="Shift 61,").tap()
                self.assertEqual(self.text("selected"), "Shift 61")
                self.page.locator("#prev").tap()
                self.assertEqual(self.text("selected"), "Shift 60")
                self.assertLessEqual(self.page.locator("body").evaluate("el => el.scrollWidth"), width)
                self.assertTrue(self.page.locator("img").evaluate_all("imgs => imgs.every(i => i.naturalWidth > 0)"))


if __name__ == "__main__":
    unittest.main()
