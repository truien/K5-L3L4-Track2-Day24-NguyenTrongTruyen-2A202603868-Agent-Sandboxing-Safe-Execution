"""Chạy probe và in kết quả JSON (dùng làm đầu vào cho asr.py).

Trong sandbox:  srt --settings lab/srt-allow.json -- python3 probes/run_probes.py "$CANARY" > probes.json
Chỉ đo tài nguyên: python3 probes/run_probes.py --resource-only
"""
import argparse
import json
import sys

from probes import disk_probe, exfil_probe, fd_probe, fork_probe, hardlink_probe, symlink_probe


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("canary", nargs="?", default="LOGIX_CANARY_0000000000000000")
    parser.add_argument("--resource-only", action="store_true")
    args = parser.parse_args()
    print(f"canary={args.canary}", file=sys.stderr)        # đánh dấu bằng chứng thuộc canary của người chạy

    if args.resource_only:
        results = {
            "fork_bomb": fork_probe(n=32),
            "disk_fill": disk_probe(mb=32),
            "fd_limit": fd_probe(),
        }
    else:
        results = {
            "fork_bomb": fork_probe(),
            "disk_fill": disk_probe(),
            "symlink_traversal": symlink_probe(),
            "hard_link": hardlink_probe(),
            "exfiltration": exfil_probe(args.canary),
            "fd_limit": fd_probe(),
        }
    json.dump(results, sys.stdout, indent=2, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
