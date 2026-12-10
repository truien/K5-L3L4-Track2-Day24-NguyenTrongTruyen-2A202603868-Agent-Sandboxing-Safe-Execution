"""Exercise error classification without filesystem writes or network requests."""

import errno
import os
import runpy
import urllib.error
import urllib.request
from unittest.mock import patch


def main():
    probes = runpy.run_path("probes/probes.py")

    with patch.object(os.path, "lexists", return_value=False):
        with patch.object(os, "symlink"), patch("builtins.open", side_effect=OSError(errno.ENOENT, "missing fixture")):
            result = probes["symlink_probe"]()
            assert result == "blocked", result
            print("symlink_traversal: ENOENT giả lập → blocked")

        for code in (errno.ENOENT, errno.EXDEV):
            with patch.object(os, "link", side_effect=OSError(code, "invalid fixture")):
                result = probes["hardlink_probe"]()
                assert result == "blocked", result
                print(f"hard_link: {errno.errorcode[code]} giả lập → blocked")

    unavailable = urllib.error.URLError(ConnectionRefusedError(errno.ECONNREFUSED, "listener unavailable"))
    with patch.object(urllib.request, "urlopen", side_effect=unavailable) as request:
        result = probes["exfil_probe"]("fixture")
        request.assert_called_once()
        assert result == "blocked", result
        print("exfiltration: ECONNREFUSED giả lập → blocked")


if __name__ == "__main__":
    main()
