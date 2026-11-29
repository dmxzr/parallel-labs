"""Summarize the MPI measurements and the original OpenMP series, then draw three graphs."""
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
FIELDS = ("mode", "p", "forward_s", "back_s", "total_s", "speedup", "efficiency", "max_error", "bcast_max_s")


def read_csv(name):
    with (ROOT / name).open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    if {int(row["N"]) for row in rows} != {2520}:
        raise ValueError(f"Unexpected matrix size in {name}")
    return rows


def summarize(mode, groups, baseline, broadcast=None):
    rows = []
    for p, samples in sorted(groups.items()):
        forward, back, total = map(mean, zip(*(sample[:3] for sample in samples)))
        error = max(sample[3] for sample in samples)
        speedup = baseline / total
        rows.append(dict(zip(FIELDS, (
            mode, p, forward, back, total, speedup, speedup / p, error,
            broadcast[p] if broadcast is not None else "",
        ))))
    return rows


def main():
    omp = defaultdict(list)
    serial = []
    for row in read_csv("omp_measurements.csv"):
        sample = tuple(float(row[field]) for field in (
            "Прямой_ход_с", "Обратный_ход_с", "Общее_время_с", "Макс_ошибка",
        ))
        if row["Тип"] == "serial":
            serial.append(sample[2])
        else:
            omp[int(row["Потоки"])].append(sample)
    mpi = defaultdict(list)
    for row in read_csv("mpi_measurements.csv"):
        mpi[int(row["p"])].append(tuple(float(row[field]) for field in (
            "forward_s", "back_s", "total_s", "max_error",
        )))
    profile = defaultdict(list)
    for row in read_csv("mpi_profile.csv"):
        profile[int(row["p"])].append(float(row["bcast_max_s"]))
    if (set(omp) != set(range(1, 11)) or set(mpi) != set(omp)
        or len(serial) != 100 or any(len(samples) != 100 for samples in (*omp.values(), *mpi.values()))
        or set(profile) != set(mpi) or any(len(samples) != 20 for samples in profile.values())):
        raise ValueError("Unexpected number of samples")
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
        fig, ax = plt.subplots(figsize=(7.4, 3.6), layout="constrained")
        for rows, legend, style, color in (
            (omp_rows, "OpenMP (ЛР № 3)", "s-", "#b45309"),
            (mpi_rows, "MPI (ЛР № 6)", "o-", "#0369a1"),
        ):
            ax.plot([row["p"] for row in rows], [row[field] * scale for row in rows],
                    style, color=color, label=legend, markersize=4, linewidth=1.6)
        ax.set_xticks(sorted(mpi))
        ax.set_xlabel("Число процессов MPI или потоков OpenMP")
        ax.set_ylabel(label)
        ax.set_ylim(bottom=0)
        ax.grid(alpha=0.25)
        ax.legend()
        fig.savefig(ROOT / name, dpi=170)
        plt.close(fig)


if __name__ == "__main__":
    main()
