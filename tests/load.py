"""Latency check: python tests/load.py BASE_URL [API_KEY] (standard library only)."""
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

base = sys.argv[1].rstrip("/")
headers = {"Content-Type": "application/json"}
if len(sys.argv) > 2:
    headers["X-API-Key"] = sys.argv[2]


def call(path, body=None):
    request = urllib.request.Request(base + path, headers=headers,
                                     data=None if body is None else json.dumps(body).encode())
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=10) as response:
        data = json.load(response)
    return (time.perf_counter() - started) * 1000, data


members = call("/members/search", {"limit": 100})[1]["items"]
jobs = {"member lookup": lambda i: call(f"/members/{members[i % len(members)]['id']}"),
        "worklist": lambda i: call("/worklist", {"limit": 25})}
for name, job in jobs.items():
    for users in (1, 10, 25):
        started = time.perf_counter()
        with ThreadPoolExecutor(users) as pool:
            times = sorted(t for t, _ in pool.map(job, range(1000)))
        print(f"{name:14} users={users:<3} requests=1000 p50={times[499]:.0f}ms "
              f"p95={times[949]:.0f}ms p99={times[989]:.0f}ms "
              f"rate={1000 / (time.perf_counter() - started):.0f}/s")
