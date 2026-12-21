"""Equal-size owner vs family concurrency control. No real model."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from collections import Counter
import json
import os
import tempfile
from unittest.mock import patch

from behavior import T, Long, instance, turn, store
from measure import stats, clock


def batch(path, shared):
    barrier = Barrier(4, timeout=20)
    with closing(instance.create(path, T)) as db:
        with instance.write(db):
            for j in range(4):
                for i in range(1000):
                    store.add_turn(
                        db,
                        person=f"{j + 1:016x}",
                        thread="dh_" + str(j) * 32,
                        surface="pocket",
                        said=f"The blue pencil is beside page {i}.",
                        reply="Fine.",
                        situation="casual",
                        detail={},
                        now=T - 50000 + i,
                    )

    def client(i):
        with closing(instance.connect(path)) as conn:
            who = f"{1 if shared else i + 1:016x}"
            for j in range(20):
                barrier.wait()
                start = clock()
                try:
                    turn.answer(
                        conn,
                        "good evening",
                        T + j,
                        person=who,
                        surface="pocket",
                        request=f"id-{i}-{j}",
                        gateway=Long(),
                    )
                    result = "ok"
                except turn.Unanswered as e:
                    result = str(e)
                yield result, 1000 * (clock() - start)

    with patch.dict(os.environ, NSF_LONG_CONTEXT="1"), ThreadPoolExecutor(4) as pool:
        allrows = [
            x
            for clientrows in pool.map(lambda i: list(client(i)), range(4))
            for x in clientrows
        ]
    return dict(
        results=dict(Counter(k for k, t in allrows)),
        wall=stats([t for k, t in allrows]),
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        print(
            json.dumps(
                [batch(Path(folder) / str(i), i % 2 == 0) for i in range(6)], indent=2
            )
        )
