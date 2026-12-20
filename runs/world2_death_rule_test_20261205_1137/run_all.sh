#!/bin/bash
# ALife Project - Andreeva: isolated artificial-death-rule checks; outputs only under runs/world2_death_rule_test_20261205_1137
cd ~/Documents/ALife-Platform
PY=.venv/bin/python
T=runs/world2_death_rule_test_20261205_1137
D=$T/ab_runs
mkdir -p $D
date -Is > $T/started_at.txt
$PY tools/world2_artificial_death_check.py run --tree $T/baseline_tree --out $D --ticks 3000 --label baseline > $T/log_baseline.txt 2>&1; echo "baseline exit $?" >> $T/log_all.txt
$PY tools/world2_artificial_death_check.py run --tree $PWD --out $D --ticks 3000 --label ruleoff > $T/log_ruleoff.txt 2>&1; echo "ruleoff exit $?" >> $T/log_all.txt
B=$(ls -d $D/*_baseline_*/canonical_summary.json); O=$(ls -d $D/*_ruleoff_*/canonical_summary.json)
$PY tools/world2_artificial_death_check.py compare $B $O > $T/compare_off_vs_baseline.json 2>&1; echo "compare exit $?" >> $T/log_all.txt
$PY -m world2.run --tag ruleon --ticks 3000 --period-s 0 --runs-root $T/on_runs --artificial-death-test-rule-hazard-per-s 5e-5 > $T/log_ruleon_cli.txt 2>&1; echo "ruleon_cli exit $?" >> $T/log_all.txt
R=$(ls -d $T/on_runs/*_ruleon_*)
$PY tools/world2_artificial_death_check.py inspect $R --out $T/ruleon_inspect.json > $T/log_ruleon_inspect.txt 2>&1; echo "inspect exit $?" >> $T/log_all.txt
date -Is > $T/finished_at.txt
echo DONE >> $T/log_all.txt
