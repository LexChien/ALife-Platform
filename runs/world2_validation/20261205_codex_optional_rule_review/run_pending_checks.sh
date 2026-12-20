#!/bin/sh
# Run on the Jetson from its ALife-Platform root after the author's batch releases the shared lock.
set -euC
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=.
dir=runs/world2_validation/20261205_codex_optional_rule_review
test -f runs/world2_death_rule_test_20261205_1137/finished_at.txt
test ! -e runs/HEAVY_JOB.lock
for label in off on; do
    case "$label" in
        off) set -- --config "$dir/fixture/configs/world2/explicit_off.json" ;;
        on) set -- --artificial-death-test-rule-hazard-per-s 0.001 ;;
    esac
    .venv/bin/python -B -m world2.run --ticks 64 --period-s 0 --tag "$label" --runs-root "$dir/cli_runs" "$@" > "$dir/${label}_verified.stdout" 2> "$dir/${label}_verified.stderr"
done
.venv/bin/python -B "$dir/audit.py" default off on > "$dir/independent.json"
.venv/bin/python -B "$dir/verify_journal.py" default off on > "$dir/journals.json"
