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
PROFILE_REPEATS = 20
COLUMNS = ("N", "p", "repeat", "forward_s", "back_s", "total_s", "max_error", "bcast_max_s")
OMP_COLUMNS = ("N", "Тип", "Потоки", "Повтор", "Прямой_ход_с", "Обратный_ход_с", "Общее_время_с", "Макс_ошибка")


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


def build_openmp(build):
    prefix = Path(os.environ.get("LIBOMP_PREFIX", "/opt/homebrew/opt/libomp"))
    library = prefix / "lib"
    binary = build / "omp_benchmark"
    subprocess.run([
        "clang++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Xpreprocessor", "-fopenmp",
        "-I", str(prefix / "include"), "-L", str(library), f"-Wl,-rpath,{library}",
        str(ROOT / "omp_benchmark.cpp"), "-lomp", "-o", str(binary),
    ], check=True)
    return binary


def validate_sample(row, fields):
    forward, back, total, error = (float(row[key]) for key in fields)
    if not all(math.isfinite(value) and value >= 0 for value in (forward, back, total, error)):
        raise ValueError(f"Invalid result: {row}")
    if total <= 0 or not math.isclose(total, forward + back, abs_tol=2e-12, rel_tol=0):
        raise ValueError(f"Invalid timing: {row}")
    if error >= 1e-6:
        raise ValueError(f"Failed numerical check: {row}")


def read_openmp_samples(csv_file, n, repeats, max_threads):
    reader = csv.DictReader(csv_file)
    if tuple(reader.fieldnames or ()) != OMP_COLUMNS:
        raise ValueError("Unexpected OpenMP CSV header")
    expected = {("serial", 1, repeat) for repeat in range(1, repeats + 1)}
    expected.update(("parallel", p, repeat) for p in range(1, max_threads + 1)
                    for repeat in range(1, repeats + 1))
    rows = list(reader)
    for row in rows:
        key = (row["Тип"], int(row["Потоки"]), int(row["Повтор"]))
        if int(row["N"]) != n or key not in expected or None in row:
            raise ValueError(f"Unexpected OpenMP sample: {row}")
        expected.remove(key)
        validate_sample(row, OMP_COLUMNS[4:])
    if expected:
        raise ValueError("Missing OpenMP samples")
    return rows


def run_openmp(binary, n, repeats, max_threads):
    output = subprocess.run([str(binary), str(n), str(repeats), str(max_threads)],
                            stdout=subprocess.PIPE, encoding="utf-8", check=True, timeout=900)
    read_openmp_samples(io.StringIO(output.stdout), n, repeats, max_threads)
    return output.stdout


def read_mpi_samples(csv_file, n, processes, repeats, *, profile):
    reader = csv.DictReader(csv_file)
    if tuple(reader.fieldnames or ()) != COLUMNS:
        raise ValueError("Unexpected MPI CSV header")
    rows = list(reader)
    expected = [(n, p, repeat) for p in processes for repeat in range(1, repeats + 1)]
    if len(rows) != len(expected):
        raise ValueError("Unexpected number of MPI samples")
    for row, key in zip(rows, expected):
        if tuple(int(row[field]) for field in COLUMNS[:3]) != key or None in row:
            raise ValueError(f"Unexpected MPI sample: {row}")
        validate_sample(row, COLUMNS[3:7])
        broadcast = float(row["bcast_max_s"])
        if not math.isfinite(broadcast) or broadcast < 0 or (not profile and broadcast != 0):
            raise ValueError(f"Invalid broadcast timing: {row}")
    return rows


def run_mpi(binary, launcher, p, n, repeats, *, profile):
    output = run(binary, launcher, p, n, repeats)
    if output.returncode:
        raise RuntimeError(output.stderr or output.stdout)
    return read_mpi_samples(io.StringIO(output.stdout), n, (p,), repeats, profile=profile)


def collect(binary, launcher, repeats, destination, *, profile=False):
    samples = []
    for p in PROCESSES:
        samples.extend(run_mpi(binary, launcher, p, SIZE, repeats, profile=profile))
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

        profile_binary = build / "mpi_lab6_profile"
        subprocess.run([*compiler, "-DLAB6_PROFILE", str(ROOT / "mpi_lab6.cpp"), "-o", str(profile_binary)],
                       check=True)
        run_mpi(binary, launcher, 3, 12, 2, profile=False)
        run_mpi(profile_binary, launcher, 3, 12, 2, profile=True)
        print("MPI: обычный и диагностический CSV проверены", flush=True)

        openmp_binary = build_openmp(build)
        run_openmp(openmp_binary, 129, 2, 3)
        print("OpenMP: последовательное решение, 1–3 потока и CSV проверены", flush=True)
        if args.check_only:
            return
        collect(binary, launcher, REPEATS, build / "mpi_measurements.csv")
        collect(profile_binary, launcher, PROFILE_REPEATS, build / "mpi_profile.csv", profile=True)
        print(f"OpenMP: замеры на 1–{MAX_WORKERS} потоках и последовательный запуск", flush=True)
        omp_output = run_openmp(openmp_binary, SIZE, REPEATS, MAX_WORKERS)
        (build / "omp_measurements.csv").write_text(omp_output, encoding="utf-8")
        for name in ("mpi_measurements.csv", "mpi_profile.csv", "omp_measurements.csv"):
            shutil.copyfile(build / name, ROOT / name)


if __name__ == "__main__":
    main()
