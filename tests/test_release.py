"""The release tools, offline: the page's header rule goes last in the site's _headers and replaces an older one, the
cache rule is read the way the live check reads it, and a preview or a stand-in build never goes live. tools/ never
ships, so a clean clone of the public repo skips these."""
import importlib.util
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def load(name, rel):
    path = HERE.joinpath(*rel.split("/"))
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gl = load("tools_go_live_test", "tools/go_live.py")


@unittest.skipIf(gl is None, "tools/ never ships")
class GoLive(unittest.TestCase):
    def test_the_rule_goes_last_and_replaces_an_older_one(self):
        site = "/*\n  Content-Security-Policy: default-src 'self'\n  Cache-Control: public, max-age=31536000, immutable\n"
        once = gl.with_rule(site)
        self.assertTrue(once.startswith(site.rstrip("\n")))
        self.assertTrue(once.endswith(gl.rule()))
        self.assertEqual(gl.with_rule(once), once)
        older = site + f"\n/{gl.FOLDER}/*\n  Content-Security-Policy: default-src 'none'\n"
        self.assertEqual(gl.with_rule(older).count(f"/{gl.FOLDER}/*"), 1)
        self.assertIn(gl.POLICY, gl.with_rule(older))

    def test_the_cache_rule_is_read_like_the_live_check(self):
        self.assertEqual(gl.cache_kept([gl.CACHE]), 0)
        self.assertIsNone(gl.cache_kept(["public, max-age=31536000, immutable"]))
        self.assertIsNone(gl.cache_kept([gl.CACHE, gl.CACHE]))

    def test_the_policy_allows_only_the_page_itself(self):
        for part in ("default-src 'none'", "script-src 'self'", "style-src 'self'", "font-src 'self'"):
            self.assertIn(part, gl.POLICY)
        self.assertNotIn("unsafe", gl.POLICY)
        self.assertEqual(gl.FOLDER, "account-signals")
        self.assertEqual(set(gl.SHIPS), {"index.html", "app.css", "app.js", "scoring.js", "route.js", "claims.js",
                                         "data.js", "code.js", "favicon.svg"})

    # 12/8: the website and GitHub hold the same page. GitHub gets the export only when the export's page is the build's.
    def test_differences_names_each_file_that_differs(self):
        self.assertEqual(gl.differences({"a": b"1", "b": b"2"}, {"a": b"1", "b": b"3", "c": b"4"}), ["b", "c"])
        self.assertEqual(gl.differences({"a": b"1"}, {"a": b"1"}), [])

    def test_github_stops_when_the_exports_page_isnt_the_builds(self):
        import tempfile
        from unittest import mock
        scratch = HERE.joinpath(".cache", "tmp")
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(scratch)) as tmp:
            built, export = Path(tmp, "site"), Path(tmp, "export")
            for d in (built, export.joinpath("site")):
                d.mkdir(parents=True)
                for name in gl.SHIPS:
                    d.joinpath(name).write_text("same", encoding="utf-8")
            export.joinpath(".git").mkdir()
            export.joinpath("site", "data.js").write_text("built another day", encoding="utf-8")
            with mock.patch.object(gl, "SITE", built), mock.patch.object(gl, "EXPORT", export), \
                    mock.patch.object(gl, "github_identity") as who:
                with self.assertRaises(SystemExit) as e:
                    gl.github(None)
            self.assertIn("data.js", str(e.exception))
            who.assert_not_called()


    # 12/8: the release stages into a worktree of the website repo, the way the other seven pages do.
    def test_website_names_another_checkout_of_the_website_repo(self):
        from unittest import mock
        before, other = gl.WEBSITE, HERE.joinpath(".cache", "website-worktree")
        try:
            with mock.patch.object(gl, "page_files", return_value={}), mock.patch.object(gl, "check_site") as check:
                gl.main(["check-site", "--at", "http://localhost:8788/account-signals/", "--website", str(other)])
            self.assertEqual(gl.WEBSITE, other)
            check.assert_called_once()
        finally:
            gl.WEBSITE = before


ep = load("tools_export_public_test", "tools/export_public.py")


@unittest.skipIf(ep is None, "tools/ never ships")
class Export(unittest.TestCase):
    def test_the_config_ships_only_the_rows_of_the_boards_read(self):
        """12/8: a company the exclusion list drops after the read keeps its row in config/domains.csv and
        config/sec_identities.csv on this machine, and the export ships only the rows of the boards the snapshot read."""
        import tempfile
        scratch = HERE.joinpath(".cache", "tmp")
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(scratch)) as tmp:
            path = Path(tmp).joinpath("domains.csv")
            path.write_text("# A comment, kept.\ncompany,domain\nWobbleton Freight,wobbleton.example\n"
                            "\"Grindlewick, Health\",grindlewick.example\n", encoding="utf-8")
            self.assertEqual(ep.read_rows(path, {"Wobbleton Freight"}), 1)
            self.assertEqual(path.read_text(encoding="utf-8"),
                             "# A comment, kept.\ncompany,domain\nWobbleton Freight,wobbleton.example\n")
            self.assertEqual(ep.read_rows(path, {"Wobbleton Freight"}), 0)

    def test_every_per_company_config_file_is_filtered(self):
        # 12/13: config/board_links.csv names companies too, so it ships only the rows of the boards read.
        self.assertEqual(sorted(ep.READ_ROWS), ["board_links.csv", "domains.csv", "sec_identities.csv"])


if __name__ == "__main__":
    unittest.main()
