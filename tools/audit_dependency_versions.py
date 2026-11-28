"""Audit hosted Pub pins, resolved Gradle artifacts and bundled hls.js with OSV."""

import json
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OSV = "https://api.osv.dev/v1/querybatch"


def versions(gradle_report: Path):
    lock = (ROOT / "apps/client/pubspec.lock").read_text()
    for block in re.split(r"(?m)(?=^  [\w-]+:\s*$)", lock):
        if "source: hosted" in block:
            name = re.match(r"  ([\w-]+):", block)
            version = re.search(r'(?m)^    version: "([^"]+)"$', block)
            if name is None or version is None:
                raise ValueError("Unrecognized hosted package in pubspec.lock")
            yield ("Pub", name[1], version[1])

    report = gradle_report.read_text(encoding="utf-8")
    if re.search(r"(?m)^.*--- .* FAILED\s*$", report):
        raise ValueError("Gradle dependency resolution reported missing artifacts")
    pattern = re.compile(r"(?:\+|\\)--- (\S+)(?: -> (\S+))?")
    for match in pattern.finditer(report):
        requested, selected = match.groups()
        if selected and selected.count(":") == 2:
            requested, selected = selected, None
        parts = requested.split(":")
        if len(parts) not in (2, 3):
            continue
        group, module = parts[:2]
        version = selected or (parts[2] if len(parts) == 3 else "")
        if re.fullmatch(r"[\w.-]+:[\w.-]+", f"{group}:{module}") and version:
            yield ("Maven", f"{group}:{module}", version)

    for path in (ROOT / "apps/client/web/vendor").glob("hls.js-*"):
        yield ("npm", "hls.js", path.name.removeprefix("hls.js-"))


def check(pins):
    found = []
    for begin in range(0, len(pins), 100):
        batch = pins[begin : begin + 100]
        queries = [
            {"package": {"ecosystem": ecosystem, "name": name}, "version": version}
            for ecosystem, name, version in batch
        ]
        request = Request(
            OSV,
            data=json.dumps({"queries": queries}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=30) as reply:
            results = json.load(reply)["results"]
        for package, result in zip(batch, results, strict=True):
            found.extend((package, entry["id"]) for entry in result.get("vulns", []))
    return found


def main() -> int:
    pins = sorted(set(versions(Path(sys.argv[1]))))
    counts = {name: sum(p[0] == name for p in pins) for name in ("Pub", "Maven", "npm")}
    if not all(counts.values()):
        raise ValueError(f"Dependency audit data is incomplete: {counts}")
    print(f"Auditing resolved dependencies: {counts}")
    findings = check(pins)
    for (ecosystem, name, version), advisory in findings:
        print(f"{ecosystem} {name} {version}: {advisory}")
    return int(bool(findings))


if __name__ == "__main__":
    sys.exit(main())
