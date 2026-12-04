"""Reduce the upstream regression manifest to the Hook/effect data the portal renders.

Usage: python3 sync_matrix.py <regression-matrix.json> <commit> [content/matrix/hook-manifest.json]
"""
import hashlib
import json
import sys

src, commit = sys.argv[1:3]
out = sys.argv[3] if len(sys.argv) > 3 else "content/matrix/hook-manifest.json"
raw = open(src, "rb").read()
data = json.loads(raw)
agents = {}
for name, agent in data["agents"].items():
    agents[name] = {
        "events": {hook: sorted(effects) for hook, effects in agent["events"].items()},
        "approval_profiles": {
            pid: {k: prof[k] for k in ("version", "tool", "events")}
            for pid, prof in agent.get("approval_profiles", {}).items()
        },
    }
result = {
    "source": {"repo": "agentic-os-org/ANOLISA", "path": "src/aw/tests/regression-matrix.json",
               "commit": commit, "sha256": hashlib.sha256(raw).hexdigest()},
    "agents": agents,
}
with open(out, "w", encoding="utf-8") as fh:
    json.dump(result, fh, ensure_ascii=False, indent=2)
    fh.write("\n")
print(f"{len(agents)} agents -> {out}")
