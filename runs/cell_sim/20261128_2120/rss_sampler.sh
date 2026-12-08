#!/usr/bin/env bash
# Samples the summed RSS (MiB) of every process whose command line contains the run dir, every 10 s,
# until the supervisor exits. Author: Grok Bot ALife Project - Andreeva, 2026-11-28 (Asia/Taipei).
R="$1"
while pgrep -f "cell_sim_supervisor.sh $R" > /dev/null; do
  pids=$(pgrep -f "run_cell_m4_m7.py --run $R|multiprocessing" | paste -sd, -)
  rss=0
  [ -n "$pids" ] && rss=$(ps -o rss= -p "$pids" 2>/dev/null | awk '{s+=$1} END {print int(s/1024)}')
  echo "$(date '+%F %T') $rss" >> "$R/rss_tree_mib.log"
  sleep 10
done
