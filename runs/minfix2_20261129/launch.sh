#!/usr/bin/env bash
# Launch strict M4 re-run 2 (2026-11-29, Grok Bot ALife Project - Andreeva). Same stages/seed as 20261129_0941.
# Survives SSH loss: everything under setsid nohup; the finisher removes HEAVY_JOB.lock when the supervisor exits.
set -eu
cd ~/Documents/ALife-Platform
[ -e runs/HEAVY_JOB.lock ] && { echo "LOCK EXISTS"; cat runs/HEAVY_JOB.lock; exit 3; }
pgrep -f "run_cell_m4_m7.py|cell_sim_supervisor.sh" >/dev/null && { echo "HEAVY JOB RUNNING"; exit 4; }
RUN=runs/cell_sim/$(date +%Y%m%d_%H%M)
[ -e "$RUN" ] && { echo "RUN DIR EXISTS $RUN"; exit 5; }
mkdir -p "$RUN"
echo "owner=Grok Bot ALife Project - Andreeva; purpose=minfix2 strict M4 re-run 2 ($RUN); since=$(date '+%F %T')" > runs/HEAVY_JOB.lock
cp runs/cell_sim/20261129_0941/rss_sampler.sh "$RUN/rss_sampler.sh"
setsid nohup tegrastats --interval 1000 --logfile "$RUN/tegrastats_m4.log" >/dev/null 2>&1 < /dev/null &
echo $! > "$RUN/tegrastats.pid"
setsid nohup ./tools/cell_sim_supervisor.sh "$RUN" --stages min_validation,fullload_v2,dt_validation,m4,p8,p7 > "$RUN/supervisor_stdout.log" 2>&1 < /dev/null &
echo $! > "$RUN/supervisor.pid"
sleep 2
setsid nohup bash "$RUN/rss_sampler.sh" "$RUN" >/dev/null 2>&1 < /dev/null &
echo $! > "$RUN/rss_sampler.pid"
SUP=$(cat "$RUN/supervisor.pid"); TEG=$(cat "$RUN/tegrastats.pid")
setsid nohup bash -c "while kill -0 $SUP 2>/dev/null; do sleep 10; done; kill $TEG 2>/dev/null; rm -f runs/HEAVY_JOB.lock; echo \"\$(date '+%F %T') finisher: lock removed, tegrastats stopped\" >> $RUN/finisher.log" >/dev/null 2>&1 < /dev/null &
echo $! > "$RUN/finisher.pid"
echo "RUN=$RUN sup=$SUP teg=$TEG rss=$(cat $RUN/rss_sampler.pid) fin=$(cat $RUN/finisher.pid)"
