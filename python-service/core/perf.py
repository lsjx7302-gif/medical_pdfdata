import time
from contextlib import contextmanager


@contextmanager
def timer(name):
    start = time.perf_counter()
    try:
        yield
    finally:
        cost = time.perf_counter() - start
        print(f"[TIME] {name}: {cost:.2f}s")
