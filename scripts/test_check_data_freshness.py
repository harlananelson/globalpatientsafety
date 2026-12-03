import os, tempfile, unittest, datetime as dt
import check_data_freshness as c


class Tests(unittest.TestCase):
    def test_newest_quarter_mixed_case(self):
        self.assertEqual(c.newest_quarter("faers_ascii_2025Q4.zip faers_ascii_2026q3.zip faers_xml_2027q1.zip"), "2026Q3")

    def test_empty_page_fails(self):
        with self.assertRaises(ValueError):
            c.newest_quarter("<html>blocked</html>")

    def test_local_versions(self):
        with tempfile.TemporaryDirectory() as d:
            for p in ("year=2025/quarter=4", "year=2026/quarter=2"):
                os.makedirs(os.path.join(d, p))
            self.assertEqual(c.local_quarter(d), "2026Q2")
            for n in ("RxNorm_full_12012025.zip", "RxNorm_full_04062026.zip"):
                open(os.path.join(d, n), "w").close()
            self.assertEqual(c.local_rxnorm(d), dt.date(2026, 4, 6))

    def test_one_failure_does_not_hide_updates(self):
        def bad(): raise OSError("down")
        lines, newer, failed = c.run_checks([bad, lambda: (True, "x")])
        self.assertTrue(newer and failed)
        self.assertEqual(len(lines), 2)


if __name__ == "__main__":
    unittest.main()
