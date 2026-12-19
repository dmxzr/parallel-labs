#!/usr/bin/env python3
import argparse
import csv
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.abspath(__file__))


def read_results(path):
    with open(
        path, newline="", encoding="utf-8"
    ) as file:
        return list(csv.DictReader(file))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default=os.path.join(ROOT, "results.csv"))
    parser.add_argument("--compare")
    parser.add_argument("--suffix", default="")
    args = parser.parse_args()

    plt.rcParams["font.family"] = "DejaVu Sans"
    rows = read_results(args.input)
    threads = [int(row["потоки"]) for row in rows]
    experimental_time = [
        1000 * float(row["экспериментальное_время_среднее_с"]) for row in rows
    ]
    experimental_speedup = [
        float(row["экспериментальное_ускорение"]) for row in rows
    ]
    experimental_efficiency = [
        float(row["экспериментальная_эффективность"]) for row in rows
    ]
    theoretical_speedup = [
        float(row["теоретическое_ускорение"]) for row in rows
    ]
    theoretical_efficiency = [
        float(row["теоретическая_эффективность"]) for row in rows
    ]
    alpha = rows[0]["альфа_подбора"].replace(".", ",")
    model_label = f"Модель Амдала (α = {alpha})"
    baseline_time = experimental_time[threads.index(1)]
    theoretical_time = [baseline_time / speedup for speedup in theoretical_speedup]

    plots = [
        (
            f"graph1_time_vs_p{args.suffix}.png",
            "Среднее время выполнения по числу потоков",
            "Время, мс",
            [
                (experimental_time, "-", "Эксперимент"),
                (theoretical_time, "--", model_label),
            ],
        ),
        (
            f"graph2_speedup{args.suffix}.png",
            "Ускорение по числу потоков",
            "Ускорение",
            [
                (experimental_speedup, "-", "Эксперимент"),
                (theoretical_speedup, "--", model_label),
            ],
        ),
        (
            f"graph3_efficiency{args.suffix}.png",
            "Эффективность по числу потоков",
            "Эффективность",
            [
                (experimental_efficiency, "-", "Эксперимент"),
                (theoretical_efficiency, "--", model_label),
            ],
        ),
    ]

    for filename, title, ylabel, curves in plots:
        fig, ax = plt.subplots(figsize=(7.6, 2.8), layout="constrained")
        for values, style, label in curves:
            ax.plot(threads, values, linestyle=style, marker="o", markersize=3.5, label=label)
        ax.set_title(title)
        ax.set_xlabel("Число потоков")
        ax.set_ylabel(ylabel)
        ax.set_xticks(threads)
        ax.set_ylim(bottom=0)
        ax.grid(axis="y", alpha=0.25)
        ax.legend()
        fig.savefig(os.path.join(ROOT, filename), dpi=220)
        plt.close(fig)

    if args.compare:
        baseline_rows = read_results(args.compare)
        baseline_threads = [int(row["потоки"]) for row in baseline_rows]
        baseline_time = [
            1000 * float(row["экспериментальное_время_среднее_с"])
            for row in baseline_rows
        ]
        baseline_speedup = [
            float(row["экспериментальное_ускорение"]) for row in baseline_rows
        ]

        comparisons = [
            (
                f"graph4_time_system_comparison{args.suffix}.png",
                "Сравнение времени выполнения в разных системах",
                "Время, мс",
                [
                    (baseline_threads, baseline_time, "-", "Linux: Kali, Intel Core i5-10300H"),
                    (threads, experimental_time, "-", "macOS: Apple M5"),
                ],
            ),
            (
                f"graph5_speedup_system_comparison{args.suffix}.png",
                "Сравнение ускорения в разных системах",
                "Экспериментальное ускорение",
                [
                    (baseline_threads, baseline_speedup, "-", "Linux: Kali, Intel Core i5-10300H"),
                    (threads, experimental_speedup, "-", "macOS: Apple M5"),
                ],
            ),
        ]

        for filename, title, ylabel, curves in comparisons:
            fig, ax = plt.subplots(figsize=(7.6, 2.8), layout="constrained")
            for x_values, y_values, style, label in curves:
                ax.plot(x_values, y_values, linestyle=style, marker="o", markersize=3.5, label=label)
            ax.set_title(title)
            ax.set_xlabel("Число потоков")
            ax.set_ylabel(ylabel)
            ax.set_xticks(threads)
            ax.set_ylim(bottom=0)
            ax.grid(axis="y", alpha=0.25)
            ax.legend()
            fig.savefig(os.path.join(ROOT, filename), dpi=220)
            plt.close(fig)

    print("Графики построены.")


if __name__ == "__main__":
    main()
