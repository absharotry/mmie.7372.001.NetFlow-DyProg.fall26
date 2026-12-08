#!/bin/bash
# CS3 Mac run: SSP vs capacity scaling on all six datasets, 3 repetitions, three lanes in parallel.
#   bash run_on_mac.sh          set up Python, start the three lanes in the background, then watch
#   bash run_on_mac.sh launch   same, but return right after starting (no watching)
#   bash run_on_mac.sh watch    status every 60 s (Ctrl-C stops watching, not the run)
#   bash run_on_mac.sh status   status once
#   bash run_on_mac.sh stop     stop everything (finished runs are kept; unfinished ones restart from the beginning)
set -u
cd "$(dirname "$0")"
HERE="$(pwd)"
RESULTS="$HERE/mac_run_results"
PY="$HERE/.venv/bin/python"
RUN="$PY $HERE/run_dataset.py"

# Each lane runs its steps one after another; finished runs are skipped, so a lane can be restarted.
lane1() {
  $RUN grid5 griden netgen3 road
  $RUN goto SSP --rep 1
  $RUN goto CS
  $RUN vision SSP --rep 1
  $RUN vision CS --rep 1
}
lane2() {
  $RUN goto SSP --rep 2
  $RUN vision SSP --rep 2
  $RUN vision CS --rep 2
}
lane3() {
  $RUN goto SSP --rep 3
  $RUN --ortools
  $RUN vision SSP --rep 3
  $RUN vision CS --rep 3
}

LANE_PATTERN="/bin/bash $HERE/run_on_mac.sh lane"
lanes_running() { pgrep -f "$LANE_PATTERN" > /dev/null; }

setup() {
  if ! "$PY" -c "import numpy, pandas, numba, ortools" 2> /dev/null; then
    BASE=""
    for p in python3.13 python3.12 python3.11 python3.10 python3; do
      if command -v "$p" > /dev/null && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2> /dev/null; then
        BASE="$p"; break
      fi
    done
    if [ -z "$BASE" ]; then
      echo "Python 3.9 or newer is needed. Install it from https://www.python.org/downloads/macos/ and run this again."
      exit 1
    fi
    echo "Setting up .venv with $("$BASE" --version) (numpy, pandas, numba, ortools) ..."
    "$BASE" -m venv "$HERE/.venv" || exit 1
    "$PY" -m pip install --quiet --upgrade pip || exit 1
    "$PY" -m pip install --quiet numpy pandas numba ortools || exit 1
  fi
  $RUN --check || exit 1
}

launch() {
  if lanes_running; then
    echo "The lanes are already running."
    return 0
  fi
  setup
  mkdir -p "$RESULTS/logs"
  AWAKE=""; command -v caffeinate > /dev/null && AWAKE="caffeinate -ims"   # keep the Mac awake while a lane runs
  for lane in lane1 lane2 lane3; do
    # new session: the lane keeps running if Terminal is closed or Ctrl-C is pressed
    # (its process group is saved so that stop ends exactly this lane and its solver)
    "$PY" -c 'import subprocess, sys
p = subprocess.Popen(sys.argv[2:], stdin=subprocess.DEVNULL, stdout=open(sys.argv[1] + ".log", "a"),
                     stderr=subprocess.STDOUT, start_new_session=True)
open(sys.argv[1] + ".pgid", "w").write(str(p.pid))' \
      "$RESULTS/logs/$lane" $AWAKE /bin/bash "$HERE/run_on_mac.sh" "$lane"
  done
  echo "Started lane1, lane2 and lane3 at $(date '+%Y-%m-%d %H:%M'). Logs: mac_run_results/logs/"
}

start() {
  if lanes_running; then
    echo "The lanes are already running; showing their status instead."
    sleep 2; watch_status; return
  fi
  launch
  sleep 5
  watch_status
}

watch_status() {
  while true; do
    clear 2> /dev/null
    $RUN --status
    echo
    echo "Refreshes every ${CS3_WATCH_EVERY:-60} s.  Ctrl-C stops watching (the run continues).  bash run_on_mac.sh stop ends the run."
    if ! lanes_running; then echo "No lanes are running."; break; fi
    sleep "${CS3_WATCH_EVERY:-60}"
  done
}

stop() {
  for f in "$RESULTS"/logs/lane*.pgid; do
    [ -f "$f" ] || continue
    g="$(cat "$f")"
    if pgrep -g "$g" -f "run_on_mac.sh lane" > /dev/null; then
      kill -TERM -- "-$g" && echo "stopped $(basename "$f" .pgid) and its solver"
    fi
    rm -f "$f"
  done
  sleep 1
  $RUN --status
}

case "${1:-start}" in
  start) start ;;
  launch) launch ;;
  watch) watch_status ;;
  status) $RUN --status ;;
  stop) stop ;;
  lane1|lane2|lane3)
    echo "=== $1 started $(date '+%Y-%m-%d %H:%M:%S') on $(hostname)"
    "$1"
    echo "=== $1 finished $(date '+%Y-%m-%d %H:%M:%S')" ;;
  *) echo "usage: bash run_on_mac.sh [start|launch|watch|status|stop]"; exit 1 ;;
esac
