"""Day 1 package 6 (item 5): a person's remark goes before research that runs meanwhile.

A conversation call carries no priority; on a server with priority scheduling (background_priority set, as setup sets
it for the local model) research the person asked for now carries a lower urgency than talk and a higher one than
autonomous work. Without priority scheduling nothing is sent, as before."""
import pytest

from neuroscifi.inference import config as iconfig
from neuroscifi.inference.gateway import InferenceError
from neuroscifi.webcortex import reasoning as R
from test_day1_p6_writer_input import NOW, Q, _doc, _report


class Writer:
    def __init__(self, priority):
        self.cfg = iconfig.InferenceConfig(base_url="http://127.0.0.1:1/v1", model="m", reasoning=True,
                                           background_priority=priority)
        self.calls = []

    def locality(self):
        return ("loopback", "127.0.0.1")

    def structured(self, messages, schema, **kw):
        self.calls.append(kw)
        raise InferenceError("unavailable", "stand-in")


@pytest.mark.parametrize("priority, background, sent", [(10, False, 5), (10, True, 10), (0, False, None), (1, False, 1)])
def test_research_waits_behind_a_remark(priority, background, sent):
    gw = Writer(priority)
    R.apply(None, _report([_doc()]), None, question=Q, now=NOW, gateway=gw, background=background)
    assert gw.calls and gw.calls[0]["purpose"] == "research_answer" and gw.calls[0].get("priority") == sent
