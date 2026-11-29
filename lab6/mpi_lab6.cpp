#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <cerrno>
#include <climits>
#include <vector>
#include <mpi.h>

void generate_matrix(std::vector<double>& A, int N)
{
    for (int i = 0; i < N; i++)
    {
        double off_sum = 0.0;
        for (int j = 0; j < N; j++)
        {
            if (i != j)
            {
                double v = (double)(rand() % 100) / 10.0;
                A[i * N + j] = v;
                off_sum += fabs(v);
            }
        }
        A[i * N + i] = off_sum + 1.0 + (double)(rand() % 100) / 10.0;
    }
}

void generate_rhs(const std::vector<double>& A, std::vector<double>& b, std::vector<double>& x_ref, int N)
{
    for (int i = 0; i < N; i++) { x_ref[i] = (double)(rand() % 100) / 10.0; }

    for (int i = 0; i < N; i++)
    {
        double s = 0.0;
        for (int j = 0; j < N; j++) { s += A[i * N + j] * x_ref[j]; }
        b[i] = s;
    }
}

void prepare_data(std::vector<double>& A, std::vector<double>& b, std::vector<double>& x_ref, int N, unsigned seed)
{
    srand(seed);
    A.resize(N * N);
    b.resize(N);
    x_ref.resize(N);
    generate_matrix(A, N);
    generate_rhs(A, b, x_ref, N);
}

void scatter_data(std::vector<double>& A, std::vector<double>& b, std::vector<double>& local_A, std::vector<double>& local_b, int N, int rows_per_proc)
{
    local_A.resize(rows_per_proc * N);
    local_b.resize(rows_per_proc);

    MPI_Scatter(A.data(), rows_per_proc * N, MPI_DOUBLE, local_A.data(), rows_per_proc * N, MPI_DOUBLE, 0, MPI_COMM_WORLD);
    MPI_Scatter(b.data(), rows_per_proc, MPI_DOUBLE, local_b.data(), rows_per_proc, MPI_DOUBLE, 0, MPI_COMM_WORLD);
}

void gather_data(std::vector<double>& local_A, std::vector<double>& local_b, std::vector<double>& A, std::vector<double>& b, int N, int rows_per_proc)
{
    MPI_Gather(local_A.data(), rows_per_proc * N, MPI_DOUBLE, A.data(), rows_per_proc * N, MPI_DOUBLE, 0, MPI_COMM_WORLD);
    MPI_Gather(local_b.data(), rows_per_proc, MPI_DOUBLE, b.data(), rows_per_proc, MPI_DOUBLE, 0, MPI_COMM_WORLD);
}

double forward_elimination_mpi(std::vector<double>& local_A, std::vector<double>& local_b, int N, int rank, int rows_per_proc)
{
    std::vector<double> pivot_row(N + 1);
    double broadcast_time = 0.0;

    for (int k = 0; k < N; k++)
    {
        int owner = k / rows_per_proc;
        int local_k = k % rows_per_proc;

        if (rank == owner)
        {
            for (int j = k; j < N; j++) { pivot_row[j] = local_A[local_k * N + j]; }
            pivot_row[N] = local_b[local_k];
        }

#ifdef LAB6_PROFILE
        const double broadcast_start = MPI_Wtime();
#endif
        MPI_Bcast(pivot_row.data() + k, N - k + 1, MPI_DOUBLE, owner, MPI_COMM_WORLD);
#ifdef LAB6_PROFILE
        broadcast_time += MPI_Wtime() - broadcast_start;
#endif

        for (int i = 0; i < rows_per_proc; i++)
        {
            int global_i = rank * rows_per_proc + i;
            if (global_i > k)
            {
                double factor = local_A[i * N + k] / pivot_row[k];
                for (int j = k; j < N; j++)
                {
                    local_A[i * N + j] -= factor * pivot_row[j];
                }
                local_b[i] -= factor * pivot_row[N];
            }
        }
    }
    return broadcast_time;
}

void back_substitution(const std::vector<double>& A, const std::vector<double>& b, std::vector<double>& x, int N)
{
    for (int i = N - 1; i >= 0; i--)
    {
        double s = b[i];
        for (int j = i + 1; j < N; j++) { s -= A[i * N + j] * x[j]; }
        x[i] = s / A[i * N + i];
    }
}

bool check_solution(const std::vector<double>& x, const std::vector<double>& x_ref, int N, double& max_err)
{
    const double tolerance = 1e-6;

    max_err = 0.0;
    for (int i = 0; i < N; i++)
    {
        double err = fabs(x[i] - x_ref[i]);
        if (!std::isfinite(err)) { max_err = INFINITY; return false; }
        if (err > max_err) { max_err = err; }
    }

    return (max_err < tolerance);
}

double solve_forward_timed(std::vector<double>& local_A, std::vector<double>& local_b, int N, int rank, int rows_per_proc, double& broadcast_time)
{
    MPI_Barrier(MPI_COMM_WORLD);
    double t0 = MPI_Wtime();

    broadcast_time = forward_elimination_mpi(local_A, local_b, N, rank, rows_per_proc);

    MPI_Barrier(MPI_COMM_WORLD);
    return MPI_Wtime() - t0;
}

void report_result(int N, int size, double t_forward, double t_back, double max_err)
{
    printf("  N = %d; processes = %d;\n", N, size);
    printf("  forward time = %.4f s;\n", t_forward);
    printf("  back    time = %.4f s;\n", t_back);
    printf("  total   time = %.4f s;\n", t_forward + t_back);
    printf("  max error = %e;\n", max_err);
    printf("  result: OK.\n");
}

bool parse_positive(const char* text, int& result)
{
    char* end = nullptr;
    errno = 0;
    const long value = strtol(text, &end, 10);
    if (errno || end == text || *end || value < 1 || value > INT_MAX) { return false; }
    result = static_cast<int>(value);
    return true;
}

int main(int argc, char** argv)
{
    MPI_Init(&argc, &argv);

    int rank = 0;
    int size = 1;
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);

    int N = 2520;
    int repeats = 1;
    if (argc > 3 || (argc >= 2 && !parse_positive(argv[1], N))
        || (argc == 3 && !parse_positive(argv[2], repeats)) || N > 46340)
    {
        if (rank == 0) { fprintf(stderr, "Usage: %s [N (1..46340)] [repeats]\n", argv[0]); }
        MPI_Finalize();
        return 1;
    }

    if (N % size != 0)
    {
        if (rank == 0) { fprintf(stderr, "N must be divisible by the number of MPI processes.\n"); }
        MPI_Finalize();
        return 1;
    }

    const unsigned seed = 920215;
    const int rows_per_proc = N / size;

    std::vector<double> A, b, x_ref;              // Полные данные (только на мастере)
    std::vector<double> local_A, local_b;         // Локальные куски строк

    std::vector<double> upper_A, upper_b, x(rank == 0 ? N : 0);
    if (rank == 0)
    {
        prepare_data(A, b, x_ref, N, seed);
        upper_A.resize(A.size());
        upper_b.resize(b.size());
    }
    const bool benchmark = argc == 3;
    if (rank == 0 && benchmark)
    {
        printf("N,p,repeat,forward_s,back_s,total_s,max_error,bcast_max_s\n");
    }

    for (int r = benchmark ? -1 : 0; r < repeats; ++r)
    {
        scatter_data(A, b, local_A, local_b, N, rows_per_proc);
        double broadcast_time = 0.0;
        const double t_forward = solve_forward_timed(local_A, local_b, N, rank, rows_per_proc, broadcast_time);
        gather_data(local_A, local_b, upper_A, upper_b, N, rows_per_proc);

        double max_broadcast_time = 0.0;
#ifdef LAB6_PROFILE
        MPI_Reduce(&broadcast_time, &max_broadcast_time, 1, MPI_DOUBLE, MPI_MAX, 0, MPI_COMM_WORLD);
#endif
        if (rank == 0)
        {
            const double start = MPI_Wtime();
            back_substitution(upper_A, upper_b, x, N);
            const double t_back = MPI_Wtime() - start;
            double max_err = 0.0;
            if (!check_solution(x, x_ref, N, max_err))
            {
                fprintf(stderr, "Incorrect solution: max error = %e\n", max_err);
                MPI_Abort(MPI_COMM_WORLD, 2);
            }
            if (!benchmark) { report_result(N, size, t_forward, t_back, max_err); }
            else if (r >= 0)
            {
                printf("%d,%d,%d,%.12f,%.12f,%.12f,%.12e,%.12f\n",
                       N, size, r + 1, t_forward, t_back, t_forward + t_back, max_err, max_broadcast_time);
            }
        }
    }

    MPI_Finalize();
    return 0;
}
