"""Probe: multiprocessing's default start method here, and the methods there are (macOS's default is spawn since
Python 3.8). Safe: starts nothing."""
import multiprocessing

from _common import emit

NAME = "start_method"


def main():
    emit(NAME, "ok", {"default": multiprocessing.get_start_method(),
                      "available": multiprocessing.get_all_start_methods()})


if __name__ == "__main__":
    main()
