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

    def test_biological_death_card_text_is_unchanged(self):
        # Lex 23:53: do not relabel or weaken the GAP_DISABLED biological-death card.
        self.assertIn(
            '<div class="disabled-box"><b>生物死亡 / Biological death：${DISABLED}</b>'
            '<span>GAP_DISABLED — syn3A 無可用死亡率實驗資料；不是「0 死亡」的測量結果，也不是永生。</span>'
            '<span class="muted">No usable syn3A mortality data; not a measured zero.</span></div>',
            self.js)

    def test_artificial_death_card_exists_below_existing_charts(self):
        self.assertIn('function artificialRuleOn(ps)', self.js)
        self.assertIn('art.enabled === true && art.classification === "ARTIFICIAL_TEST_RULE"', self.js)
        self.assertIn('class="panel artificial-death-card"', self.js)
        # Card is the last panel inside .charts, so it sits under the existing four.
        i_bio = self.js.index("生物死亡 / Biological death")
        i_art = self.js.index('class="panel artificial-death-card"')
        self.assertGreater(i_art, i_bio)
        self.assertIn(".artificial-death-card{grid-column:1/-1", self.css)
        self.assertIn("overflow-wrap:anywhere", self.css[self.css.index(".artificial-death-card"):self.css.index(".artificial-death-card")+400])

    def test_artificial_death_off_says_not_enabled_and_does_not_draw_a_zero_curve(self):
        self.assertIn("本輪未開啟 / not enabled this run", self.js)
        # The cumulative chart is only created when the rule is on.
        self.assertIn('if (artOn) chart($("#cArt")', self.js)
        self.assertIn('ser(rows, "simulated_deaths_total"', self.js)
        # OFF must not be phrased as a measured zero.
        off = self.js[self.js.index("本輪未開啟"):self.js.index("本輪未開啟")+400]
        self.assertIn("不是測到 0", off)

    def test_artificial_death_on_draws_cumulative_simulated_deaths(self):
        self.assertIn(
            'chart($("#cArt"), [ser(rows, "simulated_deaths_total", "模擬死亡 simulated_deaths_total", "#e3b341")]',
            self.js)
        self.assertIn("人工死亡累計 / Artificial simulated deaths (cumulative)", self.js)
        chunk = self.js[self.js.index('chart($("#cArt")'):]
        self.assertIn('xlabel: "模擬時間 h"', chunk[:400])


    def test_events_tab_lists_artificial_death_fields(self):
        self.assertIn("function artDeathFields(e, metric)", self.js)
        self.assertIn("function artDeathDetailRow(e, metric)", self.js)
        self.assertIn('class="art-death-summary"', self.js)
        # Total comes from the pinned snapshot ledger, not a page-local count.
        self.assertIn("Artificial deaths (pinned snapshot)", self.js)
        self.assertIn("帳本 simulated_deaths_total", self.js)
        self.assertIn("本輪未開啟 / not enabled this run", self.js)
        # Per-event fields Lex asked for; missing ones are labelled 無資料, never invented.
        for token in ("tick ", "模擬時間 ", "個體 id ", "cause ", "hazard ", "第幾次／累計 ", "死後 alive："):
            self.assertIn(token, self.js, token)
        self.assertIn("死後 alive：${esc(d.aliveAfter)}（事件與該提交帳本皆無此欄，不推算）", self.js)
        self.assertIn('aliveAfter: "無資料"', self.js)
        # Ordinal is taken from the commit ledger only when uniquely determined (delta === 1).
        self.assertIn("delta === 1", self.js)
        self.assertIn("事件本身無序號", self.js)
        self.assertIn(".art-death-detail{overflow-wrap:anywhere", self.css)

    def test_events_tab_does_not_invent_alive_or_page_local_counts(self):
        # Must not increment a running counter over the current page and call it 第幾次.
        self.assertNotIn("let artCount", self.js)
        self.assertNotIn("artCount++", self.js)
        self.assertNotIn("deaths_so_far", self.js)



if __name__ == "__main__":
    unittest.main()
