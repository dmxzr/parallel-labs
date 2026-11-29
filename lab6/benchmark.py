"""Check MPI and measure MPI and OpenMP workloads on the same matrix."""
import argparse
import csv
import io
import math
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
SIZE = 2520
MAX_WORKERS = 10
PROCESSES = range(1, MAX_WORKERS + 1)
REPEATS = 100
COLUMNS = ("N", "p", "repeat", "forward_s", "back_s", "total_s", "max_error", "bcast_max_s")


def run(binary, launcher, p, n, repeats=None):
    args = [*launcher, "-n", str(p), str(binary), str(n)]
    if repeats is not None:
        args.append(str(repeats))
    return subprocess.run(args, text=True, capture_output=True, timeout=180)


def check(binary, launcher, cases):
    for n, p in cases:
        result = run(binary, launcher, p, n)
        if result.returncode or "result: OK." not in result.stdout:
            raise RuntimeError(result.stderr or result.stdout)
        print(f"{binary.name}: {result.stdout.strip()}", flush=True)


def collect_openmp(build, destination):
    prefix = Path(os.environ.get("LIBOMP_PREFIX", "/opt/homebrew/opt/libomp"))
    library = prefix / "lib"
    binary = build / "omp_benchmark"
    subprocess.run([
        "clang++", "-std=c++17", "-O2", "-Xpreprocessor", "-fopenmp",
        "-I", str(prefix / "include"), "-L", str(library), f"-Wl,-rpath,{library}",
        str(ROOT / "omp_benchmark.cpp"), "-lomp", "-o", str(binary),
    ], check=True)
    print("OpenMP: замеры на 1–10 потоках и последовательный запуск", flush=True)
    with destination.open("w", encoding="utf-8", newline="") as file:
        subprocess.run([
            str(binary), str(SIZE), str(REPEATS), str(MAX_WORKERS),
        ], stdout=file, check=True, timeout=900)


def collect(binary, launcher, repeats, destination):
    samples = []
    for p in PROCESSES:
        output = run(binary, launcher, p, SIZE, repeats)
        if output.returncode:
            raise RuntimeError(output.stderr or output.stdout)
        reader = csv.DictReader(io.StringIO(output.stdout))
        rows = list(reader)
        if tuple(reader.fieldnames or ()) != COLUMNS or len(rows) != repeats:
            raise ValueError(f"Unexpected CSV for p={p}")
        for i, row in enumerate(rows, 1):
            if tuple(int(row[key]) for key in COLUMNS[:3]) != (SIZE, p, i):
                raise ValueError(f"Unexpected sample: {row}")
            if not all(math.isfinite(float(row[key])) and float(row[key]) >= 0 for key in COLUMNS[3:]):
                raise ValueError(f"Invalid result: {row}")
            if float(row["max_error"]) >= 1e-6 or float(row["total_s"]) <= 0:
                raise ValueError(f"Failed numerical check: {row}")
        samples.extend(rows)
        print(f"{destination.name}: p={p}, {repeats} повторов", flush=True)
    with destination.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(samples)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--launcher", default="mpirun")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    launcher = shlex.split(args.launcher)
    with tempfile.TemporaryDirectory(prefix="parallel-lab6-") as tmpdir:
        build = Path(tmpdir)
        compiler = ["mpicxx", "-std=c++17", "-O2", "-Wall", "-Wextra"]
        original = build / "lab6_original"
        subprocess.run([*compiler, str(ROOT / "lab6.cpp"), "-o", str(original)], check=True)
        check(original, launcher, ((12, 1), (12, 3)))

        binary = build / "mpi_lab6"
        compile_args = [*compiler, str(ROOT / "mpi_lab6.cpp"), "-o", str(binary)]
        subprocess.run(compile_args, check=True)
        check(binary, launcher, ((12, 1), (12, 3), (20, MAX_WORKERS)))
        invalid = run(binary, launcher, 3, 10)
        if not invalid.returncode or "N must be divisible" not in invalid.stderr:
            raise RuntimeError("The MPI program must reject N=10 with three ranks")
        if args.check_only:
            return
        collect(binary, launcher, REPEATS, build / "mpi_measurements.csv")
        subprocess.run([*compile_args, "-DLAB6_PROFILE"], check=True)
        collect(binary, launcher, 20, build / "mpi_profile.csv")
        collect_openmp(build, build / "omp_measurements.csv")
        for name in ("mpi_measurements.csv", "mpi_profile.csv", "omp_measurements.csv"):
            shutil.copyfile(build / name, ROOT / name)


if __name__ == "__main__":
    main()
