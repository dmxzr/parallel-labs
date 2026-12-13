MPIEXEC = mpirun
MPI_FLAGS ?=

check:
	python3 benchmark.py --check-only --launcher "$(MPIEXEC) $(MPI_FLAGS)"

run:
	python3 benchmark.py --launcher "$(MPIEXEC) $(MPI_FLAGS)"
	python3 plot.py

plot:
	python3 plot.py

report: plot
	typst compile report.typ report.pdf

.PHONY: check run plot report
