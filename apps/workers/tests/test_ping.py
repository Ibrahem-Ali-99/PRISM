from prism_workers.ping import worker_ready


def test_worker_ready() -> None:
    assert worker_ready() is True