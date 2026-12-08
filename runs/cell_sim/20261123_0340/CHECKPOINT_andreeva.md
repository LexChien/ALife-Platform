# Checkpoint (Grok Bot ALife Project - Andreeva) 2026-11-23 05:07 Asia/Taipei
ZH/EN 中途結果（報告以 cell/report.py 從原始 JSONL 重算）/ interim results recomputed by cell/report.py from raw JSONL
- M4 PASS: 1024 lineages x 12 gens, 12288 divisions, 0 deaths; vol dev p95 0.0446; site offset p95 0.0223; Min period median 39.7 s; doubling median per gen 6286.5-6311 s; 20 cells needed Min retry
- M5 PASS: 192 founders depth 5, 12096 records, 11904/11904 relations valid; mutation 0.050424 vs 0.05 (0.85%); protein fold median 2.0008 (p5-p95 1.963-2.040); doubling median per gen 6300-6317 s
- P8 PASS: 5184 cells; deaths only at starvation >=60 s; 0 revivals; 0 control deaths
- P7 MEASURED: glucose 1->0.5 at 13000 s; doubling 6306->6304 s (no response; glycolysis surplus, ATP pool-capped) -> open item
- dt PASS 0.048%; fullload_v2 32768 cells 55.9 s (585.7 cells/s), GPU mem 80.9 MB
- M6 running since 05:00:38, ~6 s/generation; watch: mu=0 ancestral doubling drifts 6315->6383 (control) over 30 gens
