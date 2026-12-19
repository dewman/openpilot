"""Summarize existing replay artifacts; never run inference or contact a vehicle.

Usage: python derive_metrics.py /path/to/evaluation-library /path/to/output
Requires NumPy. Only aggregate metrics, public model identities and file hashes leave
the source archive. Road names, route IDs, absolute clocks and raw predictions do not.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

RUNS = ("2026-12-18-favorites-01", "2026-12-18-favorites-night-02")
ORIGINAL_KEYS = (
  "model", "case", "category", "frames", "scored_frames", "scored_seconds", "warmup_seconds",
  "configured_target_mph", "mean_requested_accel_mps2", "minimum_requested_accel_mps2",
  "mean_2s_speed_change_mph", "approach_lag_seconds", "slowing_lag_seconds", "lag_vs_brake_seconds",
  "approach_request_evidence", "isolated_early_request", "near_stop_positive_request_seconds",
  "request_at_manual_brake_mps2", "h2_speed_error_at_manual_brake_mph",
  "h2_pre_lift_origins", "h2_pre_lift_speed_mae_mph", "h2_pre_brake_speed_mae_mph",
  "assisted_lateral_proxy_mae_mps2", "assisted_lateral_proxy_p95_error_mps2", "jerk_p95_mps3",
)


def read_json(path):
  return json.loads(path.read_text())


def digest(path):
  h = hashlib.sha256()
  with path.open("rb") as handle:
    for block in iter(lambda: handle.read(1024 * 1024), b""):
      h.update(block)
  return h.hexdigest()


def rms(values):
  return float(np.sqrt(np.mean(np.square(values))))


def spectrum(values, dt):
  """Linear detrend, Hann, one-sided density; integrate bins without zero padding."""
  time = np.arange(len(values)) * dt
  residual = values - np.polyval(np.polyfit(time, values, 1), time)
  window = np.hanning(len(values))
  density = np.abs(np.fft.rfft(residual * window)) ** 2 / ((1 / dt) * np.sum(window ** 2))
  density[1:-1 if len(values) % 2 == 0 else None] *= 2
  freq = np.fft.rfftfreq(len(values), dt)
  df = 1 / (len(values) * dt)
  return {"spectral_resolution_hz": df, **{
    f"curvature_band_power_{label}_mneg2": float(np.sum(density[(freq >= low) & (freq <= high)]) * df)
    for label, low, high in (("0p1_0p4", .1, .4), ("1p1_1p5", 1.1, 1.5))
  }}


def summarize(path, scored_count):
  records = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
  assert records[-1]["kind"] == "finished", path.name
  predictions = [r for r in records if r["kind"] == "prediction"]
  assert len(predictions) == records[-1]["frames"]
  scored = [r for r in predictions if r["scored"]]
  # Original score windows only remove a suffix at the independently annotated approach end.
  if scored_count is not None:
    assert scored_count <= len(scored)
    scored = scored[:scored_count]
  t = np.array([r["sof"] for r in scored])
  dt = float(np.median(np.diff(t)))
  assert np.allclose(np.diff(t), .05, atol=.004), path.name
  k = np.array([r["desired_curvature"] for r in scored])
  v = np.array([r["v_ego"] for r in scored])
  latency = np.array([r["inference_seconds"] for r in scored]) * 1000
  assert all(np.isfinite(x).all() for x in (k, v, latency))
  rate = np.diff(k) / np.diff(t)
  second_derivative = np.diff(rate) / np.diff((t[1:] + t[:-1]) / 2)
  lateral = k * v ** 2
  path_y = np.array([np.interp(2, records[0]["time_indices"], r["position_y"]) for r in scored])
  elapsed = records[-1]["elapsed_seconds"]
  result = {
    "model": predictions[0]["model"], "case": predictions[0]["case"],
    "frames_total": len(predictions), "frames_scored": len(scored), "duration_scored_s": t[-1] - t[0] + dt,
    "recorded_speed_mean_mph": float(v.mean() / .44704),
    "curvature_rms_mneg1": rms(k), "curvature_sd_mneg1": float(k.std()),
    "curvature_peak_to_peak_mneg1": float(np.ptp(k)), "curvature_rate_rms_mneg1_sneg1": rms(rate),
    "curvature_second_derivative_rms_mneg1_sneg2": rms(second_derivative),
    "lateral_demand_rms_mps2": rms(lateral),
    "lateral_demand_jerk_rms_mps3": rms(np.diff(lateral) / np.diff(t)),
    "predicted_path_y_at_2s_sd_m": float(path_y.std()),
    "prediction_latency_median_ms": float(np.median(latency)),
    "prediction_latency_p95_ms": float(np.percentile(latency, 95)),
    "prediction_latency_p99_ms": float(np.percentile(latency, 99)),
    "prediction_calls_over_50ms": int(np.sum(latency > 50)),
    "offline_job_throughput_fps": len(predictions) / elapsed,
    "job_elapsed_s": elapsed,
    **spectrum(k, dt),
  }
  return result


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("library", type=Path)
  parser.add_argument("output", type=Path)
  args = parser.parse_args()
  args.output.mkdir(parents=True, exist_ok=True)
  derived, longitudinal, hashes = [], [], {}
  for run in RUNS:
    root = args.library / "runs" / run
    first = run == RUNS[0]
    metrics_path = root / ("metrics.json" if first else "results.json")
    metrics_data = read_json(metrics_path)
    metrics = metrics_data if first else metrics_data["metrics"]
    for row in metrics:
      original = {key: row[key] for key in ORIGINAL_KEYS if key in row} if first else dict(row)
      # Evening summary schema contains only public case labels, aggregate numeric values and flags.
      assert not any(isinstance(value, (dict, list)) for value in original.values())
      longitudinal.append({"run": run, **original})
      path = root / "outputs" / f"{row['model']}--{row['case']}.jsonl"
      derived.append({"run": run, **summarize(path, row["scored_frames"] if first else None)})
      hashes[f"{run}/outputs/{path.name}"] = digest(path)
    for relative in ("scripts/worker.py", "scripts/prepare.py", "scripts/analyze.py", "scripts/run_models.py",
                     "scripts/stock_worker.py", "scripts/run_stock.py", "run-settings.json", "validation.json"):
      path = root / relative
      if path.exists():
        hashes[f"{run}/{relative}"] = digest(path)
    hashes[f"{run}/{metrics_path.name}"] = digest(metrics_path)
  assert len(derived) == 79 and sum(r["frames_total"] for r in derived) == 60576
  reference = {(r["run"], r["case"]): r for r in derived if r["model"] == "CCM"}
  for row in derived:
    baseline = reference[(row["run"], row["case"])]
    for key in ("curvature_rms_mneg1", "curvature_band_power_0p1_0p4_mneg2", "prediction_latency_median_ms"):
      row[f"{key}_pct_vs_CCM"] = 100 * (row[key] / baseline[key] - 1) if baseline[key] else None
  snapshot = read_json(args.library / "runs" / RUNS[1] / "inputs/device-snapshot.json")
  additional = read_json(args.library / "runs" / RUNS[1] / "inputs/additional-models.json")
  models = []
  for model in snapshot["favorites"] + additional:
    bundle = model["bundle"]
    models.append({"id": bundle["internalName"], "display_name": bundle["displayName"],
                   "catalog_ref": bundle.get("ref"), "generation": bundle.get("generation"),
                   "catalog_is20hz": bundle.get("is20hz"), "source": model["source"],
                   "assets": [{k: asset[k] for k in ("name", "sha256", "bytes")} for asset in model["assets"]]})
  data = {"schema_version": 1, "source_revision": snapshot["device_head"], "models": models,
          "longitudinal_results": longitudinal, "artifact_sha256": hashes,
          "method": "Recorded-input model-only replay. No alternative-motion feedback. See accompanying research document."}
  (args.output / "replay-results.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
  with (args.output / "model-output-metrics.csv").open("w", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=list(derived[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(derived)
  print(f"Summarized {len(derived)} completed jobs, {sum(r['frames_total'] for r in derived)} frames.")


if __name__ == "__main__":
  main()
