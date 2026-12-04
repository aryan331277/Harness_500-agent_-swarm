"""Cost-quality frontier plot + tables from run receipts."""
from __future__ import annotations
import csv, glob, json, os


def load_receipts(runs_dir="runs"):
    rows = []
    for f in glob.glob(os.path.join(runs_dir, "*.json")):
        try:
            rows.append(json.load(open(f)))
        except Exception:
            continue
    return rows


def frontier(runs_dir="runs", out_plot="analysis/plots/frontier.png",
             out_csv="analysis/tables/frontier.csv"):
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from benchmarks.evaluation.score import quality_score
    rows = load_receipts(runs_dir)
    data = []
    for r in rows:
        if r.get("mock") is not False:
            continue  # frontier is a live-model claim; mock rows excluded
        c = r.get("compute", {})
        data.append({"run_id": r.get("run_id"), "strategy": r.get("strategy"),
                     "cost": c.get("cost_usd", 0), "tokens": c.get("total_tokens", 0),
                     "latency_s": round(c.get("latency_ms", 0) / 1000, 1),
                     "quality": quality_score(r),
                     "exec": r.get("graph", {}).get("nodes_executed", 0)})
    data.sort(key=lambda d: d["cost"])
    os.makedirs(os.path.dirname(out_csv) or ".", exist_ok=True)
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["strategy", "run_id", "cost", "tokens", "latency_s", "quality", "exec"])
        w.writeheader()
        w.writerows(data)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        os.makedirs(os.path.dirname(out_plot) or ".", exist_ok=True)
        xs = [d["cost"] for d in data]
        ys = [d["quality"] for d in data]
        labels = [d["strategy"] for d in data]
        plt.figure()
        plt.scatter(xs, ys)
        for x, y, l in zip(xs, ys, labels):
            plt.annotate(l, (x, y))
        plt.xlabel("cost (USD)")
        plt.ylabel("quality (0-1)")
        plt.title("Cost-quality frontier (live runs)")
        plt.savefig(out_plot, dpi=120, bbox_inches="tight")
        plt.close()
    except Exception as e:
        return {"csv": out_csv, "plot": None, "plot_error": str(e)[:200], "rows": len(data)}
    return {"csv": out_csv, "plot": out_plot, "rows": len(data)}
