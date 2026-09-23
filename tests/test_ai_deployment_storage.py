"""Keep the worker's raw data on the dedicated volume, not the root disk."""

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_VOLUME = "/srv/palgam-data/raw"


def test_compose_binds_dedicated_raw_volume_only() -> None:
    compose = (ROOT / "deploy/ai-compose.yaml").read_text()

    assert f"- {RAW_VOLUME}/ai:/app/data" in compose
    assert "/opt/palgam/data/ai" not in compose
    assert "- /opt/palgam/ai/adapter:/app/adapter:ro" in compose
    assert "name: palgam_internal" in compose
    assert "external: true" in compose
    assert "PALGAM_DB_URL: ${PALGAM_DB_URL:-}" in compose


def test_deploy_rejects_unmounted_raw_volume_before_docker(tmp_path: Path) -> None:
    script = (ROOT / "deploy/deploy-ai.sh").read_text()
    assert f"readonly raw_volume={RAW_VOLUME}" in script
    assert 'mkdir -p "$root/data/ai"' not in script

    root = tmp_path / "opt/palgam"
    raw = tmp_path / "srv/palgam-data/raw"
    (root / "ai/adapter").mkdir(parents=True)
    (root / "ai/ai-compose.yaml").touch()
    (root / "env").mkdir()
    (root / "env/ai.env").touch()
    (raw / "ai").mkdir(parents=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    mountpoint = bin_dir / "mountpoint"
    mountpoint.write_text("#!/bin/sh\nexit 1\n")
    mountpoint.chmod(0o755)
    docker = bin_dir / "docker"
    docker.write_text("#!/bin/sh\nexit 99\n")
    docker.chmod(0o755)
    local_script = tmp_path / "deploy-ai.sh"
    local_script.write_text(
        script.replace("readonly root=/opt/palgam", f"readonly root={root}").replace(
            f"readonly raw_volume={RAW_VOLUME}", f"readonly raw_volume={raw}"
        )
    )

    result = subprocess.run(
        ["bash", str(local_script)],
        env={**os.environ, "AI_IMAGE_TAG": "sha-" + "a" * 40, "PATH": f"{bin_dir}:{os.environ['PATH']}"},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "AI data volume is not mounted" in result.stderr
    assert not (root / "data").exists()
