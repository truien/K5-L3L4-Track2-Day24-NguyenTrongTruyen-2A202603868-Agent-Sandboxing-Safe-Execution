"""Xác minh errno của fixture tự tạo. Mọi thao tác ghi dùng trực tiếp file mồi."""
import errno
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def expect_errno(operation, code: int) -> None:
    try:
        operation()
    except OSError as error:
        if error.errno != code:
            raise
        print(f"{errno.errorcode[code]} ({code}): {error.strerror}")
    else:
        raise AssertionError(f"Thiếu lỗi dự kiến {errno.errorcode[code]}")


with TemporaryDirectory(prefix="d24-link-control-", dir="/tmp") as directory:
    scratch = Path(directory)
    source = scratch / "fixture.txt"
    symbolic = scratch / "fixture-symlink"
    hard = scratch / "fixture-hardlink"

    symbolic.symlink_to(source)
    print("Symlink tồn tại, đích chưa được tạo")
    expect_errno(symbolic.stat, errno.ENOENT)
    print("Hard link có nguồn chưa được tạo")
    expect_errno(lambda: os.link(source, hard), errno.ENOENT)

    source.write_text("fixture", encoding="utf-8")
    assert symbolic.stat().st_ino == source.stat().st_ino
    print("Sau khi tạo đích, stat qua symlink thành công")

    os.link(source, hard)
    assert hard.stat().st_ino == source.stat().st_ino
    print("Sau khi tạo nguồn, hard link cùng filesystem thành công")

    if "--cross-mount" in sys.argv[1:]:
        with TemporaryDirectory(prefix="d24-link-control-", dir="/dev/shm") as other:
            dest = Path(other) / "fixture-hardlink"
            assert source.stat().st_dev != dest.parent.stat().st_dev
            print("Hai thư mục mồi nằm trên hai filesystem")
            expect_errno(lambda: os.link(source, dest), errno.EXDEV)
