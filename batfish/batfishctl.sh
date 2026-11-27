#!/usr/bin/env bash
# Start, stop, and check the Batfish service.
set -uo pipefail

BF_HOME="${BF_HOME:-/home/coder/project/labfiles/batfish-service}"
LOG="$BF_HOME/logs/batfish_service.log"
PORT=9996
# Prefer the Java 21+ JRE downloaded by install_batfish.sh (recent Batfish jars cannot run on Java 17).
JAVA="$BF_HOME/jre/bin/java"; [ -x "$JAVA" ] || JAVA=java

status() {
  if pgrep -f allinone-bundle.jar >/dev/null 2>&1; then
    code=$(curl -sS -o /dev/null -w "%{http_code}" "http://localhost:$PORT/" 2>/dev/null)
    # The service root normally returns 404; any response means the service is alive.
    if [ "$code" != "000" ]; then
      echo "running (pid $(pgrep -f allinone-bundle.jar | head -1), port $PORT)"
      return 0
    fi
    echo "starting (process is running, but the port is not responding yet)"
    return 1
  fi
  echo "stopped"
  return 1
}

case "${1:-status}" in
  start)
    if pgrep -f allinone-bundle.jar >/dev/null 2>&1; then echo "Already running"; status; exit 0; fi
    test -s "$BF_HOME/rootfs/allinone-bundle.jar" || {
      echo "Batfish is not installed. Run ./batfish/install_batfish.sh first." >&2; exit 1; }
    mkdir -p "$BF_HOME/logs" "$BF_HOME/data/containers"
    cd "$BF_HOME/rootfs"
    setsid nohup "$JAVA" -XX:-UseCompressedOops -Xmx3g \
      -Dlog4j.configurationFile=log4j2.yaml \
      -cp allinone-bundle.jar org.batfish.allinone.Main \
      -runclient false -loglevel warn \
      -coordinatorargs "-templatedirs questions -containerslocation $BF_HOME/data/containers" \
      > "$LOG" 2>&1 < /dev/null &
    for _ in $(seq 1 60); do sleep 2; status >/dev/null && break; done
    status
    ;;
  stop)
    pkill -f allinone-bundle.jar && echo "Stopped" || echo "Not running"
    ;;
  restart) "$0" stop; sleep 3; "$0" start ;;
  status)  status ;;
  log)     tail -f "$LOG" ;;
  *) echo "Usage: $0 {start|stop|restart|status|log}" >&2; exit 2 ;;
esac
