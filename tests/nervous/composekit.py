"""What the tests of composites share: one individual whose real typed requests, carried by a scripted model, taught it
seven atomic skills in one class of place, and copies of it. Every skill is one the loop, Sleep's trials and the gate made."""
from contextlib import closing
import json
import sqlite3
from types import SimpleNamespace

from neuroscifi.instance import store
from neuroscifi.nervous import compose, config, grants, record, skills, trials

from nervous_loopkit import Clock, grant
from nervous_typedkit import Person, absent, exists, folder, make, move, renaming, there
from test_typed_derived import as_json, column, counting, setting, sorting

KEEP = {"keep/old.txt": "x\n"}                      # the same shape of place for every lesson: one class
CFG = config.NervousConfig(promotion="validated")


def in_place(ask):
    said, files, goal, calls = ask
    files = files if isinstance(files, dict) else {f: f"{f} body\n" for f in files}
    return said, {**files, **KEEP}, goal, calls


def removal(name):
    return f"Delete {name}", [name], [absent(name)], [("remove_file", {"path": name})]


LESSONS = {"folder": [folder(n) for n in ("reports", "drafts", "archive")],
           "rename": [renaming(a, b) for a, b in (("notes.txt", "ideas.txt"), ("draft.txt", "final.txt"),
                                                  ("todo.txt", "done.txt"))],
           "remove": [removal(n) for n in ("junk.txt", "tmp.txt", "bak.txt")],
           "sort": [sorting(n) for n in (1, 2, 3)], "column": [column(n) for n in (1, 2, 3)],
           "json": [as_json(n) for n in (1, 2, 3)], "count": [counting(n) for n in (1, 2, 3)],
           "ini": [setting(n) for n in (1, 2, 3)]}


def column_of(source, path, name="email"):
    return {"p": "column_of", "path": path, "source": source, "column": name}


def sorted_unique(source, path):
    return {"p": "sorted_unique", "path": path, "source": source}


def counted(source, path, word="ann"):
    return {"p": "counted", "path": path, "source": source, "word": word}


def rows_as_json(source, path):
    return {"p": "rows_as_json", "path": path, "source": source}


def ini_value(path, value="90"):
    return {"p": "ini_value", "path": path, "section": "server", "key": "port", "value": value}


def renamed(a, b):
    return [exists(b), absent(a)]


# The ten development pairs, fixed before any code of compose.py was written.
PAIRS = {
    "make a folder and move a file into it": ([there("trips"), *renamed("a.txt", "trips/a.txt")], ("folder", "rename")),
    "make a folder and rename a file": ([there("trips"), *renamed("a.txt", "b.txt")], ("folder", "rename")),
    "a column, then its lines sorted": ([column_of("p.csv", "m.txt"), sorted_unique("m.txt", "s.txt")], "input_changed"),
    "sorted lines, then a count in them": ([sorted_unique("n.txt", "s.txt"), counted("s.txt", "c.txt")], "input_changed"),
    "a column, then a count in it": ([column_of("p.csv", "m.txt"), counted("m.txt", "c.txt")], "input_changed"),
    "the rows as json and a column of one table": ([rows_as_json("p.csv", "p.json"), column_of("p.csv", "m.txt")],
                                                   ("json", "column")),
    "rename a table, then its column": ([*renamed("p.csv", "q.csv"), column_of("q.csv", "m.txt")], "input_changed"),
    "a setting and a rename": ([ini_value("app.ini"), *renamed("a.txt", "b.txt")], ("ini", "rename")),
    "sorted lines and a new folder": ([sorted_unique("n.txt", "s.txt"), there("trips")], ("sort", "folder")),
    # (this goal does not say which file became b.txt: the older skill takes the first check, so x.txt is the one renamed)
    "delete a file and rename another": ([absent("x.txt"), *renamed("a.txt", "b.txt")], ("rename", "remove"))}
BUILT = [name for name, (_goal, want) in PAIRS.items() if isinstance(want, tuple)]


def teach(tmp_path):
    """(the individual's file, {lesson name: skill id}, the class of its places)."""
    me = Person(tmp_path, risk_max="irreversible")
    named = {}
    for name, asks in LESSONS.items():
        before = {r["id"] for r in record.skills(me.db)}
        done = [me.ask(*in_place(a)) for a in asks]
        assert [d.outcome for d in done] == ["verified"] * 3
        me.sleep("cycle-" + name)
        (named[name],) = {r["id"] for r in record.skills(me.db, state="active")} - before
    env_class = record.skill(me.db, named["folder"])["env_class"]
    now = me.clock()
    me.db.close()
    return SimpleNamespace(path=me.path, named=named, env_class=env_class, now=now)


class Taught:
    """A copy of the taught individual, a test's own."""

    def __init__(self, learned, tmp_path):
        self.path, self.named, self.env_class, self.now = tmp_path / "one.sqlite", learned.named, learned.env_class, learned.now
        with closing(sqlite3.connect(learned.path)) as src, closing(sqlite3.connect(self.path)) as to:
            src.backup(to)
        self.db = store.open_existing(self.path)

    def clock(self):
        self.now += 60
        return self.now

    def row(self, name):
        return record.skill(self.db, self.named.get(name, name))

    def compose(self, goal, **kw):
        return compose.compose(self.db, goal, "files", self.env_class, **kw)

    def body(self, name="make a folder and rename a file"):
        out = self.compose(PAIRS[name][0])
        assert isinstance(out, dict), out
        return json.loads(json.dumps(out))

    def names(self, body):
        by = {v: k for k, v in self.named.items()}
        return tuple(by[pin["skill"]] for pin in body["uses"])

    def proposed(self, body=None, **kw):
        return skills.propose(self.db, body or self.body(), self.clock(), **kw)

    def tried(self, body=None, **kw):
        """A composite proposed and tried as any skill is: the settled word and its row."""
        skill_id = self.proposed(body, **kw)
        out = trials.evaluate(self.db, skill_id, self.clock(), cfg=CFG, db_path=self.path)
        return out["word"], record.skill(self.db, skill_id)

    def in_use(self, body=None):
        word, row = self.tried(body)
        assert word == "eligible", record.trials(self.db, row["id"])
        skills.promote(self.db, row["id"], self.clock(), by="validated", cfg=CFG)
        return self.row(row["id"])

    def sql(self, text, *values):
        with store.write(self.db):
            self.db.execute(text, values)


class Ticking(Clock):
    """A clock each reading of which is a little later, as the rows of a taught individual need."""

    def __call__(self):
        self.t += 0.001
        return self.t


class Asked(Taught, Person):
    """A copy of the taught individual that is asked for things in another folder than the one it was taught in, which it
    may no longer use."""

    def __init__(self, learned, tmp_path):
        super().__init__(learned, tmp_path)
        self.clock, self.ws = Ticking(learned.now + 60), tmp_path / "elsewhere"
        self.ws.mkdir()
        grants.revoke_all(self.db, self.clock(), by="owner_cli")
        self.grant = grant(self.db, now=self.clock(), environment="files", scope_value=str(self.ws), risk_max="irreversible")

    def texts(self):
        return {p.relative_to(self.ws).as_posix(): p.read_text() for p in sorted(self.ws.rglob("*")) if p.is_file()
                and ".nervous-trash" not in p.parts}


def trip(said="Create a folder named trips and rename a.txt to b.txt", folder="trips", src="a.txt", dst="b.txt"):
    """(request, files, goal, calls) of the first of BUILT, as Person.ask takes them."""
    return said, {src: "one\n", **KEEP}, [there(folder), *renamed(src, dst)], [make(folder), move(src, dst)]


def swap(said):
    """A removal and a rename, whose goal does not say which file became b.txt."""
    return said, {"a.txt": "one\n", "x.txt": "two\n", **KEEP}, [absent("x.txt"), *renamed("a.txt", "b.txt")], \
        [("remove_file", {"path": "x.txt"}), move("a.txt", "b.txt")]
