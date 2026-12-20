"""Observer page layout guards (Andreeva 2026-12-05, Lex 20:09/20:10 「Ui 調整 遮住文字」).

Static checks on web/world2_observer: no truncated state_hash, organism/lineage ids rendered whole through
the monospace nowrap cell, value cells wrap, the commit table uses a fixed layout, the side-by-side
grids give minmax(0, …) tracks and collapse to one column on narrow viewports. Visual proof is in the
before/after headless screenshots referenced by the UI log; these tests keep the rules from regressing.
"""
from pathlib import Path
import re
import unittest

PAGE = Path(__file__).resolve().parents[1] / "web" / "world2_observer"


class ObserverLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (PAGE / "app.js").read_text(encoding="utf-8")
        cls.css = (PAGE / "style.css").read_text(encoding="utf-8")

    def test_state_hash_is_full_with_tooltip(self):
        self.assertNotIn("state_hash || \"\").slice(", self.js)
        self.assertRegex(self.js, r'class="hash" title="\$\{esc\(s\.state_hash')
        self.assertRegex(self.css, r"td\.hash\{[^}]*word-break:break-all")

    def test_every_id_column_uses_the_whole_id_cell(self):
        for col in ("e.id", "e.parent_id", "e.lineage_id"):
            self.assertNotIn("<td>${esc(%s)}</td>" % col, self.js, col)
            self.assertIn("oidCell(%s)" % col, self.js)
        self.assertIn('<td class="oid" title="${esc(v)}">', self.js)
        self.assertRegex(self.css, r"\.oid\{[^}]*monospace[^}]*white-space:nowrap")

    def test_value_cells_wrap_and_commit_table_is_fixed(self):
        # break-word keeps each word's min width (wide tables scroll inside .panel on narrow screens instead of
        # being crushed to one character per line); the fixed-layout commit table may break anywhere.
        self.assertIn(".panel td,.panel th{overflow-wrap:break-word}", self.css)
        self.assertIn(".kv td{overflow-wrap:anywhere}", self.css)
        self.assertIn(".panel { overflow-x: auto; }", self.css)
        self.assertIn(".kv{table-layout:fixed}", self.css)

    def test_grids_shrink_and_collapse(self):
        self.assertIn(".grid2>*,.grid-lineage>*,.charts>*{min-width:0}", self.css)
        self.assertIn("grid-template-columns:minmax(0,2fr) minmax(0,3fr)", self.css)
        self.assertIn("minmax(min(440px,100%),1fr)", self.css)
        self.assertTrue(re.search(r"@media \(max-width:900px\)\{\.grid2\{grid-template-columns:minmax\(0,1fr\)\}\}", self.css))
        self.assertIn('class="grid-lineage"', self.js)

    def test_process_status_table_gets_the_full_row(self):
        self.assertIn('<div class="panel" style="grid-column:1/-1"><h3>過程狀態 / Process status</h3>', self.js)

    def test_header_wraps(self):
        self.assertIn("header{flex-wrap:wrap", self.css)


if __name__ == "__main__":
    unittest.main()
