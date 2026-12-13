"""Summarize the MPI and OpenMP measurements, then draw three graphs."""
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

from benchmark import MAX_WORKERS, PROFILE_REPEATS, PROCESSES, REPEATS, SIZE, read_mpi_samples, read_openmp_samples

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
FIELDS = ("mode", "p", "forward_s", "back_s", "total_s", "speedup", "efficiency",
          "max_error", "bcast_max_s", "total_std_s")


def summarize(mode, groups, baseline, broadcast=None):
    rows = []
    for p, samples in sorted(groups.items()):
        forward_times, back_times, total_times, errors = zip(*samples)
        forward, back, total = mean(forward_times), mean(back_times), mean(total_times)
        speedup = baseline / total
        rows.append(dict(zip(FIELDS, (
            mode, p, forward, back, total, speedup, speedup / p, max(errors),
            broadcast[p] if broadcast is not None else "", stdev(total_times),
        ))))
    return rows


def main():
    with (ROOT / "omp_measurements.csv").open(newline="", encoding="utf-8-sig") as file:
        omp_samples = read_openmp_samples(file, SIZE, REPEATS, MAX_WORKERS)
    with (ROOT / "mpi_measurements.csv").open(newline="", encoding="utf-8-sig") as file:
        mpi_samples = read_mpi_samples(file, SIZE, PROCESSES, REPEATS, profile=False)
    with (ROOT / "mpi_profile.csv").open(newline="", encoding="utf-8-sig") as file:
        profile_samples = read_mpi_samples(file, SIZE, PROCESSES, PROFILE_REPEATS, profile=True)

    omp = defaultdict(list)
    serial = []
    for row in omp_samples:
        sample = tuple(float(row[field]) for field in (
            "Прямой_ход_с", "Обратный_ход_с", "Общее_время_с", "Макс_ошибка",
        ))
        if row["Тип"] == "serial":
            serial.append(sample[2])
        else:
            omp[int(row["Потоки"])].append(sample)
    mpi = defaultdict(list)
    for row in mpi_samples:
        mpi[int(row["p"])].append(tuple(float(row[field]) for field in (
            "forward_s", "back_s", "total_s", "max_error",
        )))
    profile = defaultdict(list)
    for row in profile_samples:
        profile[int(row["p"])].append(float(row["bcast_max_s"]))
    omp_rows = summarize("openmp", omp, mean(serial))
    mpi_rows = summarize("mpi", mpi, mean(sample[2] for sample in mpi[1]),
                         {p: mean(samples) for p, samples in profile.items()})

    with (ROOT / "results.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, FIELDS, lineterminator="\n")
        writer.writeheader()
        for row in mpi_rows + omp_rows:
            writer.writerow({k: (f"{v:.12g}" if isinstance(v, float) else v) for k, v in row.items()})

    for field, scale, label, name in (
        ("total_s", 1000, "Среднее время, мс", "graph1_time_vs_p.png"),
        ("speedup", 1, "Ускорение", "graph2_speedup.png"),
        ("efficiency", 100, "Эффективность, %", "graph3_efficiency.png"),
    ):
        fig, ax = plt.subplots(figsize=(7.4, 2.85), layout="constrained")
        for rows, label_name, baseline_label, style, color in (
            (mpi_rows, "MPI", "1 процесс", "o-", "#0369a1"),
            (omp_rows, "OpenMP", "последовательный код", "s-", "#a54b08"),
        ):
            workers = [row["p"] for row in rows]
            values = [row[field] * scale for row in rows]
            if field == "total_s":
                ax.errorbar(workers, values, yerr=[row["total_std_s"] * scale for row in rows],
                            fmt=style, color=color, label=label_name, markersize=4, linewidth=1.5,
                            capsize=2, elinewidth=0.8)
            else:
                ax.plot(workers, values, style, color=color, label=f"{label_name} ({baseline_label})",
                        markersize=4, linewidth=1.5)
        ax.set_xticks(sorted(mpi))
        ax.set_xlabel("Число процессов MPI или потоков OpenMP")
        ax.set_ylabel(label)
        ax.set_ylim(bottom=0)
        ax.grid(axis="y", alpha=0.22)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend()
        fig.savefig(ROOT / name, dpi=220)
        plt.close(fig)


if __name__ == "__main__":
    main()
