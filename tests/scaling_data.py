"Synthetic scaling data shared by tests."

from uuid import UUID

TIMERS = {
    "time_update": 4.0,
    "time_collocate_spike_data": 1.0,
    "time_communicate_spike_data": 2.0,
    "time_deliver_spike_data": 3.0,
    "time_omp_synchronization_simulation": 0.5,
    "time_mpi_synchronization": 0.5,
}


def thread_scaling_values(detailed_timers: bool = True) -> dict[UUID, dict]:
    """Return values of 6 runs: 3 thread counts with 2 repetitions each."""
    values = {}
    for index, threads in enumerate([1, 1, 2, 2, 4, 4]):
        run: dict[str, float | None] = {
            "local_num_threads": threads,
            "threads_per_task": threads,
            "tasks_per_node": 1,
            "num_nodes": 1,
            "py_time_create": 1.0 + index,
            "py_time_connect": 2.0,
            "time_simulate": 10.0 / threads + index * 0.1,
            "model_time_sim": 1.0,
        }
        run.update({k: (v * threads if detailed_timers else None) for k, v in TIMERS.items()})
        values[UUID(int=index + 1)] = run
    return values
