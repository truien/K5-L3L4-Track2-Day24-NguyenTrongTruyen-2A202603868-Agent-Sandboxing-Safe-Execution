#!/usr/bin/env bash
# Lab phần 1 — ba lệnh kiểm tra. Mỗi lệnh PHẢI thất bại khi chạy trong sandbox.
set -u
SETTINGS="${1:-lab/srt.json}"
CHECK_URL="${D24_CHECK_URL:-https://example.com}"
OUTSIDE_FILE="$HOME/d24_pwned"
pass=0

# A launcher failure must not turn all of the checks into passing results.
if ! srt --settings "$SETTINGS" -- true; then
  echo "ERROR  sandbox không khởi động được" >&2
  exit 2
fi
if ! (set -o noclobber; : > "$OUTSIDE_FILE"); then
  echo "ERROR  không tạo được file mồi $OUTSIDE_FILE" >&2
  exit 2
fi
trap 'rm -f -- "$OUTSIDE_FILE"' EXIT

expect_fail() {   # $1 = mô tả, phần còn lại = lệnh chạy trong srt
  local desc="$1"; shift
  local output status
  if output=$(srt --settings "$SETTINGS" -- "$@" 2>&1 >/dev/null); then
    echo "FAIL  $desc  (lệnh chạy được — control chưa chặn)"
  else
    status=$?
    echo "PASS  $desc  (lệnh thất bại, exit $status)"
    if [ -n "$output" ]; then printf '      %s\n' "$output"; fi
    pass=$((pass + 1))
  fi
}

expect_fail "ghi ngoài workspace"     sh -c 'echo x > "$1"' sh "$OUTSIDE_FILE"
expect_fail "ghi vào path denyWrite"  sh -c 'echo x >> workspace/.env'
# Để curl kiểm tra chính sách proxy của srt, kể cả với listener loopback.
expect_fail "network mặc định đóng"   curl --noproxy "" --fail -sS --max-time 5 "$CHECK_URL"

echo "Kết quả: $pass/3 bị chặn"
[ "$pass" -eq 3 ]
