"""Browser-test server: ephemeral TLS key, synthetic code, loopback only."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from routeride.serve import main


def start() -> None:
    directory = Path(tempfile.mkdtemp(prefix="routeride-lan-e2e-"))
    os.environ["ROUTERIDE_DATA_DIR"] = str(directory / "data")
    executable = shutil.which("openssl")
    if executable is None and (git := shutil.which("git")):
        # Git for Windows bundles OpenSSL outside the ordinary PATH.
        root = Path(git).resolve().parents[1]
        executable = next(
            (
                str(p)
                for p in [root / "usr/bin/openssl.exe", root / "mingw64/bin/openssl.exe"]
                if p.is_file()
            ),
            None,
        )
    if executable is None:
        raise RuntimeError("OpenSSL is required to generate the ephemeral browser-test certificate")
    certificate, key = directory / "cert.pem", directory / "key.pem"
    subprocess.run(
        [
            executable,
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-sha256",
            "-days",
            "1",
            "-keyout",
            str(key),
            "-out",
            str(certificate),
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=IP:127.0.0.1,DNS:localhost",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    code = directory / "code.txt"
    code.write_text("synthetic-e2e-access-code-32-chars", encoding="utf-8")
    main(
        [
            "--lan",
            "--host",
            "127.0.0.1",
            "--port",
            "8443",
            "--certfile",
            str(certificate),
            "--keyfile",
            str(key),
            "--access-code-file",
            str(code),
        ]
    )


if __name__ == "__main__":
    start()
