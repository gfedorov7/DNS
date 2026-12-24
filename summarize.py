import csv
from statistics import median, mean
from pathlib import Path


def summarize(path):
    with open(path, newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 360
    for state in ("healthy", "closed", "silent", "drop"):
        for strategy in ("S1", "S2", "S3"):
            group = [r for r in rows if (r["state"], r["strategy"]) == (state, strategy)]
            assert [int(r["trial"]) for r in group] == list(range(1, 31))
            times = sorted(float(r["ms"]) for r in group)
            yield (state, strategy, sum(int(r["success"]) for r in group),
                   f"{median(times):.2f}", f"{times[28]:.2f}",
                   mean(int(r["attempts"]) for r in group))


if __name__ == "__main__":
    import sys
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
    with (folder / "summary.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("state strategy successes median_ms p95_ms mean_attempts".split())
        writer.writerows(summarize(folder / "raw.csv"))
