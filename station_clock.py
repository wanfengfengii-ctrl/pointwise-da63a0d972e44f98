"""Clock entry point for elapsed-time scenarios."""
import time


def monotonic_ns():
    return time.monotonic_ns()
