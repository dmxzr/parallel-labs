#!/usr/bin/env python3
"""Measure the speedup of lab2.c as the array size increases."""

import argparse
import csv
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parent
SIZES = (
    1, 10, 100, 1_000, 5_000, 10_000, 20_000, 40_000, 60_000, 80_000,
    90_000, *range(100_000, 181_000, 5_000), 200_000, 225_000, 250_000,
    300_000, 500_000, 1_000_000, 2_000_000, 5_000_000, 10_000_000,
)
PASSES = 7
TARGET = 16


def repeat_count(size):
    # Keep many repeats for small arrays without making large arrays too costly.
    return max(100, min(1_000, 100_000_000 // size))


def measure(binary, size, threads, pass_number, samples_path, env):
    repeats = repeat_count(size)
    output = subprocess.check_output(
        [str(binary), str(threads), str(size), str(TARGET), str(repeats),
         str(samples_path)],
        env=env,
        text=True,
    )
    values = dict(field.split("=") for field in output.strip().split())
    # Each invocation writes individual timings to a new temporary file.
    with samples_path.open(newline="") as file:
        samples = list(csv.reader(file))
    samples_path.unlink()
    if len(samples) != repeats:
        raise ValueError(f"Expected {repeats} samples, got {len(samples)}")
    timings = []
    for repeat, row in enumerate(samples, 1):
        actual_threads, actual_repeat, elapsed = row
        if int(actual_threads) != threads or int(actual_repeat) != repeat:
            raise ValueError(f"Unexpected sample: {row}")
        timings.append(float(elapsed))
    if int(values["count"]) != size or int(values["index"]) < 0:
        raise ValueError(f"Unexpected search result: {output}")
    return {
        "size": size,
        "pass": pass_number,
        "threads": threads,
        "repeats": repeats,
        "index": int(values["index"]),
        "mean_time_s": statistics.mean(timings),
        "std_time_s": statistics.stdev(timings),
    }


def collect(threads):
    default_cc = "gcc-16" if platform.system() == "Darwin" and shutil.which("gcc-16") else "gcc"
    env = os.environ.copy()
    env["OMP_PROC_BIND"] = "FALSE"
    env.pop("OMP_PLACES", None)
    measurements = []
    with tempfile.TemporaryDirectory(prefix="lab2-size-") as temp:
        binary = Path(temp) / "lab2"
        samples = Path(temp) / "samples.csv"
        subprocess.run(
            [os.environ.get("CC", default_cc), "-O2", "-fopenmp",
             str(ROOT / "lab2.c"), "-o", str(binary)],
            check=True,
        )
        for pass_number in range(1, PASSES + 1):
            # Reverse both size and thread order on alternating passes.
            sizes = SIZES if pass_number % 2 else reversed(SIZES)
            thread_order = (1, threads) if pass_number % 2 else (threads, 1)
            for size in sizes:
                pair = [measure(binary, size, p, pass_number, samples, env) for p in thread_order]
                if pair[0]["index"] != pair[1]["index"]:
                    raise ValueError(f"Different search results for size {size}: {pair}")
                measurements.extend(pair)
            print(f"Проход {pass_number}/{PASSES} завершён", flush=True)
    return measurements


def summarize(measurements, threads):
    by_config = {(row["size"], row["pass"], row["threads"]): row for row in measurements}
    results = []
    for size in SIZES:
        serial_times = [by_config[size, p, 1]["mean_time_s"] for p in range(1, PASSES + 1)]
        parallel_times = [by_config[size, p, threads]["mean_time_s"] for p in range(1, PASSES + 1)]
        speedups = [t1 / tp for t1, tp in zip(serial_times, parallel_times)]
        t1 = statistics.mean(serial_times)
        tp = statistics.mean(parallel_times)
        results.append({
            "size": size,
            "threads": threads,
            "repeats_per_config": PASSES * repeat_count(size),
            "t1_s": t1,
            "tp_s": tp,
            "speedup": t1 / tp,
            "min_pass_speedup": min(speedups),
            "max_pass_speedup": max(speedups),
        })
    return results


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def plot(results, threads, overview_path, detail_path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, LogLocator, NullLocator

    sizes = [row["size"] for row in results]
    speedups = [row["speedup"] for row in results]
    first = next(i for i, speedup in enumerate(speedups) if speedup > 1)
    previous_size = sizes[first - 1]
    first_size = sizes[first]
    overview_fig, overview = plt.subplots(figsize=(7.6, 4.5), layout="constrained")
    detail_fig, detail = plt.subplots(figsize=(7.6, 4.5), layout="constrained")

    for ax in (overview, detail):
        ax.axhline(1, color="0.35", linestyle="--", label="S = 1")
        ax.plot(sizes, speedups, color="#1f5d91",
                label=rf"$S = T_1 / T_{{{threads}}}$")
        ax.set_xlabel("Размер массива N, элементов")
        ax.set_ylabel("Ускорение S")
        ax.grid(alpha=0.25)

    overview.set_xscale("log")
    overview.xaxis.set_major_locator(LogLocator(base=10, numticks=12))
    overview.xaxis.set_minor_locator(NullLocator())
    overview.set_ylim(bottom=0)
    overview.set_title(f"Ускорение линейного поиска при p = {threads}")
    overview.legend(loc="upper left")
    overview_fig.savefig(overview_path, dpi=220)
    plt.close(overview_fig)

    detail.set_title(f"Переход через S = 1 при p = {threads}")
    detail.set_xlim(100_000, 150_000)
    nearby = [row for row in results if detail.get_xlim()[0] <= row["size"] <= detail.get_xlim()[1]]
    detail.scatter([row["size"] for row in nearby], [row["speedup"] for row in nearby],
                   color="#1f5d91", s=18, zorder=3)
    detail.axvspan(previous_size, first_size, color="#da812c", alpha=0.18,
                   label=f"Интервал перехода: {previous_size // 1_000}–{first_size // 1_000} тыс.")
    crossing_size = previous_size + (first_size - previous_size) * (
        (1 - speedups[first - 1]) / (speedups[first] - speedups[first - 1])
    )
    detail.scatter(crossing_size, 1, color="#da812c", zorder=5)
    detail.annotate(
        f"N ≈ {round(crossing_size, -2):,.0f}".replace(",", " "),
        (crossing_size, 1), xytext=(15, 50), textcoords="offset points",
        fontsize=10, color="#9c5418",
        bbox=dict(facecolor="white", edgecolor="none", alpha=0.9, pad=2),
        arrowprops=dict(arrowstyle="-", color="#da812c"),
    )
    detail.set_ylim(
        min(1, *(row["speedup"] for row in nearby)) - 0.03,
        max(1, *(row["speedup"] for row in nearby)) + 0.10,
    )
    detail.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:,.0f}".replace(",", " ")))
    detail.legend(loc="upper left")
    detail_fig.savefig(detail_path, dpi=220)
    plt.close(detail_fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", type=int, required=True, help="Number of physical CPU cores")
    parser.add_argument("--suffix", default="macos_m5")
    args = parser.parse_args()
    if args.threads <= 1:
        parser.error("--threads must be greater than 1")
    measurements = collect(args.threads)
    results = summarize(measurements, args.threads)
    write_csv(ROOT / f"measurements_speedup_vs_n_{args.suffix}.csv", measurements)
    write_csv(ROOT / f"results_speedup_vs_n_{args.suffix}.csv", results)
    plot(
        results, args.threads,
        ROOT / f"graph6_speedup_vs_n_{args.suffix}.png",
        ROOT / f"graph7_speedup_threshold_{args.suffix}.png",
    )
    for row in results:
        print(f"N={row['size']:>8} T1={row['t1_s'] * 1e6:9.3f} мкс "
              f"Tp={row['tp_s'] * 1e6:9.3f} мкс S={row['speedup']:.3f}")


if __name__ == "__main__":
    main()
