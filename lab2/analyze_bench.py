#!/usr/bin/env python3
import argparse
import csv
import math
import os
import statistics

ROOT = os.path.dirname(os.path.abspath(__file__))
REPEATS = 500
FIT_MAX_THREADS = 4
ALPHA_STEPS = 10_000


def read_samples(path):
    samples = {}
    with open(path, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            threads = int(row["threads"])
            repeat = int(row["repeat"])
            elapsed = float(row["time_s"])
            measurements = samples.setdefault(threads, {})
            if repeat in measurements or not math.isfinite(elapsed) or elapsed <= 0:
                raise ValueError(f"Invalid sample: {row}")
            measurements[repeat] = elapsed
    return samples


def amdahl_speedup(threads, alpha):
    return 1.0 / ((1.0 - alpha) + alpha / threads)


def fit_alpha(mean_times):
    baseline = mean_times[1]
    measured_speedups = {
        threads: baseline / mean_times[threads] for threads in mean_times
    }
    fit_threads = [
        threads for threads in sorted(mean_times) if threads <= FIT_MAX_THREADS
    ]

    def mean_squared_error(alpha):
        return statistics.mean(
            (measured_speedups[p] - amdahl_speedup(p, alpha)) ** 2
            for p in fit_threads
        )

    candidates = (step / ALPHA_STEPS for step in range(ALPHA_STEPS + 1))
    best_alpha = min(candidates, key=mean_squared_error)
    return best_alpha, math.sqrt(mean_squared_error(best_alpha)), measured_speedups


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default=os.path.join(ROOT, "measurements.csv"))
    parser.add_argument("--output", default=os.path.join(ROOT, "results.csv"))
    args = parser.parse_args()

    samples = read_samples(args.input)
    expected_threads = set(range(1, 17))
    if set(samples) != expected_threads:
        raise ValueError(
            f"Expected measurements for thread counts 1..16; got {sorted(samples)}"
        )
    expected_repeats = set(range(1, REPEATS + 1))
    for threads, measurements in samples.items():
        if set(measurements) != expected_repeats:
            raise ValueError(f"Expected repeats 1..{REPEATS} for {threads} threads")

    mean_times = {
        threads: statistics.mean(measurements.values()) for threads, measurements in samples.items()
    }
    alpha, rmse, experimental_speedups = fit_alpha(mean_times)

    fields = [
        "потоки",
        "экспериментальное_время_среднее_с",
        "экспериментальное_ускорение",
        "экспериментальная_эффективность",
        "теоретическое_ускорение",
        "теоретическая_эффективность",
        "отклонение_ускорения_проц",
        "альфа_подбора",
        "стандартное_отклонение_времени_с",
    ]
    with open(args.output, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for threads in sorted(samples):
            theoretical_speedup = amdahl_speedup(threads, alpha)
            experimental_speedup = experimental_speedups[threads]
            deviation = (
                100.0
                * abs(experimental_speedup - theoretical_speedup)
                / theoretical_speedup
            )
            writer.writerow(
                {
                    "потоки": threads,
                    "экспериментальное_время_среднее_с": f"{mean_times[threads]:.8f}",
                    "экспериментальное_ускорение": f"{experimental_speedup:.6f}",
                    "экспериментальная_эффективность": f"{experimental_speedup / threads:.6f}",
                    "теоретическое_ускорение": f"{theoretical_speedup:.6f}",
                    "теоретическая_эффективность": f"{theoretical_speedup / threads:.6f}",
                    "отклонение_ускорения_проц": f"{deviation:.2f}",
                    "альфа_подбора": f"{alpha:.4f}",
                    "стандартное_отклонение_времени_с": f"{statistics.stdev(samples[threads].values()):.8f}",
                }
            )

    print(f"Проверено: по {REPEATS} измерений для p=1..16.")
    print(
        f"Подбор α по средним ускорениям для p=1..{FIT_MAX_THREADS}: "
        f"α={alpha:.4f}, RMSE={rmse:.4f}."
    )
    print(f"Сводная таблица записана в {args.output}.")


if __name__ == "__main__":
    main()
