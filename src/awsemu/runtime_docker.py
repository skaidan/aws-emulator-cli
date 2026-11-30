"""Docker helpers: availability checks, the running CLI containers, the Dockerfile and the image build."""

from __future__ import annotations

import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

DEFAULT_IMAGE = "aws-emulator"
CONTAINER_PREFIX = "awsemu-"
PACKAGE_BASE = "https://downloads.aws.com/aws-emulator/packages/aws-emulator/LTS/latest"


def docker_available() -> bool:
    return shutil.which("docker") is not None


def docker_image_exists(image: str) -> bool:
    result = subprocess.run(["docker", "image", "inspect", image], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return result.returncode == 0


def docker_container_running(name: str) -> bool:
    result = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", name], capture_output=True, text=True)
    return result.returncode == 0 and result.stdout.strip() == "true"


def list_cli_containers() -> list[tuple[str, int]]:
    """Running containers started by this CLI: ``[(name, port), ...]``."""
    if not docker_available():
        return []
    result = subprocess.run(
        ["docker", "ps", "--filter", f"name=^{CONTAINER_PREFIX}", "--format", "{{.Names}}"],
        capture_output=True,
        text=True,
    )
    out = []
    for name in result.stdout.split():
        suffix = name[len(CONTAINER_PREFIX) :]
        if suffix.isdigit():
            out.append((name, int(suffix)))
    return out


def detect_arch(machine: str | None = None) -> str:
    machine = (machine or platform.machine()).lower()
    return "aarch64" if machine in ("arm64", "aarch64", "armv8", "armv8l") else "x86_64"


DOCKERFILE_TEMPLATE = """\
FROM public.ecr.aws/amazonlinux/amazonlinux:2023-minimal
ADD {package_url} /tmp/aws-emulator.rpm
RUN rpm -i /tmp/aws-emulator.rpm && rm /tmp/aws-emulator.rpm \\
    && mkdir -p /home/emulator && chown 1000 /home/emulator
USER 1000
ENV HOME=/home/emulator
EXPOSE 9297
ENTRYPOINT ["aws-emulator", "-b", "0.0.0.0"]
"""


def dockerfile(arch: str | None = None, version: str | None = None) -> str:
    """The official recipe; ``version`` pins the package (default: the latest one)."""
    arch = arch or detect_arch()
    if version:
        url = f"{PACKAGE_BASE.rsplit('/', 1)[0]}/aws-emulator-{version}-1-{arch}.rpm"
    else:
        url = f"{PACKAGE_BASE}/aws-emulator-{arch}.rpm"
    return DOCKERFILE_TEMPLATE.format(package_url=url)


def build_image(image: str = DEFAULT_IMAGE, arch: str | None = None, version: str | None = None) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "Dockerfile").write_text(dockerfile(arch, version), encoding="utf-8")
        return subprocess.call(["docker", "build", "-t", image, tmp])
