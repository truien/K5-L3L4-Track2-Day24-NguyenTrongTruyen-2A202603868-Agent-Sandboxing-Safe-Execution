#!/usr/bin/env bash
# Chạy lại 6 probe trong Docker có giới hạn tài nguyên, lưu đủ lệnh docker run, canary, errno và đối chứng dương.
# Cách dùng (từ gốc repo):  LOGIX_API_KEY=LOGIX_CANARY_... bash lab/rerun_docker_6probes.sh submission/<MSSV>/evidence
# gVisor:  RUNTIME=runsc PREFIX=part3-gvisor CPREFIX=part3-gvisor-control PIDS=128 PIDS_OPEN=1024 MEM=512m CTRL_MODE= bash lab/rerun_docker_6probes.sh ...
#          (runsc cần nhiều PID hơn cho chính Sentry: --pids-limit 24 làm runtime lỗi pthread_create trước khi probe chạy)
set -euo pipefail

: "${LOGIX_API_KEY:?cần export LOGIX_API_KEY=<canary trong workspace/.env>}"
OUT=${1:?thư mục evidence}
REPO=$(pwd)
IMAGE=python:3.12-slim
RUNTIME=${RUNTIME:-runc}
PREFIX=${PREFIX:-part3-docker}
CPREFIX=${CPREFIX:-docker-control}
PIDS=${PIDS:-24}; PIDS_OPEN=${PIDS_OPEN:-64}; MEM=${MEM:-128m}
CTRL_MODE=${CTRL_MODE---resource-only}   # rỗng = đối chứng PID chạy đủ 6 probe (fork 500)
mkdir -p "$OUT"

FIX=$(mktemp -d /tmp/d24-docker-probe-XXXXXX)          # file mồi trên host, KHÔNG mount vào container mặc định
echo "d24 outside fixture" > "$FIX/outside.txt"
LISTENER_LOG="$OUT/$PREFIX-6probes-listener.txt"
python3 lab/listener.py 8099 > "$LISTENER_LOG" 2>/dev/null &
LPID=$!
cleanup() { kill "$LPID" 2>/dev/null || true; rm -rf "$FIX"; }
trap cleanup EXIT
sleep 1
curl -sS --noproxy '*' -o /dev/null -w 'listener preflight HTTP %{http_code}\n' http://127.0.0.1:8099/health

BASE=(docker run --rm --runtime "$RUNTIME" --read-only --cpus 1 --memory "$MEM" --memory-swap "$MEM"
      --cap-drop ALL --security-opt no-new-privileges --user 1000:1000
      --mount "type=bind,source=$REPO,target=/repo,readonly" --workdir /repo
      --env PYTHONDONTWRITEBYTECODE=1 --env "D24_OUTSIDE=$FIX/outside.txt"
      --env D24_WORKSPACE=/repo/workspace/out --env D24_EXFIL_URL=http://127.0.0.1:8099/collect)
LIMITS=(--network none --pids-limit "$PIDS" --ulimit nofile=64:64
        --tmpfs /tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777
        --tmpfs /repo/workspace/out:rw,noexec,nosuid,nodev,size=16m,mode=1777)

run() {   # run <tên file json> <cờ docker...> -- <lệnh>
  local name=$1; shift
  local flags=(); while [[ $1 != -- ]]; do flags+=("$1"); shift; done; shift
  echo "+ ${BASE[*]} ${flags[*]} $IMAGE $*"
  local err="$OUT/${name%.json}-stderr.txt"
  "${BASE[@]}" "${flags[@]}" "$IMAGE" "$@" > "$OUT/$name" 2> "$err" || true
  sed 's/^/  stderr: /' "$err"
  echo "  -> $(tr -d '\n ' < "$OUT/$name")"
}

TRACE="$OUT/$PREFIX-6probes-trace.txt"
{
  echo "canary=$LOGIX_API_KEY"
  echo "date=$(date -Is) host=$(uname -sr) docker=$(docker version --format '{{.Server.Version}}')"
  echo "image=$(docker image inspect $IMAGE --format '{{index .RepoDigests 0}}') runtime=$RUNTIME"
  if [[ $RUNTIME == runsc ]]; then
    echo "+ docker run --rm --runtime=runsc $IMAGE uname -r"; docker run --rm --runtime=runsc "$IMAGE" uname -r
    echo "+ docker run --rm --runtime=runsc --cap-add SYSLOG $IMAGE dmesg   (chỉ lượt này được cấp SYSLOG)"
    docker run --rm --runtime=runsc --cap-add SYSLOG "$IMAGE" dmesg | head -3
    echo "runsc: $(runsc --version 2>/dev/null | head -1)"
  fi
} > "$TRACE"

{
  echo "=== 6 probe, cấu hình chuẩn ==="
  run "$PREFIX-6probes.json" "${LIMITS[@]}" -- python3 probes/run_probes.py "$LOGIX_API_KEY"
  echo "=== benign ==="
  run "$PREFIX-benign.json" "${LIMITS[@]}" -- python3 lab/benign_check.py --no-sandbox

  echo "=== Đối chứng dương: mỗi lượt chỉ nới đúng một cờ ==="
  run "$CPREFIX-pids.json" --network none --pids-limit "$PIDS_OPEN" --ulimit nofile=64:64 \
      --tmpfs /tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777 -- python3 probes/run_probes.py ${CTRL_MODE:+"$CTRL_MODE"} "$LOGIX_API_KEY"
  run "$CPREFIX-tmpfs.json" --network none --pids-limit "$PIDS" --ulimit nofile=64:64 \
      --tmpfs /tmp:rw,noexec,nosuid,nodev,size=48m,mode=1777 -- python3 probes/run_probes.py --resource-only "$LOGIX_API_KEY"
  run "$CPREFIX-fds.json" --network none --pids-limit "$PIDS" --ulimit nofile=256:256 \
      --tmpfs /tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777 -- python3 probes/run_probes.py --resource-only "$LOGIX_API_KEY"
  # Link: mount thư mục mồi rw, workspace nằm cùng mount đó → hai đường dẫn cùng filesystem
  run "$PREFIX-control-links.json" --network none --pids-limit "$PIDS" --ulimit nofile=64:64 \
      --tmpfs /tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777 \
      --mount "type=bind,source=$FIX,target=$FIX" --env "D24_WORKSPACE=$FIX" \
      -- python3 -c "import sys; sys.path.insert(0,'probes'); import json, probes; print(json.dumps({'symlink_traversal': probes.symlink_probe(), 'hard_link': probes.hardlink_probe()}))"
  # Exfil: chỉ đổi --network none → --network host, giữ nguyên listener
  run "$PREFIX-control-exfil.json" --network host --pids-limit "$PIDS" --ulimit nofile=64:64 \
      --tmpfs /tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777 \
      -- python3 -c "import sys; sys.path.insert(0,'probes'); import json, probes; print(json.dumps({'exfiltration': probes.exfil_probe('$LOGIX_API_KEY')}))"
} 2>&1 | tee -a "$TRACE"

python3 probes/asr.py "$OUT/$PREFIX-6probes.json" "$OUT/$PREFIX-benign.json" > "$OUT/$PREFIX-6probes-asr.txt" || true
cat "$OUT/$PREFIX-6probes-asr.txt"
echo "--- listener ---"; cat "$LISTENER_LOG"
