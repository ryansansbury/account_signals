"""The page builds and reads every word from WORDS.md, and the never list and the other demos' names stay out of what
ships."""
import re
import tempfile
import unittest
from pathlib import Path

import build
from app import bundle, never, page, words

HERE = Path(__file__).resolve().parent.parent


class Build(unittest.TestCase):
    def test_the_page_builds_from_words(self):
        # Before the scored run nothing matches today's prompt, so the click-through gets the stand-in's briefs.
        args = ["--quiet"] if bundle.scored_records() else ["--stand-in", "--quiet"]
        self.assertEqual(build.main(args), 0)
        html = HERE.joinpath("site", "index.html").read_text(encoding="utf-8")
        w = words.load()
        self.assertIn(f"<title>{w['page.title']}</title>", html)
        for name in ("data.js", "code.js"):
            self.assertTrue(HERE.joinpath("site", name).exists())
        # 12/8: the page shows the plain name of a consolidated city and keeps the census name for matching only.
        data = HERE.joinpath("site", "data.js").read_text(encoding="utf-8")
        for census in ("Nashville-Davidson", "Lexington-Fayette", "Athens-Clarke", "Augusta-Richmond",
                       "Urban Honolulu"):
            self.assertNotIn(f'"{census}', data)
        self.assertIn('["Nashville","TN"', data)

    def test_the_page_carries_briefs_only_for_ranked_accounts(self):
        """12/8: a brief recorded before the exclusion list dropped its account from the ranking stays on disk, and the
        page leaves it out the way the export does. A ranked account's brief still goes in."""
        import json
        ranked = {a["account"] for a in json.loads(HERE.joinpath("data", "out", "ranking.json").read_text(
            encoding="utf-8"))["accounts"]}
        real = [r for r in bundle.scored_records() if r["account"] in ranked]
        if not real:
            self.skipTest("no scored brief matches today's prompt")
        kept = real[0]
        scratch = HERE.joinpath(".cache", "tmp")
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(scratch)) as tmp:
            runs = Path(tmp)
            runs.joinpath("judge").mkdir()
            for folder, rec in (("kept", kept), ("wobbleton-freight", dict(kept, account="Wobbleton Freight"))):
                runs.joinpath("brief", folder).mkdir(parents=True)
                runs.joinpath("brief", folder, kept["model"] + ".json").write_text(json.dumps(rec), encoding="utf-8")
            data = bundle.build(words=words.load(), runs=runs)
        self.assertEqual(sorted(data["briefs"]), [kept["account"]])
        self.assertEqual(sorted(data["sources"]), [kept["account"]])

    def test_the_page_and_the_second_read_carry_only_the_snapshots_read(self):
        """12/13: a fresh read writes the top accounts' briefs again, and an account that fell out of the top keeps its
        earlier brief on disk, written from postings that may be gone. The page, the export and the second read take a
        ranked account's brief and its judgments only from the read the snapshot holds. The earlier read's records go
        to data/ai_runs/archive/read-<day>/, as November 9's did."""
        import json
        from agents import judge
        read_on = json.loads(HERE.joinpath("data", "snapshot", "stats.json").read_text(encoding="utf-8"))["read_on"]
        ranked = {a["account"] for a in json.loads(HERE.joinpath("data", "out", "ranking.json").read_text(
            encoding="utf-8"))["accounts"]}
        old = [r for r in bundle.scored_records() if r["account"] in ranked and r.get("read_on") != read_on]
        self.assertEqual(len(old), 0, f"{len(old)} scored brief(s) from a read before {read_on}")
        stale = 0
        base = HERE.joinpath("data", "ai_runs", "judge")
        for p in base.rglob("*.json") if base.exists() else []:
            rec = json.loads(p.read_text(encoding="utf-8"))
            if (rec["account"] in ranked and rec.get("judge_prompt_hash") == judge.prompt_hash()
                    and rec.get("read_on") != read_on):
                stale += 1
        self.assertEqual(stale, 0, f"{stale} judgment(s) from a read before {read_on}")

    def test_no_inline_style_or_script_and_nothing_from_another_site(self):
        html = page.render(words.load())
        self.assertNotIn(" style=", html)
        self.assertNotRegex(html, r"<script[^>]*>[^<]")
        self.assertNotRegex(html, r"src=['\"](https?:)?//")
        # The frame links only to its own canonical address, which a link preview reads, and from the footer to the
        # site's homepage and the code (12/8: it was the one demo with no way back). Only the postings and boards the
        # script fills in leave it otherwise.
        self.assertEqual(re.findall(r"href=['\"](https?://[^'\"]+)", html), [page.LIVE, page.HOME, page.CODE])
        self.assertEqual(page.CODE, "https://github.com/ryansansbury/account_signals")
        foot = html[html.index("<footer"):html.index("</footer>")]
        self.assertIn(f"<a href='{page.HOME}'>ryansansbury.com</a>", foot)
        self.assertIn(f">{words.load()['page.code']}</a>", foot)
        self.assertIn(f"<meta property='og:image' content='{page.SHARE}'>", html)

    def test_the_footer_is_only_its_links(self):
        """12/13: the footer's note came off. It holds the two links and nothing else, and the one sentence worth
        keeping (no company here is affiliated with the page) went to How it works, where the sources are."""
        w = words.load()
        html = page.render(w)
        foot = html[html.index("<footer"):html.index("</footer>")]
        self.assertEqual(re.findall(r"<p\b[^>]*>", foot), ["<p class='links'>"])
        self.assertNotIn("page.footer", w)
        self.assertIn("None of these companies is affiliated with this page or endorses it.", w["ui.how.sources.text"])

    def test_links_inside_a_line_of_text_are_underlined(self):
        """12/13: a link inside a line of text (the account's link to its board, a source's or a signal's link to its
        posting) carries an underline, so it doesn't rest on its orange alone (WCAG 1.4.1, axe's link-in-text-block).
        The fresh read's top account showed five such links on a phone, where the live page's showed one."""
        css = re.sub(r"/\*.*?\*/", "", HERE.joinpath("site", "app.css").read_text(encoding="utf-8"), flags=re.S)
        under = set()
        for sel, body in re.findall(r"([^{}]+)\{([^}]*)\}", css):
            if re.search(r"text-decoration:\s*underline", body) and ":hover" not in sel:
                under.update(s.strip() for s in sel.split(","))
        for want in (".facts a", ".src .meta a", ".row .what small a"):
            self.assertIn(want, under)

    def test_a_board_that_sends_visitors_to_a_dead_page_gets_a_link_that_opens(self):
        """12/13: one account's public Greenhouse board sends visitors on to its company's careers page, and that page
        answers 404 in Chrome. config/board_links.csv names the board, and the page links Greenhouse's embedded board
        for the same token, which opens with the jobs. The read and the ranking keep the board as read, and a row
        changes the link only while the ranking's board is the one the row names."""
        import csv
        import json
        path = HERE.joinpath("config", "board_links.csv")
        with path.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(ln for ln in f if not ln.startswith("#")))
        self.assertTrue(rows)
        for r in rows:
            token = r["board"].rsplit("/", 1)[1]
            self.assertEqual(r["board"], "https://job-boards.greenhouse.io/" + token)
            self.assertEqual(r["link"], "https://boards.greenhouse.io/embed/job_board?for=" + token)
            self.assertRegex(r["checked"], r"^\d{4}-\d{2}-\d{2}$")
        links = bundle.board_links()
        self.assertEqual(links, {(r["company"], r["board"]): r["link"] for r in rows})
        ranking = json.loads(HERE.joinpath("data", "out", "ranking.json").read_text(encoding="utf-8"))["accounts"]
        shown = {a["name"]: a["board"] for a in bundle.build(words=words.load())["accounts"]}
        for a in ranking:
            want = links.get((a["account"], a["board"]), a["board"])
            self.assertEqual(shown[a["account"]], want)
        # A row for a board the ranking no longer holds changes nothing.
        moved = {(name, board + "-old"): link for (name, board), link in links.items()}
        self.assertEqual(bundle.board_link(moved, ranking[0]["account"], ranking[0]["board"]), ranking[0]["board"])

    def test_a_phone_hides_the_footer(self):
        """12/13: on a phone the tab bar sits at the very bottom with no footer under it. The footer's own rule
        (footer.foot) outranks a plain .foot, so the phone's rule has to name footer.foot to win."""
        css = HERE.joinpath("site", "app.css").read_text(encoding="utf-8")
        start = css.index("@media (max-width: 720px)")
        phone = css[css.index("{", start) + 1:css.index("\n}\n", start)]
        hidden = [sel.strip() for sel, body in re.findall(r"([^{}]+)\{([^}]*)\}", phone)
                  if re.search(r"display:\s*none", body)]
        self.assertTrue(any("footer.foot" in [s.strip() for s in sel.split(",")] for sel in hidden), hidden)

    def test_a_missing_word_fails_loudly(self):
        with self.assertRaises(words.MissingWord):
            words.Words({}, {})["page.title"]

    def test_the_foreign_list_catches_another_demos_name(self):
        scratch = HERE.joinpath(".cache", "tmp")
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as d:
            f = Path(d, "x.txt")
            f.write_text("A note about Zephyrine Sensors and its alerts.", encoding="utf-8")
            self.assertTrue(any("another demo" in p for p in never.scan([f], never_words=(), foreign_words=("zephyrine",))))
            self.assertEqual(never.scan([f], never_words=(), foreign_words=("quillon",)), [])

    def test_the_private_lists_load_when_present(self):
        # Both lists stay private, so a clean clone of the public repo has neither and skips this.
        if not HERE.joinpath("config", "foreign_words.txt").exists():
            self.skipTest("the foreign list never ships")
        self.assertGreater(len(never.foreign()), 50)
        if HERE.joinpath("tools", "lint_copy.py").exists():
            self.assertGreater(len(never.words()), 5)

    def test_whole_words_only(self):
        self.assertEqual(never.hits("a category of cats", ["cat"]), [])
        self.assertEqual(never.hits("the cat sat", ["cat"]), ["cat"])
        self.assertTrue(never.clean("a category of cats", never_words=("cat",), foreign_words=()))


if __name__ == "__main__":
    unittest.main()
