"""The media containers stay locked down in both compose files: brief Phase
10, "only the permissions required". Read as text, since the tests have no
YAML library; each service is the block indented under its name."""

import re
from pathlib import Path

import pytest

INFRA = Path(__file__).resolve().parents[3] / "infra"

# Every container that touches uploads, the media volume or the media role.
MEDIA = ("media-hooks", "tusd-storage", "media-converter", "media-worker")
LOCKED = (
    "read_only: true",
    "cap_drop: [ALL]",
    "security_opt: [no-new-privileges:true]",
)


def services(name: str) -> dict[str, str]:
    text = (INFRA / name).read_text(encoding="utf-8")
    body = text.split("\nservices:\n", 1)[1]
    return {
        m.group(1): m.group(2)
        for m in re.finditer(r"(?m)^  ([a-z][\w-]*):\n((?:    .*\n|[ \t]*\n)*)", body)
    }


@pytest.mark.parametrize("compose", ["compose.prod.yaml", "compose.local.yaml"])
@pytest.mark.parametrize("service", MEDIA)
def test_each_media_container_is_read_only_without_privileges(compose, service):
    block = services(compose)[service]
    for line in LOCKED:
        assert f"    {line}\n" in block, f"{compose} {service}: {line}"


@pytest.mark.parametrize("compose", ["compose.prod.yaml", "compose.local.yaml"])
def test_the_converter_has_no_network_and_reads_uploads_only(compose):
    block = services(compose)["media-converter"]
    assert "    network_mode: none\n" in block
    assert re.search(r"- \S+:/srv/uploads:ro\n", block)


@pytest.mark.parametrize("compose", ["compose.prod.yaml", "compose.local.yaml"])
@pytest.mark.parametrize("service", ["media-converter", "media-worker"])
def test_the_converter_and_worker_run_as_tusds_user_with_limits(compose, service):
    block = services(compose)[service]
    assert '    user: "1000:1000"\n' in block
    assert "    mem_limit:" in block and "    pids_limit:" in block


def test_in_production_the_media_containers_run_as_tusds_user():
    found = services("compose.prod.yaml")
    for service in ("tusd-storage", "media-converter", "media-worker"):
        assert '    user: "1000:1000"\n' in found[service], service


@pytest.mark.parametrize("compose", ["compose.prod.yaml", "compose.local.yaml"])
def test_the_worker_is_given_time_to_hand_back_its_work(compose):
    # Docker's default is 10 s, less than a large file takes to finish
    # sending. See the stop handling in app.media_worker.main.
    block = services(compose)["media-worker"]
    assert "    stop_grace_period: 3m\n" in block


def test_the_production_clean_up_worker_is_locked_down_like_the_worker():
    # Production only: a second worker, VELORAUG_MEDIA_CONVERTS=false, that
    # removes and publishes while the first converts. It holds the same R2
    # keys and media folders, so it gets the same limits and stop time.
    block = services("compose.prod.yaml")["media-cleanup"]
    for line in LOCKED:
        assert f"    {line}\n" in block, line
    assert '    user: "1000:1000"\n' in block
    assert "    stop_grace_period: 3m\n" in block
    assert '      VELORAUG_MEDIA_CONVERTS: "false"\n' in block
