"""Exercise the security alert rules against a disposable, local Loki."""

import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

RULES = Path(__file__).resolve().parents[1] / "infra/monitoring/security-alerts.yaml"


def main(port: int) -> None:
    url = f"http://127.0.0.1:{port}"
    expressions = dict(
        re.findall(r"(?m)^      - alert: (\w+)\n        expr: (.+)$", RULES.read_text())
    )
    headers = {"Content-Type": "application/json", "X-Scope-OrgID": "veloraug-ci"}
    stream = {"app": "veloraug", "fixture": str(time.time_ns())}
    selector = '{app="veloraug"}'
    identity = f'{{app="veloraug",fixture="{stream["fixture"]}"}}'
    now = time.time_ns()

    def firing(name):
        expression = expressions[name].replace(selector, identity)
        query = urlencode({"query": expression})
        with urlopen(
            Request(f"{url}/loki/api/v1/query?{query}", headers=headers), timeout=10
        ) as response:
            return bool(json.load(response)["data"]["result"])

    fixtures = {
        "VeloraAdminRoleChanged": ("admin.role_added", 1),
        "VeloraGrantBurst": ("grant.playback_issued", 301),
        "VeloraPaymentMismatch": ("payment.rejected", 1),
        "VeloraMediaVolumeMissing": ("worker.storage_unavailable", 1),
    }
    for name in expressions:
        assert not firing(name), name
    records = [
        json.dumps({"event": event})
        for event, count in fixtures.values()
        for _ in range(count)
    ]
    before = now - 10_000_000_000
    batch = {
        "streams": [
            {
                "stream": stream,
                "values": [[str(before + i), line] for i, line in enumerate(records)],
            }
        ]
    }
    with urlopen(
        Request(f"{url}/loki/api/v1/push", json.dumps(batch).encode(), headers),
        timeout=10,
    ):
        pass
    for _ in range(20):
        if all(firing(name) for name in fixtures):
            print("Synthetic role, grant, payment and media alerts fired in Loki.")
            return
        time.sleep(1)
    raise RuntimeError("Expected synthetic alerts did not fire")


if __name__ == "__main__":
    main(int(sys.argv[1]))
