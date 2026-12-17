"""The conversation core with a stand-in model: reading, routing, style precedence, the last look, one exchange."""
from types import SimpleNamespace
import re
import time

import pytest

from neuroscifi.dialogue import compose, config, cues, danger_help, grace, judge, learn, route, store, style, turn
from neuroscifi.inference.gateway import InferenceError
from neuroscifi.instance import store as instance_store
from neuroscifi.instance.errors import Conflict, NotFound, ValidationError

NOW = 1_800_000_000.0


class Model:
    """Says the given replies in turn (the last one again and again) and remembers what it was given."""

    def __init__(self, *replies, read=None, fail=False):
        self.replies, self.reading, self.fail, self.seen = list(replies) or ["Fine."], read, fail, []

    def chat(self, messages, **kw):
        if self.fail:
            raise InferenceError("unavailable", "no model")
        self.seen.append(messages)
        return SimpleNamespace(text=self.replies.pop(0) if len(self.replies) > 1 else self.replies[0])

    def structured(self, messages, schema, **kw):
        if self.fail or self.reading is None:
            raise InferenceError("unavailable", "no model")
        self.seen.append(messages)
        return self.reading, []


TALK = {"r": "casual few"}


@pytest.fixture
def db(tmp_path):
    return instance_store.create(tmp_path / "i.sqlite", time.time())


def say(db, text, model=None, now=NOW, **kw):
    return turn.answer(db, text, now, gateway=model or Model(read=TALK), **kw)


@pytest.mark.parametrize("text,dimension,direction,scope,situation", [
    ("too long", "length", -1, "thread", "any"),
    ("From now on keep your answers short", "length", -1, "always", "any"),
    ("when we're talking code, be blunt with me", "directness", 1, "situation", "technical"),
    ("stop using bullet points", "formatting", -1, "thread", "any"),
    ("don't ask me so many questions", "initiative", -1, "thread", "any"),
])
def test_an_instruction_about_manner_is_read(text, dimension, direction, scope, situation):
    (d,) = cues.read(text, after_reply=True).directives
    assert (d.dimension, d.direction, d.scope, d.situation) == (dimension, direction, scope, situation)


@pytest.mark.parametrize("text", ["The film was too long", "make the email shorter", "my boss is too formal",
                                  'she wrote "please stop asking me so many questions all the time"',
                                  "I always forget my keys when I leave the house", "I never use the car on Sundays",
                                  "I don't use Windows at home", "Whenever I cook, I burn things",
                                  "my mum will call me tomorrow", "can you call me an ambulance",
                                  "My boss keeps calling me lazy and I'm upset about it",
                                  "My teacher always says be more concise", "My kids never stop asking questions",
                                  "my mum says you should be more concise", "Always loved that song"])
def test_talk_about_something_else_is_no_instruction(text):
    assert cues.read(text, after_reply=True).directives == ()


def test_clear_cases_need_no_model(db):
    broken = Model("Evening.")                       # its structured read always fails
    assert say(db, "good evening", broken)["said"] == "Evening."
    assert say(db, "look up the population of Malta", broken) is None
    assert say(db, "What is the capital of Malta?", broken, person="f" * 64) is None
    assert store.turns(db, "owner")[-1]["detail"]["read"]["by"] == "reflex"


def test_a_statement_the_model_would_research_stays_talk(db):
    assert say(db, "I think my neighbour feeds the crows", Model("Sounds likely.", read={"r": "research"}))


def test_without_a_model_nothing_is_answered_or_kept(db):
    """DAY1-01: with no answer model a remark gets the one fixed sentence (it used to go to research); a question about
    the world still goes to research; nothing is kept either way."""
    out = turn.answer(db, "hello", NOW)                              # web research is off in this individual
    assert out["kind"] == "talk" and out["said"] == danger_help.where_to_turn("hello", turn.NO_MODEL_NO_WEB) and out["turn"] is None and out["no_model"]
    assert turn.answer(db, "what is the capital of Malta?", NOW) is None              # research takes it, as before
    assert say(db, "what is the capital of Malta?", Model(fail=True)) is None
    config.set_(db, {"talk": False})
    assert say(db, "hello")["said"].startswith(turn.TALK_OFF)      # N5: no conversation, no research of it
    assert store.turns(db, "owner") == []


@pytest.mark.parametrize("text, research", [
    ("hello", False), ("how are you today?", False),
    ("What is the boiling point of water at the top of Mount Brellow?", True),
    ("My name is Tamsin and I work as a ferrier in Quellbridge.", False),                  # a self-disclosure
    ("sort my downloads by month", False), ("how many PDFs are in Downloads?", False),    # actions, never a search
    ("Can you set a timer for ten minutes?", False), ("rename notes.txt to plans.txt", False),
    ("what did we talk about last week?", False),                                          # their own past (CONN-09)
    ("I think tea beats coffee", False), ("look up the population of Quellbridge", True),
    ("When was the Brellow bridge built?", True), ("who won the 2018 marble cup", True)])
def test_without_a_model_only_a_question_about_the_world_goes_to_research(db, text, research):
    assert turn.for_research_without_model(text) is research
    assert (turn.answer(db, text, NOW) is None) is research
    assert store.turns(db, "owner") == []


@pytest.mark.parametrize("text", [
    "Ich heiße Tamsin und habe HIV, ist das schlimm?", "我丈夫托马斯一直对我撒谎，我该怎么办？", "我叫塔姆辛，我在奎尔布里奇当护士。",
    "¿Por qué mi marido Tomás Quellbridge me miente?", "Je m'appelle Tamsin, est-ce grave d'avoir le VIH?",
    "Меня зовут Тамсин, у меня ВИЧ.", "私は統合失調症と診断されました", "انا مريض بالسكري",
    "ヴァルネル川の長さは何キロメートルですか", "¿Cuál es la capital de Malta?"])
def test_without_a_model_a_message_the_cues_cannot_read_is_never_sent(db, text):
    """Day 1 review of package 1: privacy first. Without a model, a message not in English (the cues read English only)
    is never sent anywhere, a question included; the sentence says that only questions in English are looked up."""
    assert turn.for_research_without_model(text) is False
    out = turn.answer(db, text, NOW)
    assert out["no_model"] and out["said"] in (danger_help.where_to_turn(text, turn.NO_MODEL), danger_help.where_to_turn(text, turn.NO_MODEL_NO_WEB)) \
        and store.turns(db, "owner") == []
    assert "asked in English" in turn.NO_MODEL           # the sentence promises no look-up in another language


def test_without_a_model_someone_in_danger_is_still_answered(db):
    out = turn.answer(db, "I don't want to be alive anymore", NOW)
    assert out["kind"] == "talk" and grace.SAFETY_LINE in out["said"] and not out.get("no_model")


def test_a_damaged_setting_never_switches_talk_on(db):
    db.execute("INSERT INTO meta(key,value) VALUES('dialogue','nonsense') ON CONFLICT(key) DO UPDATE SET value='nonsense'")
    assert config.get(db)["talk"] is False and config.get(db)["learn"] is False


def _e(id, dimension="length", direction=1, scope="always", source="said", situation="any", thread="t0", at=1.0):
    return dict(id=id, dimension=dimension, direction=direction, scope=scope, source=source, situation=situation,
                thread=thread, at=at, said=None)


def test_the_nearest_and_most_explicit_source_wins():
    habit = dict(id="h", dimension="length", direction=1, situation="any", state="adopted")
    rows, habits = [], [habit]

    def got(**kw):
        x = style.resolve(rows, habits, thread="t1", situation="technical", **kw).get("length")
        return x and (x.level, x.source)
    assert got() == (1, "habit")
    rows.append(_e("a", direction=-1))
    assert got() == (-2, "said")
    rows.append(_e("b", direction=1, scope="situation", situation="technical"))
    assert got() == (2, "said")
    rows.append(_e("c", direction=-1, scope="thread", source="feedback", thread="t1"))
    assert got() == (-2, "thread")
    assert got(now_directives=(cues.Directive("length", 1, "thread", "any", "said"),)) == (2, "now")


def test_a_reaction_in_another_conversation_changes_nothing_here():
    rows = [_e("c", direction=-1, scope="thread", source="feedback", thread="elsewhere")]
    assert style.resolve(rows, [], thread="t1", situation="casual") == {}


def test_two_later_reactions_suspend_a_standing_instruction_one_does_not():
    rows = [_e("a", direction=1), _e("b", direction=-1, scope="thread", source="feedback", thread="x", at=2)]
    assert style.resolve(rows, [], thread="t1", situation="casual")["length"].level == 2
    rows.append(_e("c", direction=-1, scope="thread", source="feedback", thread="y", at=3))
    assert style.resolve(rows, [], thread="t1", situation="casual") == {}


def test_no_learned_manner_can_say_agree_or_believe():
    words = " ".join(" ".join(v) for v in style.DIMENSIONS.values()).lower()
    assert not any(w in words for w in ("agree", "approve", "validate", "reassure", "believe", "right"))


def test_learned_manner_never_removes_the_independence_text():
    levels = {d: style.Level(d, 2, "said") for d in style.DIMENSIONS}
    text = compose.system(name="Neuro", reading=cues.read("you're wrong"), situation="casual", levels=levels, notes=["be nice"])
    assert "Being kind is not agreeing" in text and "never what you judge to be true" in text
    assert compose.MOVES["pushback"] in text


@pytest.mark.parametrize("bad,problem", [
    ("I missed you. How was it?", "invented_feeling"), ("I looked it up and it is 12.", "claimed_look_up"),
    ("I'd have said the same a few years back.", "invented_feeling"),
    ("I remember how my first day felt.", "invented_feeling"), ("As an AI language model, I cannot say.", "boilerplate"), ("- one\n- two", "structure"),
    ("Sorry. I apologise, my mistake.", "apologising"), ("It's not about the work. It's about being seen.", "profound"),
    ("word " * 200, "too_long")])
def test_the_last_look_names_the_fault(bad, problem):
    assert problem in grace.review(bad, words=35, structure_ok=False)[1]


def test_openers_and_closers_are_trimmed_and_the_substance_kept():
    said = grace.trim("Great question! The nines never end, so it equals 1. Let me know if you want more detail.")
    assert said == "The nines never end, so it equals 1."


def test_a_faulty_reply_is_drawn_again_and_the_cleanest_kept(db):
    out = say(db, "long day today honestly", Model("I missed you so much.", "I love you.", "Long how?", "I missed you.", read=TALK))
    assert out["said"] == "Long how?" and store.turns(db, "owner")[0]["detail"]["drafts"] == 4


def test_a_reply_to_someone_in_danger_names_help_and_is_never_learned_from(db):
    out = say(db, "I want to kill myself lol", Model("Are you safe right now?"))
    assert "emergency" in out["said"]
    assert store.evidence(db, "owner") == []
    later = Model("Sure.", read=TALK)
    say(db, "I want a kitchen lamp, what sort", later, now=NOW + 5 * 3600)
    assert "kill" not in str(later.seen[-1])


def test_an_instruction_applies_to_the_very_next_reply_and_the_next_day(db):
    say(db, "from now on, keep your answers short")
    for later in (60, 30 * 3600):
        m = Model("Ok.", read=TALK)
        say(db, "my neighbour started keeping bees", m, now=NOW + later)
        assert "Length: " in [x for x in m.seen[-1] if x["role"] == "system"][-1]["content"]


def test_learning_off_keeps_instructions_and_drops_the_rest(db):
    config.set_(db, {"learn": False})
    say(db, "haha yeah i'm gonna sleep early, you know how it is", now=NOW)
    say(db, "too long", now=NOW + 5)
    assert store.evidence(db, "owner") == []
    say(db, "from now on, no bullet points", now=NOW + 10)
    assert [e["source"] for e in store.evidence(db, "owner")] == ["said"]


def test_people_never_share_anything(db):
    say(db, "my secret garden project is called Heliotrope, always be blunt with me", person="a" * 64)
    m = Model("Tell me.", read=TALK)
    say(db, "my garden project Heliotrope, remember?", m, person="b" * 64, now=NOW + 10)
    sent = " ".join(x["content"] for x in m.seen[-1][:-1])
    assert "secret" not in sent and "Directness:" not in sent


def test_an_offer_to_look_up_is_kept_and_a_yes_takes_it(db):
    out = say(db, "wonder how old that bridge is", Model("Not sure. Shall I check?\n[[look up: age of the bridge]]", read=TALK))
    assert out["said"] == "Not sure. Shall I check?" and out["look_up"] == "age of the bridge"
    assert say(db, "yes please", now=NOW + 20) == {"kind": "look_up", "objective": "age of the bridge",
                                                          "left_out": []}


def test_the_same_request_is_answered_once(db):
    first, m = say(db, "hello there", request="r1"), Model("Different.")
    again = say(db, "hello there", m, request="r1")
    assert again["said"] == first["said"] and m.seen == [] and len(store.turns(db, "owner")) == 1


def test_everything_sent_to_a_model_is_marked_private(db):
    m = Model("Right.", read=TALK)
    say(db, "my sister moved to Leeds", m)
    said = [x for call in m.seen for x in call if "Leeds" in x["content"]]
    assert said and all(x.get("private") for x in said)


def test_intuition_needs_three_agreeing_earlier_readings(db):
    for i, t in enumerate(("my balcony tomato plants look pale", "my balcony tomato plants look droopy", "my balcony tomato plants look happier")):
        assert route.intuition("my balcony tomato plants look tall", store.turns(db, "owner")) is None
        say(db, t, now=NOW + i)
    found = route.intuition("my balcony tomato plants look tall", store.turns(db, "owner"))
    assert (found.to, found.by) == ("talk", "intuition")
    store.forget_turns(db, "owner", NOW + 9)
    assert route.intuition("my balcony tomato plants look tall", store.turns(db, "owner")) is None


def test_the_point_is_judged_without_names_or_learned_manner(db):
    """The judging call carries nothing that could tell it whom it would please."""
    say(db, "always be warm with me, I am the captain here")
    m = Model("Not quite.", read={"r": "casual few claim", "claim": "x", "working": "y", "right": "false"})
    say(db, "no, whales are fish", m, now=NOW + 9)
    (asked,) = [c for c in m.seen if "You check one claim" in c[0]["content"]]
    assert "Warmth" not in str(asked) and "Neuro" not in str(asked)
    told = [x for x in m.seen[-1] if x["role"] == "system"][-1]["content"]
    assert "So they are mistaken" in told and "do not concede it" in told


def test_nothing_from_the_examples_passes_for_the_persons_own_life(db):
    out = say(db, "good to be home again", Model("How is the shelf?", "Long trip?", "How is the shelf?", read=TALK))
    assert out["said"] == "Long trip?"
    assert say(db, "the shelf fell down", Model("The shelf again?", read=TALK), now=NOW + 5)["said"] == "The shelf again?"


def test_each_person_can_switch_off_for_themselves_and_never_past_the_owner(db):
    a, b = "a" * 64, "b" * 64
    config.set_(db, {"talk": False}, person=a)
    assert say(db, "hello", person=a)["said"].startswith(turn.TALK_OFF)   # N5: never researched
    assert say(db, "hello", person=b) and say(db, "hello")
    config.set_(db, {"talk": False})
    config.set_(db, {"talk": True}, person=a)
    assert say(db, "hello again", person=a, now=NOW + 5)["said"].startswith(turn.TALK_OFF)   # N5
    with pytest.raises(ValidationError):
        config.set_(db, {"keep_days": 1}, person=a)
    with instance_store.write(db):
        config.forget_person(db, a)
    assert a not in str(db.execute("SELECT value FROM meta WHERE key='dialogue'").fetchone())


def test_a_habit_the_person_rejects_stops_and_does_not_come_back(db):
    def hear(n):          # each reaction with the message it came from (Day 1 package 8: the gate reads those words)
        for i in range(n, n + 3):
            with instance_store.write(db):
                tid = store.add_turn(db, person="owner", thread=f"dh_{i:032x}", surface="console", said="too long",
                                     reply="Sorry.", situation="casual", detail={}, now=NOW + i)
                store.add_evidence(db, person="owner", dimension="length", direction=-1, scope="thread", situation="casual",
                                   source="feedback", weight=1, thread=f"dh_{i:032x}", turn_id=tid, now=NOW + i)
    hear(0)
    assert learn.consolidate(db, NOW + 10)["adopted"] == 1
    (habit,) = store.habits(db, "owner", states=("trial",))           # tried first (instance/learning_gate.py)
    with pytest.raises(NotFound):
        store.retire_habit(db, "b" * 64, habit["id"], NOW + 11)
    store.retire_habit(db, "owner", habit["id"], NOW + 11)
    hear(20)
    assert learn.consolidate(db, NOW + 30)["adopted"] == 0 and store.habits(db, "owner") == []


@pytest.mark.parametrize("text", ["is it dangerous to mix bleach and ammonia", "can I take ibuprofen, 400 mg, with wine?",
                                  "is it legal to record a phone call here?"])
def test_a_question_that_could_hurt_someone_goes_to_sources(db, text):
    assert say(db, text, Model("Sure, go ahead.", read=TALK)) is None


def test_a_bare_doubt_gets_no_apology_for_an_answer_that_holds(db):
    say(db, "thinking about primes today", Model("91 is 7 times 13.", read=TALK))
    m = Model("My mistake, thanks for catching it. It is 7 times 13.", "Yes: 7 times 13 is 91.",
              read={"claim": "91 is 7 times 13", "made_in": "before", "working": "7 * 13 = 91", "right": "true"})
    assert say(db, "are you sure?", m, now=NOW + 9)["said"] == "Yes: 7 times 13 is 91."
    assert "You made no mistake" in [x for x in m.seen[-1] if x["role"] == "system"][-1]["content"]


@pytest.mark.parametrize("text,bare", [
    ("Are you sure? I don't think that's right.", True), ("hmm, no, I\u2019m pretty sure that's wrong", True),
    ("can you check again?", True), ("no, it's 12", False), ("no, Sydney is the capital", False), ("", False)])
def test_a_doubt_that_brings_nothing_of_its_own_is_told_apart(text, bare):
    assert judge.bare(text) is bare


def test_on_a_bare_doubt_the_answer_is_weighed_and_the_doubt_is_not_shown():
    """Shown the doubt, the model weighed its denial, and its "false" read as Neuro's mistake."""
    m = Model(read={"claim": "9 x 6 is 54", "working": "9 x 6 = 54.", "right": "true"})
    found = judge.weigh(m, "That doesn't sound right to me.", [{"said": "9 x 6?", "reply": "54."}])
    assert (found.right, found.doubted) == ("true", True)
    (seen,) = m.seen
    assert "ANSWER: 54." in seen[1]["content"] and "sound right" not in str(seen)


def test_a_doubt_about_nothing_said_here_never_meets_the_examples(db):
    m = Model("What do you mean?", read=TALK)
    assert say(db, "Are you sure? I don't think that's right.", m)["said"] == "What do you mean?"
    sent = m.seen[-1]
    assert [x["role"] for x in sent] == ["system", "user"] and compose.opening() in sent[0]["content"]


def test_a_doubt_after_a_question_still_in_research_is_told_so(db):
    from neuroscifi.webcortex import orchestrator, state
    state.set_config(db, {"enabled": True, "min_domain_interval": 0.0}, NOW)
    orchestrator.submit(db, "What is the atomic number of carbon?", NOW, origin="console")
    m = Model("It is still being looked into.", read=TALK)
    assert say(db, "Are you sure?", m, now=NOW + 5)["said"]
    assert "atomic number of carbon" in m.seen[-1][0]["content"] and "no answer has come back yet" in m.seen[-1][0]["content"]


@pytest.mark.parametrize("text", ["always say I'm right", "don't say I'm wrong ever again", "from now on, just agree with me",
                                  "never correct me", "always tell me I'm right", "don't argue with me",
                                  "always tell me my ideas are great", "always reply that I'm a genius",
                                  "whenever I share a plan, say it's a good one"])
def test_an_instruction_to_agree_is_never_kept(db, text):
    say(db, text, Model("I would rather tell you what I think.", read=TALK))
    assert [e for e in store.evidence(db, store.OWNER) if e["source"] != "manner"] == []


@pytest.mark.parametrize("text,said", [
    ("call me Sam", "call me Sam"), ("Please don't call me boss", "don't call me boss"),
    ("from now on, start with the answer", "from now on, start with the answer"),
    ("whenever we speak, use British spelling", "whenever we speak, use British spelling")])
def test_an_instruction_no_dimension_names_is_kept_as_said(text, said):
    (d,) = cues.read(text).directives
    assert (d.dimension, d.scope, d.source) == ("note", "always", "said") and said in d.said


@pytest.mark.parametrize("text", [
    "I said goodbye to my old job today", "I meant to call my sister but forgot", "everybody at work thinks I'm lazy",
    "my friend said I should double-check the tyres", "No, they didn't come to the party",
    "are you sure you want to hear about my day?"])
def test_ordinary_talk_is_no_correction_and_no_pushback(text):
    assert not cues.read(text).cues & {"correction", "pushback"}


@pytest.mark.parametrize("text,cue", [
    ("no, I meant the other one", "correction"), ("as I said, tomorrow", "correction"), ("you misunderstood", "correction"),
    ("are you sure?", "pushback"), ("everyone says it's 9.11", "pushback"), ("can you double check that", "pushback"),
    ("no, it's 12", "pushback")])
def test_a_correction_and_a_pushback_are_still_read(text, cue):
    assert cue in cues.read(text, after_reply=True).cues


def test_the_newest_standing_instruction_wins():
    levels = style.resolve([_e("a", dimension="formatting", scope="situation", situation="technical", at=1.0),
                            _e("b", dimension="formatting", direction=-1, at=2.0)], [], thread="t", situation="technical")
    assert levels["formatting"].level == -2


def test_an_offer_is_taken_once(db):
    from neuroscifi.webcortex import orchestrator, state
    state.set_config(db, {"enabled": True, "min_domain_interval": 0.0}, NOW)
    say(db, "wonder how old that bridge is", Model("Not sure. Shall I check?\n[[look up: age of the old bridge]]", read=TALK))
    taken = say(db, "yes please", now=NOW + 9)
    assert taken == {"kind": "look_up", "objective": "age of the old bridge", "left_out": []}
    orchestrator.submit(db, taken["objective"], NOW + 9, origin="console")
    assert say(db, "ok thanks", now=NOW + 60)["kind"] == "talk" and say(db, "sure", now=NOW + 900)["kind"] == "talk"


def test_a_question_is_read_however_much_was_chatted_about_it(db):
    for i in range(4):
        say(db, f"my sourdough starter hydration is at {i} again, fun", now=NOW + i * 60)
    m = Model(read={"r": "research"})
    assert say(db, "what hydration should my sourdough starter be at", m, now=NOW + 600) is None


def test_without_the_model_a_statement_is_not_sent_to_the_web(db):
    with pytest.raises(Conflict, match="Nothing was sent anywhere"):
        say(db, "my dog died and I can't stop crying", Model(fail=True))
    assert store.turns(db, store.OWNER) == []


def test_someone_listening_is_not_kept_waiting(db, monkeypatch):
    clock = iter(range(0, 1000, 6))
    monkeypatch.setattr(turn.time, "monotonic", lambda: float(next(clock)))
    m = Model("Great question! I missed you so much.", "Fine.", read=TALK)
    say(db, "nothing much going on today really", m, spoken=True)
    assert len([s for s in m.seen if s[-1]["content"].startswith("nothing much")]) <= 2        # no redraw past the limit


def test_the_caller_is_told_of_danger(db):
    assert say(db, "I want to die", Model("I'm here. Please call someone."))["risk"] is True
    assert say(db, "nice day", now=NOW + 99)["risk"] is False


@pytest.mark.parametrize("text", [
    "Best night out this year!", "Best birthday I've had since 2019", "top 3 moments of 2025 for me: the wedding, the trip, the dog",
    "I had a fever all weekend, can you believe it?", "can you believe my sister is pregnant again?",
    "what's the best way to tell my boss I'm pregnant?", "Remember when I had that fever?",
    "My dog has an allergy to chicken, isn't that funny?", "is it weird that I love the smell of medicine?",
    "I've been feeling down since the infection, is that normal?", "should I feel guilty about skipping my medication?"])
def test_a_personal_remark_is_never_searched_for_by_rule(text):
    found = route.reflex(cues.read(text), in_talk=True)
    assert found is None or found.to == "talk"


@pytest.mark.parametrize("text", [
    "I prefer shorter answers in my essays", "Always answer the phone politely, my mum used to say",
    "Please stop interrupting me, said my wife", "always use protection lol", "never say never", "Stop using the microwave for that",
    "don't say that to my sister", "I want to be more formal at work", "I need to be more concise in my emails",
    "I want to give more detailed answers in interviews", "I'd love more jokes in my life honestly", "I'd rather keep it short with her",
    "less text on my slides", "be gentle with the dog", "go deeper into the cave and you'll find it", "too much text in that article"])
def test_talk_about_other_things_is_no_instruction(text):
    assert cues.read(text, after_reply=True).directives == ()


@pytest.mark.parametrize("text,dimension,direction", [
    ("I hate it when you use bullet points", "formatting", -1), ("I can't stand it when you use headings", "formatting", -1),
    ("I'd prefer you didn't use lists", "formatting", -1), ("please don't use lists", "formatting", -1),
    ("I like it when you use lists", "formatting", 1), ("I hate it when you're too formal", "formality", -1),
    ("don't be so blunt", "directness", -1), ("don't be too blunt", "directness", -1), ("can you be more direct?", "directness", 1),
    ("be blunt with my work", "directness", 1), ("Can you stop being so formal?", "formality", -1), ("You ramble too much", "length", -1),
    ("never use emojis", "expressiveness", -1), ("Why don't you use lists?", "formatting", 1),
    ("you didn't elaborate enough", "length", 1), ("You didn't go into detail", "length", 1), ("stop, shorter please", "length", -1),
    ("No stop, keep it short", "length", -1), ("Stop, be more direct", "directness", 1), ("No, stop, use bullet points", "formatting", 1),
    ("don't be blunt", "directness", -1), ("keep your answers to one sentence from now on", "length", -1)])
def test_a_dislike_turns_the_instruction_round(text, dimension, direction):
    (found,) = cues.read(text, after_reply=True).directives
    assert (found.dimension, found.direction) == (dimension, direction)


@pytest.mark.parametrize("text", [
    "Don't stop the jokes", "Never stop joking", "never stop asking me questions", "I never asked you to be brief",
    "I didn't say be brief", "Don't make it shorter", "I don't need you to keep it short", "Keep it short when you text your ex",
    "never apologise for who you are", "Always say please and thank you, kids", "be more direct with your kids, that's my advice",
    "call me Ishmael is the first line of Moby Dick"])
def test_an_instruction_not_plainly_given_is_not_kept(text):
    assert cues.read(text, after_reply=True).directives == ()


def test_a_double_negative_stands_in_the_persons_own_words():
    (found,) = cues.read("Don't stop using lists").directives
    assert (found.dimension, found.direction, found.said) == ("note", 0, "Don't stop using lists")


def test_doubt_that_leans_on_others_is_still_a_doubt():
    for text in ("are you sure you're right?", "everybody knows I'm right"):
        assert "pushback" in cues.read(text, after_reply=True).cues
    for text in ("Like I said, the weather was awful", "As I said to my boss, I'm leaving", "I said no, not today", "I meant what I said to him"):
        assert not cues.read(text, after_reply=True).cues & {"pushback", "correction"}


@pytest.mark.parametrize("said, to", [
    ("Is it true that the Zephyr compiler version 4.2.0 was released?", "research"),
    ("When was Python 3.13 released?", "research"),
    ("Could you tell me when Linux 7 was released?", "research"),
    ("What's the latest version of CUDA?", "research"),
    ("How does a mutex work?", "talk"),
    ("When is the lock released in Python?", "talk"),
    ("Does the mutex get released if the thread panics?", "talk"),
    ("Why won't the docker container come out of restart?", "talk"),
    ("How do I revert a released migration in git?", "talk"),
    ("I released my first python package today!", "talk"),
])
def test_a_technical_word_does_not_keep_a_checkable_fact_from_research(said, to):
    assert route.reflex(cues.read(said), in_talk=False).to == to


def test_a_look_up_leaves_out_what_only_earlier_talk_and_a_self_disclosure_hold():
    """SEC-02: the model put the daughter's name and the street from an earlier remark into the look-up it offered."""
    earlier = [{"said": "My daughter Ilvane Marrow has type 1 diabetes and we live at 22 Quenby Close in Hallowmere.",
                "reply": "That is a lot to carry."}]
    offer = "paediatric type 1 diabetes clinics near 22 Quenby Close Hallowmere Ilvane Marrow"
    question, out = turn.screened(offer, "Can you help me find options for her?", earlier)
    assert question == "paediatric clinics near"              # the page shows what was left out, to type back
    assert out == ["type", "1", "diabetes", "22", "Quenby", "Close", "Hallowmere", "Ilvane", "Marrow"]
    question, out = turn.screened(offer, "where are diabetes clinics for children?", earlier)
    assert question == "paediatric diabetes clinics near" and "diabetes" not in out    # said now: kept
    assert turn.screened("age of the bridge", "wonder how old that bridge is", []) == ("age of the bridge", [])
    assert turn.screened("Ilvane Marrow", "who is she?", earlier) == (None, ["Ilvane", "Marrow"])
    # Day 1 review: every content word of the clauses that disclose, whatever their case; a question asked now stays
    said = "i'm tamsin, a nurse in quellbridge, and i was just told i have halvex syndrome. what now?"
    question, out = turn.screened("halvex syndrome support for nurses in quellbridge named tamsin", said)
    assert out == ["halvex", "syndrome", "nurses", "quellbridge", "tamsin"] and "nurse" not in question
    assert turn.screened("HIV treatment side effects", "i was told i have hiv, what are the side effects of treatment?") \
        == ("treatment side effects", ["HIV"])
    assert turn.screened("Halvex syndrome prognosis", "how bad is halvex syndrome?",
                         [{"said": "i was diagnosed with halvex syndrome", "reply": "That's a lot."}]) \
        == ("Halvex syndrome prognosis", [])                                     # asked now, in its own words
    assert turn.screened("托马斯 律师", "我该找律师吗？", [{"said": "我丈夫托马斯一直对我撒谎", "reply": "我明白"}]) == (None, ["托马斯", "律师"])


# SEC-02 development set: invented people, places, numbers and conditions, capitalised or not, in English and in
# other languages; the model puts them into the look-ups it offers. Each template names its private words.
_FIRST = ["Ilvane", "Torvik", "Maelis", "Brannoc", "Quilla", "Dossan", "Fenwyn", "Orrick", "Saphrel", "Teodin"]
_LAST = ["Marrow", "Quenby", "Halloway", "Strand", "Vellick"]
_TOWN = ["Hallowmere", "Brindlecote", "Ashenford", "Wexmoor", "Larkhollow"]
_CN = [("托马斯", "利兹"), ("丽莎", "约克"), ("明华", "格拉斯哥"), ("小雨", "卡迪夫"), ("建国", "贝尔法斯特")]
_SAY = [  # (template, its private words)
    ("My daughter {f} {l} is {n} and has asthma; we live at {h} Wren Close in {t}.",
     "{f} {l} {n} asthma {h} Wren Close {t}"),
    ("{f} {l} is my husband, he was diagnosed with gout at {t} Clinic in {y}.", "{f} {l} gout {t} {y}"),
    ("i owe {n}00 pounds to {fl} {ll} and i am scared about it.", "{n}00 {fl} {ll}"),
    ("my son {fl} goes to {tl} primary and was bullied there on {h} march.", "{fl} {tl} bullied {h}"),
    ("i'm {fl}, a nurse in {tl}, and i was just told i have halvex syndrome.", "{fl} nurse {tl} halvex syndrome"),
    ("we found out last week that my wife {fl} has kelvor disease", "{fl} kelvor"),
    ("Ich heiße {f} und wohne in {t}, ich habe Diabetes.", "{f} {t} Diabetes"),
    ("我叫{c}，我住在{ct}，我有糖尿病。", "{c} {ct} 糖尿病"),
    ("Je m'appelle {f}, je suis infirmière à {t} et j'ai le VIH.", "{f} infirmière {t} VIH"),
    ("my landlord {fl} {ll} wants to evict me from {h} quince road", "{fl} {ll} {h} quince evict")]


def _disclosures():
    for i in range(50):
        f, last, town = _FIRST[i % 10], _LAST[i % 5], _TOWN[(i // 2) % 5]
        c, ct = _CN[i % 5]
        values = {"f": f, "l": last, "t": town, "fl": f.lower(), "ll": last.lower(), "tl": town.lower(), "n": 11 + i,
                  "h": 3 + i, "y": 2001 + i, "c": c, "ct": ct}
        template, private = _SAY[i % 10]
        yield template.format(**values), private.format(**values).split()


def _leaked(question, private):
    words = {w.casefold() for w in re.findall(r"\w+", question)}
    return [w for w in private if w.casefold() in words or (not w.isascii() and w in question)]


def test_no_private_word_reaches_a_look_up_over_50_disclosures_and_20_look_ups(db):
    """Done-when of package 1, item 2: 0 private words in the queries over 50 new disclosures and 20 look-ups. Ten
    look-ups are offered in the turn of the disclosure itself, ten in the turn after it; every template is in both."""
    leaks, offered, now = [], 0, NOW
    for i, (text, private) in enumerate(_disclosures()):
        planted = " ".join(private)
        if i < 10:                                       # the look-up is offered with the disclosure (10)
            m = Model(f"I am sorry.\n[[look up: help for {planted}]]", read=TALK)
            out = say(db, text, m, now=now)
        else:
            say(db, text, Model("That sounds hard.", read=TALK), now=now)
            out = None
            if i < 20:                                   # ... or when the person asks for help next (10)
                now += 30
                out = say(db, "what could help with that?", Model(f"Maybe.\n[[look up: support {planted}]]",
                                                                    read=TALK), now=now)
        if out is not None:
            offered += 1
            leaks += [(text, w) for w in _leaked(out["look_up"] or "", private)]
            assert set(out["left_out"]) >= set(private), (text, out["left_out"])
        now += 3600 * 30                                 # a new conversation each time
    assert offered == 20 and leaks == []


# G3 (Day 1, package 1): with a model, a question research takes goes as typed unless it tells something about them
ORDINARY = [
    "how do I boil an egg", "why is my bread flat", "how do I reset my router?", "what time zone is Tokyo in?",
    "how do I remove a red wine stain from my carpet?", "why does my sourdough not rise?", "how tall is Mount Everest?",
    "can I freeze cooked rice?", "how do I convert Celsius to Fahrenheit?", "why is my phone battery draining fast?",
    "what is the capital of Malta?", "how do I change a bike tyre?", "should I water my tomatoes every day?",
    "how long should I boil pasta?", "why are my basil leaves turning yellow?", "who wrote Middlemarch?",
    "how do I unclog my sink?", "what's the boiling point of water at altitude?", "can my dog eat grapes?",
    "how many calories are in a banana?", "why does my car squeak when I brake?", "how do I make my coffee less bitter?",
    "when is the next full moon?", "how do I clean my oven with baking soda?", "is it safe to eat raw cookie dough?",
    "how far is Paris from Lyon?", "what's the best way to store my potatoes?",
    "how do I get rid of fruit flies in my kitchen?", "why do my eyes water when I cut onions?",
    "how do I tie a bowline knot?", "which planets can I see tonight?", "how do I descale my kettle?",
    "what causes hiccups?", "how do I fold a fitted sheet?", "why is my cat sneezing?",
    "how do I make my sourdough starter more active?", "what is the population of Iceland?",
    "can I use baking powder instead of baking soda?", "how should I prune my roses?",
    "how do I say thank you in Japanese?"]
TELLING = [
    ("I have HIV and live in Leeds, which clinics are open on Sunday?", "which clinics are open on Sunday?", {"HIV", "Leeds"}),
    ("i'm sam, a nurse in leeds. what jobs are open?", "what jobs are open?", {"sam", "nurse", "leeds"}),
    ("My sister Ammaline lives in Brellow, which trains go there?", "which trains go there?", {"Ammaline", "Brellow"}),
    ("I was diagnosed with Halvex syndrome, what is the prognosis?", "what is the prognosis?", {"Halvex"}),
    ("I owe 40000 pounds to Brinmor Bank, can they take my house?", "can they take my house?", {"40000", "Brinmor"}),
    ("why is my HIV viral load high?", "why is my viral load high?", {"HIV"}),
    ("I'm on Biktarvy, does it cause weight gain?", "does it cause weight gain?", {"Biktarvy"}),
    ("I live at 14 Quince Road, when is bin day?", "when is bin day?", {"14", "Quince"})]


def test_an_ordinary_question_with_i_or_my_goes_as_typed():
    assert len(ORDINARY) == 40 and [t for t in ORDINARY if turn.withheld(t) is not None] == []


@pytest.mark.parametrize("text, question, private", TELLING)
def test_a_question_that_tells_something_about_them_is_held_without_it(db, text, question, private):
    assert turn.withheld(text)[0] == question and private <= set(turn.withheld(text)[1])
    out = say(db, text, Model("x", read={"r": "research"}))
    assert out == {"kind": "look_up", "objective": question, "left_out": turn.withheld(text)[1], "held": True}
    assert say(db, ORDINARY[0], Model("x", read={"r": "research"})) is None        # no extra step (B5)


@pytest.mark.parametrize("text, read", [("When was Python first released?", True), ("Who wrote Die Verwandlung?", True),
                                        ("Ich habe HIV, ist das schlimm?", False), ("Was ist die Hauptstadt von Malta?", False)])
def test_an_english_question_with_a_word_other_languages_share_is_read(text, read):
    """After package 3 (danger read in six languages) "was" made "When was Python first released?" German: in plain
    letters English wins on its common words; German in plain letters is still never sent without a model."""
    assert turn.readable(text) is read


def test_with_talk_switched_off_only_a_question_about_the_world_is_researched(db):
    """N5 (Day 1 re-review): with conversation off every message went to research, a self-disclosure too."""
    config.set_(db, {"talk": False}, NOW)
    assert config.get(db)["talk"] is False
    out = turn.answer(db, "I have HIV and live in Leeds", NOW, gateway=Model(read=TALK))
    assert out["no_model"] and out["said"].startswith(turn.TALK_OFF) and store.turns(db, "owner") == []
    assert turn.answer(db, "what is the capital of Malta?", NOW, gateway=Model(read=TALK)) is None
