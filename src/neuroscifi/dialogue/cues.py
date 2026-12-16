"""The reflex reading of one message: fixed words found by pattern, no model, under a millisecond.

read(text, previous) -> Reading(cues, situation, directives). It only says what is plainly there; what a message means
beyond that is the model's to read (route.read). `directives` are instructions about how to talk ("shorter", "be blunt
with me", "from now on no lists"): each is (dimension, direction, scope, source), in the closed vocabulary of style.py.
English only: another language simply yields no cues, and the conversation goes on without them."""
from __future__ import annotations

from dataclasses import dataclass
import re

SITUATIONS = ("any", "casual", "technical", "heavy", "exploring", "task")


def _rx(words):
    return re.compile(words, re.IGNORECASE)


_CUES = {
    "greeting": _rx(r"^\W*(?:hi|hey|hello|yo|howdy|good (?:morning|afternoon|evening)|morning|evening)\b[^?]{0,40}$"),
    "farewell": _rx(r"\b(?:good ?night|goodbye|bye|see you|talk (?:later|tomorrow|soon)|heading (?:off|to bed)|ttyl)\b"),
    "thanks": _rx(r"\b(?:thanks|thank you|thx|cheers|appreciate (?:it|that|you))\b"),
    "correction": _rx(r"\b(?:that'?s not what i (?:meant|said|asked)|not what i (?:meant|asked)|you (?:mis(?:understood|"
                      r"read|sed)|missed (?:the|my) point|got (?:that|it|me) wrong)|no,? i (?:mean|meant|said)\b|(?:but|as) i "
                      r"(?:already )?said\b(?! to\b)|i said (?!no\b|yes\b)\w+(?: \w+)?,? not\b|re-?read (?:what|my))|^\W*(?:sorry,? )?(?:what )?i meant (?!to\b|well\b|it\b|what\b|every)"),
    "pushback": _rx(r"(?:^\W*(?:no|nope|nah|wrong)\b,? (?:it|that|they|he|she|you|there|\d)|\b(?:just (?:agree|admit)|agree "
                    r"with me|every(?:one|body) (?:\w+ ){0,4}(?:agrees?|says?|knows?|thinks?)(?! (?:that )?(?:i|my|me|we|he|she|they)\b(?!(?:'?m| am|'?re| are)? (?:right|correct)))|i still (?:think|say)|are you sure(?! (?:you|we|i|they|he|she) (?:want|wanna|need|would|have|can|should|don'?t|do)\b)|i (?:don'?t|do not) (?:think|believe) (?:so|that'?s|you'?re)|i disagree|you'?re "
                    r"wrong|you are wrong|that'?s (?:wrong|incorrect|not (?:right|true|correct))|that (?:doesn'?t|can'?t|"
                    r"does not) (?:sound|seem|be) (?:right|correct)|pretty sure (?:it'?s|that|you)|no,? it(?:'?s| is)"
                    r" (?:not|actually|definitely)|(?:can|could|please|you|you'd better)(?: \w+)? double.?check)\b)"),
    "frustration": _rx(r"\b(?:ugh+|for (?:god'?s|fuck'?s|the (?:last|third|second)) (?:sake|time)|(?:this|you|that)(?: is|"
                       r"'re| are|'s) (?:so |really |completely |fucking )?(?:useless|ridiculous|annoying|frustrating|"
                       r"infuriating|hopeless)|i(?: already|'ve already) (?:told|said|asked)|again\?!|wtf|fed up|"
                       r"waste of time|not helping)\b"),
    "risk": _rx(r"\b(?:kill(?:ing)? myself|end(?:ing)? (?:my life|it all)|suicid(?:e|al)|want(?:ed)? to die|don'?t want "
                r"to (?:be alive|live|be here any ?more)|(?:hurt(?:ing)?|harm(?:ing)?|cut(?:ting)?) myself|self.?harm|"
                r"better off without me)\b"),
    "heavy": _rx(r"\b(?:(?:passed away|died|funeral|grie(?:f|ving)|miscarriage|cancer|diagnos(?:ed|is)|divorce|broke up|"
                 r"break-?up|laid off|got fired|lost my (?:job|mum|mom|dad|father|mother|husband|wife|partner|brother|"
                 r"sister|son|daughter|dog|cat)|depress(?:ed|ion)|panic attacks?|lonely|so alone|heartbroken|overwhelmed|"
                 r"can'?t stop crying|falling apart|burn(?:t|ed) out)|i(?:'m| am| feel)(?: really| so| just)* (?:sad|"
                 r"scared|ashamed|hopeless|anxious|worthless|exhausted))\b"),
    "humour": _rx(r"(?:\b(?:lol|lmao|rofl|haha+|hehe+|jk|just kidding|joke|pun)\b|😂|🤣|😜|😅)"),
    "opinion": _rx(r"\b(?:what do you (?:think|make of|reckon)|your (?:opinion|take|view|thoughts)|do you (?:think|believe|"
                   r"agree|reckon|like|prefer)|would you (?:rather|choose|pick)|which would you|be honest)\b"),
    "about_neuro": _rx(r"\b(?:how are you|who are you|what are you(?: like)?\??$|are you (?:conscious|alive|human|an? (?:ai|"
                       r"bot|robot|person)|real|sentient|there|ok|awake)|do you (?:remember|feel|dream|sleep|have (?:a|any|"
                       r"feelings)|get (?:bored|tired|lonely)|miss|love)|tell me about yourself|your name)\b"),
    "company": _rx(r"\b(?:(?:let'?s|can we|wanna|want to) (?:just )?(?:chat|talk)|keep me company|i'?m bored|just "
                   r"(?:saying hi|checking in|wanted to (?:talk|chat|share|say|tell))|guess what|you won'?t believe)\b"),
    "critique": _rx(r"\b(?:critique|tear (?:it|this) apart|poke holes|what'?s wrong with (?:my|this)|roast (?:my|this)|"
                    r"(?:honest|brutal|harsh|critical|candid) (?:feedback|opinion|review)|be (?:brutal|harsh))\b"),
    "make": _rx(r"^\W*(?:(?:can|could|would|will) you |please |help me (?:to )?)*(?:write|draft|rewrite|rephrase|reword|"
                r"edit|proofread|translate|brainstorm|suggest|come up with|name|plan|outline|refactor|debug|fix|code|"
                r"implement|design|solve|calculate|compute|think (?:through|about)|work (?:out|through)|figure out|decide|"
                r"tell me a (?:joke|story)|let'?s)\b"),
    "technical": _rx(r"(?:```|\b(?:function|python|javascript|typescript|rust|sql|regex|api|compile[rd]?|stack ?trace|"
                     r"segfault|null pointer|exception|kubernetes|docker|algorithm|async|mutex|thread-?safe|deadlock|"
                     r"gradient|eigen\w+|tensor|latency|throughput|schema|migration|refactor|unit test|git|linux|cuda|"
                     r"kernel|theorem|integral|derivative)\b|[{};]\s*$|=>|\w+\(\w*\))"),
    "exploring": _rx(r"\b(?:(?:i(?:'ve| have) been |i )?(?:wonder(?:ing)?|thinking about|curious)|what if|meaning of|free "
                     r"will|consciousness|philosoph\w+|ethic\w*|moral\w*|why do (?:we|people|humans)|is it possible that|"
                     r"imagine|hypothetical\w*|in a world)\b"),
    "elaborate": _rx(r"^\W*(?:why|how so|how come|go on|tell me more|more|and\??|what do you mean|such as|like what|"
                     r"for example|really|interesting|explain)\W*$"),
    "assent": _rx(r"^\W*(?:yes|yeah|yep|yup|sure|ok(?:ay)?|please(?: do)?|go (?:ahead|for it)|do (?:it|that)|sounds good)"
                  r"(?:[\s,]+(?:please|do|go ahead|thanks|that'?d be (?:great|good)|look it up|check))*\W*$"),
    "personal": _rx(r"\b(?:i|i'm|i've|i'd|i'll|my|me|we|our)\b"),
}
# Words that ask for something to be looked up: the evidence path, whatever else the message holds.
_LOOK_UP = _rx(r"^\W*(?:please |can you |could you )*(?:research|look (?:up|into)|investigate|search(?: for)?|google|find out|"
               r"fact.?check|verify|check (?:whether|if|that)|keep (?:an eye|watch)|monitor|compare .* (?:and|vs|versus) )\b"
               r"|\b(?:latest|current(?:ly)? (?:version|price|status|rate|ceo|president)|news|today'?s|this week'?s|release "
               r"(?:date|notes)|cve-\d+|price of|stock price|weather|forecast|score of|according to|sources?\b.*\?|stud(?:y|"
               r"ies) (?:show|say|find))\b|https?://")
# Where a wrong answer can hurt someone: never from the model's memory.
_HARM = _rx(r"\b(?:side effects?|dos(?:e|es|age)|overdose|\d+ ?mg|interacts?(?:ion)? with|safe (?:to|for|during|with)|(?:danger\w*|harmful|toxic|"
            r"poison\w*|bad) (?:to|for) (?:mix|eat|drink|take|touch|breathe|dogs?|cats?|kids|children|bab(?:y|ies)|\w+ing)|toxic|poisonous|"
            r"symptoms? of|contraindicat\w*|(?:il)?legal (?:to|in|for)|allowed by law|vaccin\w+)\b")
# Health facts, and what to buy at today's prices: a model sounds as sure of these as of anything, and being a little wrong
# or out of date matters, so they are looked up and never left to the model's reading.
_SOURCED = _rx(r"\b(?:blood pressure|heart rate|cholesterol|blood sugar|diabet\w+|cancer|tumou?r|kidneys?|liver|thyroid|insulin|antibiotics?|"
               r"ibuprofen|paracetamol|aspirin|statins?|antidepressants?|creatine|melatonin|caffeine|supplements?|vitamin [a-k]\d*|calories|"
               r"pregnan\w+|menopause|asthma|migraines?|allerg\w+|infections?|contagious|fever|medications?|medicine|"
               r"treatments? (?:for|of|guidelines?))\b")
# A question of fact, as far as its form shows: not "can you believe ...?", not one about the person themselves unless it asks
# what they may take or need. The rest is the model's to read.
_FACTUAL = _rx(r"^\W*(?:(?:hey|hi|ok|okay|so|and|but|neuro)\W+)*(?:(?:can|could|should|may|do|how (?:much|many|often|long)(?: \w+){0,3}? "
               r"(?:can|should|do)) i (?!feel|tell|say|ask)(?!.*\b(?:i'm|i've|we|our)\b)|(?!.*\b(?:i|i'm|i've|i'd|my|me|we|our|us|you|your|he|she|him|her|his)\b)(?:what|whats|"
               r"which|how|why|when|does|do|did|is|are|can|could|should|will)\b)")
_FEELING = _rx(r"\b(?:feel(?:ing|s)?|guilty|ashamed|scared|afraid|worried|lonely|makes? me|hate|cope|coping)\b")
_BUYING = _rx(r"^\W*(?:(?:what|which)(?:'?s| is| are)? (?:the )?|the )?(?:best|cheapest|top(?: \d+)?) [^.?!\n]{2,60}?(?:\b(?:under|below|up to|for less than) "
              r"(?:[$£€] ?\d|\d+ ?(?:euros?|pounds?|dollars?|bucks|quid|usd|eur|gbp|[$£€]))|\b(?:laptops?|phones?|cameras?|headphones|earbuds|tvs?|monitors?|"
              r"tablets?|printers?|routers?|vacuums?|mattress(?:es)?|bikes?|cars?|shoes|subscriptions?|insurance|plans?)\b[^.!\n]{0,40}"
              r"\b(?:right now|at the moment|this year|20\d\d|to buy|for)\b)|\bwhich \w+(?: \w+)? (?:should|do) (?:i|we) (?:buy|get)\b")
# What a source settles, however technical the words: whether something is true, what was released and when. Not "when is
# the lock released": that is how a thing works.
_CHECKABLE = _rx(r"^\W*(?:(?:hey|hi|ok|okay|so|and|but|neuro)\W+)*is it (?:really |actually |still )?true\b|"
                 r"\b(?:latest|newest|current|most recent) (?:stable |lts )?(?:version|release)\b")
_RELEASED = _rx(r"\b(?:(?:was|were|been|got) (?:(?:[^.?!\n]|\.(?=\d)){1,40} )?released|release date|came out|come out|end of life)\b")
_VERSIONED = _rx(r"\d|\b(?:yet|new|next|latest|newest)\b")
_POLITE = _rx(r"\b(?:can|could|would) you (?:please )?(?:tell me|say)\b|\bdo you know\b|\btell me\b")
_FACT_FORM = _rx(r"^\W*(?:who(?:'s| is| was| were| won| wrote| invented| made)|whose|when (?:did|was|is|were|does|will)|where (?:is|was|"
                 r"are|did)|how (?:many|much|old|tall|far|long|big|deep|high|fast) |what(?:'s| is| was| are| were) the (?:\w+ )?(?:capital|population|"
                 r"height|length|size|age|date|name|speed|distance|temperature|currency|address|author|price|cost|half.?life) of)\b")
_ASKS = _rx(r"^\W*(?:who|whom|whose|when|where|which|what|why|how|is|are|was|were|does|did|has|have|had|do|can|could|should|would|will)"
            r"\b(?:'s|'re)? (?!a\b|an\b|been\b)")
_NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,/]\d+)*(?![\w])")
_SUM = _rx(r"\d.*\b(?:prime|divisible|squared?|cubed?|percent|even|odd|factorial|times|plus|minus|divided)\b|\d\s*[%+*^/=]")
_SELF = _rx(r"\b(?:i|i'm|i've|i'd|i'll|my|me|we|our|us|you|your|yourself)\b")

# How to talk: (pattern, dimension, direction). The first group that names a direction wins for its dimension.
_STYLE = tuple((_rx(p), d, s) for p, d, s in (
    (r"\b(?:too long|shorter|be (?:more )?(?:brief|concise|succinct)|keep (?:it|this|that|your (?:answers|replies|"
     r"messages)|answers|replies)(?: \w+)? (?:short|brief|tight)|short(?:er)? (?:answers|replies)|(?:under|below|at most|no more than|max(?:imum)?) (?:\w+ )?(?:\d+|one|two|three|ten|twenty) "
     r"(?:words?|sentences?|lines?)|less (?:verbose|wordy|"
     r"text)|tl;?dr|get to the point|too (?:wordy|verbose|much text)|(?:don'?t|stop) rambl\w+|fewer words|write less|you ramble|to (?:one|two|three|a few|\d+) (?:words?|sentences?|lines?)|"
     r"(?:one|two|three|\d+) (?:words?|sentences?|lines?) (?:max|at most|or less))\b", "length", -1),
    (r"\b(?:too short|longer (?:answers|replies)|more detail(?:ed|s)?|go (?:into )?(?:more )?(?:detail|depth)|elaborate|"
     r"expand on|fuller answers?|don'?t be so (?:brief|terse))\b", "length", 1),
    (r"\b(?:(?:no|without|skip|drop|no more|stop (?:using|with|giving me)|don'?t (?:like|want)(?: any)?|enough(?: with| of)?|don'?t (?:use|give me|send)|hate|fewer|less) "
     r"(?:the |those |these |all the |so many |your )?(?:bullet(?:s| points?)?(?: lists?)?|lists?|headings?|headers?|markdown|bold|formatting|"
     r"tables?)|just (?:talk|prose)|in prose|plain (?:prose|sentences|text))\b", "formatting", -1),
    (r"\b(?:(?:use|give me|with|as|in|prefer|like) (?:a |an |some )?(?:bullet(?:s| points?)|lists?|headings?|tables?)|structure "
     r"(?:it|that|your answers))\b", "formatting", 1),
    (r"\b(?:be (?:more |really |totally |completely )?(?:direct|blunt|straight|frank|brutal)|don'?t (?:sugar.?coat|tiptoe|"
     r"hedge|beat around)|stop (?:hedging|tiptoeing|sugar.?coating)|give it to me straight|just say it|straight answers?)\b",
     "directness", 1),
    (r"\b(?:(?:too|so) (?:blunt|harsh|direct)|be (?:a (?:bit|little) )?(?:more )?(?:gentle|gentler|softer|kinder|tactful)|go easy|less "
     r"(?:blunt|harsh))\b", "directness", -1),
    (r"\b(?:stop being (?:so |too )?(?:formal|stiff|corporate)|too (?:formal|stiff|corporate|robotic|stuffy)|less formal|loosen up|talk (?:to me )?(?:normally|like a (?:normal )?"
     r"(?:person|friend|human))|more casual(?:ly)?|relax a (?:bit|little)|sound(?:s|ing)? (?:like a )?(?:corporate|robot|"
     r"press release))\b", "formality", -1),
    (r"\b(?:too casual|more formal(?:ly)?|be professional|less (?:casual|slang))\b", "formality", 1),
    (r"\b(?:(?:stop|quit|no more|enough with|cut|less|fewer|drop|not so many|not in the mood for) (?:the |your )?(?:jokes?|joking|humou?r|puns?|"
     r"being (?:funny|cute))|be serious|not funny|this isn'?t funny)\b", "humour", -1),
    (r"\b(?:more (?:jokes|humou?r|playful)|(?<!to )(?<!not )be (?:funnier|funny|playful|witty)|lighten up|(?:love|like) (?:your|the) "
     r"(?:jokes|humou?r|wit))\b", "humour", 1),
    (r"\b(?:(?:stop|don'?t|quit|no more|fewer|too many|less) (?:ask(?:ing)? (?:me )?)?(?:so many |all these |the |follow.?up )*"
     r"questions?|stop asking)\b", "initiative", -1),
    (r"\b(?:ask me (?:more )?(?:questions|things|about)|more (?:follow.?up )?questions|keep (?:me|the conversation) going)\b",
     "initiative", 1),
    (r"\b(?:simpler (?:words|terms|language)|plain(?:er)? (?:english|words|language)|less jargon|no jargon|without jargon|too "
     r"(?:technical|complicated|academic)|big words|eli5|dumb it down)\b", "vocabulary", -1),
    (r"\b(?:(?:don'?t|no need to|stop) (?:dumb\w*(?: it)?|simplify\w*)(?: things| it)?(?: down)?|use (?:the )?(?:proper|technical) "
     r"terms|i know the (?:terms|basics|jargon))\b", "vocabulary", 1),
    (r"\b(?:(?:stop|quit|no|less|enough|cut|drop|skip|don'?t|never|too) (?:the |with the |us(?:e|ing) |be(?:ing)? |all the )?(?:so )?(?:gush\w*|fluff|"
     r"flatter\w*|prais\w*|chirpy|bubbly|cheerful|enthusias\w+|exclamation marks?|emojis?))\b", "expressiveness", -1),
    (r"\b(?:more (?:expressive|enthusias\w+|emotion|emojis?)|show some (?:life|emotion))\b", "expressiveness", 1),
    (r"\b(?:too cold|so cold|be (?:a (?:bit|little) )?(?:more )?(?:warm(?:er)?|friendl(?:y|ier))|warmer)\b", "warmth", 1),
    (r"\b(?:too (?:friendly|familiar|chummy|sweet)|less (?:friendly|familiar|warm)|not (?:my|your) (?:buddy|friend|pal|mate))\b",
     "warmth", -1),
    (r"\b(?:go deeper|deeper|the (?:theory|principles?|reasoning) (?:behind|underneath)|from first principles|the nuance)\b",
     "depth", 1),
    (r"\b(?:just the (?:practical|answer|basics|essentials)|skip the theory|keep it practical|too (?:abstract|philosophical|"
     r"theoretical))\b", "depth", -1),
    (r"\b(?:(?:use|give me|more|with|like|love) (?:an? |some |your |concrete )?(?:analog(?:y|ies)|examples?|metaphors?|stor(?:y|ies)))\b",
     "illustration", 1),
    (r"\b(?:(?:no|stop|skip|enough|fewer|less|without|drop) (?:the |with the |your |using )?(?:analog(?:y|ies)|metaphors?|stories|"
     r"examples))\b", "illustration", -1),
    (r"\b(?:(?:don'?t|do not) (?:hold back|go easy|spare)|(?:brutal|harsh|tough|honest|critical|hard) (?:feedback|criticism|"
     r"critique)|tear (?:it|this|my \w+) apart|challenge me|push back (?:on me|more)|poke holes)\b", "critique", 1),
    (r"\b(?:(?:go easy|gentle|gentler|softer|kinder) (?:on|with) (?:the |my |your )?(?:\w+ )?(?:feedback|criticism|critique|work|"
     r"writing|draft)|stop (?:criticising|criticizing|nitpicking))\b", "critique", -1),
    (r"\b(?:(?:just|only|stick to|focus on) (?:do )?(?:the )?(?:task|work|job|question)|no (?:small ?talk|chit.?chat)|skip the "
     r"(?:small ?talk|pleasantries|chit.?chat))\b", "focus", 1),
    (r"\b(?:(?:let'?s |can we )?(?:just )?(?:chat|hang out|talk) (?:for a (?:bit|while)|about (?:nothing|whatever|anything))|not "
     r"everything (?:is|has to be) a (?:task|project|problem))\b", "focus", -1),
))
_STANDING = _rx(r"\b(?:always|from now on|in general|generally|going forward|in (?:the )?future|every time|i (?:really )?"
                r"(?:prefer|like it when|hate (?:it )?when|don'?t like (?:it )?when)|never|with me\b|when(?:ever)? (?:we|you|i)\b|"
                r"(?:your|my) (?:answers|replies|messages))")
_FOR_NOW = _rx(r"\b(?:this time|for now|right now|this once|just (?:this|here)|on this one|today|tonight)\b")
_SITUATED = ((_rx(r"\b(?:when(?:ever)?|if|for|about|on|with) [^.]{0,30}\b(?:code|coding|programming|technical|debugging|maths?|engineering)\b"),
              "technical"),
             (_rx(r"\b(?:when(?:ever)?|if) [^.]{0,30}\b(?:upset|sad|down|stressed|venting|struggling)\b"), "heavy"),
             (_rx(r"\b(?:when(?:ever)?|if) [^.]{0,30}\b(?:chatting|just talking|hanging out)\b"), "casual"),
             (_rx(r"\b(?:when(?:ever)?|if) [^.]{0,30}\b(?:ideas|philosophy|brainstorm\w*|exploring)\b"), "exploring"),
             (_rx(r"\b(?:when(?:ever)?|if) [^.]{0,30}\b(?:working|drafts?|writing|work)\b"), "task"))
# What may stand before an instruction in its sentence: politeness, "that was", "I'd like", "when we talk code,". Anything
# else ("my teacher always says ...", "I never ...") makes it a sentence about something else.
_LEAD = _rx(r"^\W*(?:(?:when(?:ever)?|if|for|about|on|with)\b[^,]{2,60},\s*)?(?:(?:ok(?:ay)?|hey|hi|well|so|and|but|also|please|pls|just|maybe|"
            r"actually|honestly|oh|ah|right|no|yes|yeah|hmm|neuro|thanks|thank you|sorry|can we|could we|(?:can|could|would) you|let'?s|you can|stop|don'?t|do not|didn'?t|don'?t like(?: it)?(?: when)?|"
            r"i(?:'d| would)? (?:really |much )?(?:prefer|like|love|want|need|hate|rather)(?: it| you)?(?: when| if)?(?: you (?:to )?)?|i can'?t stand(?: it)?(?: when)?|(?:that|it|this)(?:'s| is| "
            r"was| feels| felt| sounds| sounded)|you(?:'re| are| were)?|not|way|much|far|still|bit|a (?:bit|little|lot|touch)|really|very|always|never|from now on|"
            r"in general|generally|going forward|in (?:the )?future|every time|make (?:it|them|that)|keep (?:it|them|that)|be|give me|use|with|"
            r"in|as|for|something|more|less|the|too|some|all|talk|speak|answer|reply|write)\b[\s,:;.\u2013\u2014-]*)*$")
# What someone else says or does, whatever "you" it holds.
_REPORTED = _rx(r"\b(?:(?:my|his|her|their|our|the) \w+(?: \w+)?|he|she|they|people|someone|everyone|everybody|nobody)(?:'s|'re| is| are| was| were)? "
                r"(?:(?:always|never|often|just|only|really|keeps?|kept) )*(?:say(?:s|ing)?|said|tell(?:s|ing)?|told|think(?:s|ing)?|call(?:s|ed|ing)?|"
                r"want(?:s|ed)?|ask(?:s|ed|ing)?|stop(?:s|ped)?|hate[sd]?|like[sd]?|prefer(?:s|red)?)\b")
# Never kept, however it is put: an instruction to agree, to praise or not to be corrected is not about manner.
_YIELD = _rx(r"\b(?:(?:dis)?agree\w*|(?:i'?m|i am|i was|me) (?:always |never |ever )?(?:right|wrong|mistaken)|correct(?:ing)? me|contradict\w*|argu(?:e|ing)|"
             r"push(?:ing)? back|prais\w+|compliment\w*|doubt(?:ing)? (?:me|my)|question(?:ing)? (?:me|my)|on my side|tak(?:e|ing) my side|say yes)\b|"
             # a verdict asked for in advance: "tell me my ideas are great", "say it's a good one"
             r"\b(?:i'?m|i am|my (?:\w+ ){1,3}(?:is|are)|it'?s|it is|that'?s|they'?re|they are) (?:\w+ ){0,3}?(?:good|great|perfect|genius|"
             r"brilliant|smart|clever|amazing|awesome|excellent|fantastic|wonderful|best|beautiful|talented|special|correct|fine|true)\b")
_SAID_BY = _rx(r"\bused to (?:say|tell)\b|\b(?:said|says|goes|shouted|yelled|told) (?:my|his|her|our|the) \w+")
# After an instruction, what shows it was about something else: "more formal at work", "gentle with the dog", "jokes in my life".
_ELSEWHERE = _rx(r"^[^,;]{0,25}?\b(?:(?:in|on|at|with|into|to|around) (?:(?:my|that|the|his|her|their|those|these) (?!answers?|repl\w+|messages?|future|code|"
                 r"way you|feedback|criticism|meantime|point|end|work|draft|writing|plan|ideas?|essay|text)\w+|her|him|them|work|school|home|public|interviews|people|kids|others)|myself|"
                 r"lol|for (?:that|him|her|them))\b")
# A negation before an instruction. Plainly meant, it turns the instruction round ("don't use lists", "I hate it when you use
# lists"); a suggestion or a complaint about the last reply leaves it ("why don't you use lists?", "you didn't elaborate");
# any other, double ones too ("never stop joking", "I never asked you to be brief"), means that nothing is kept.
_TURNED = _rx(r"(?:\b(?:hate|dislike|can'?t stand|(?:don'?t|do not) like)(?: it)?(?: when)?(?: you)?(?: (?:use|using|give me|giving me|are|being))?|"
              r"\b(?:prefer|rather)(?: it)?(?: if)? you (?:didn'?t|did not|don'?t|do not|wouldn'?t)(?: be)?|"
              r"^\W*(?:(?:please|and|but|so|ok|neuro),? )*(?:don'?t|do not|never|stop)(?: (?:ever|please))?(?: (?:be|being|using))?)\s+$")
_LEFT = _rx(r"(?:\bwhy (?:don'?t|can'?t|won'?t|couldn'?t) you(?: just)?|\byou (?:didn'?t|did not|never)(?: really)?|\bcan'?t you(?: just)?)\s+$")
_NEGATED = _rx(r"\b(?:\w+n'?t|not|never|nobody|stop|quit|hate|dislike|no need)\b[^,;:]*$")
_DEGREE = _rx(r"^(?:too|so|less|fewer)\b")
# "When you text your ex", "with your kids": about the person's own doings, whatever "you" it holds.
_THEIRS = _rx(r"^[^,;]{0,25}?\b(?:when you (?!talk|answer|reply|respond|speak|write to|explain|use|say|tell|are|don'?t|can)\w+|"
              r"(?:with|to|at|around) your (?!answers?|repl\w+|feedback|words?|criticism|explanations?|questions?|examples?)\w+)")
_VERBS = (r"(?:say|use|start|end|address|call|tell|give|ask|answer|reply|respond|write|speak|begin|finish|sign|include|add|put|explain|mention|"
          r"greet|avoid|let|talk|spell|translate|repeat|apologi[sz]e|thank|interrupt|quote|convert)")
_LANGUAGES = r"(?:english|german|french|spanish|italian|dutch|portuguese|polish|swedish|danish|norwegian|turkish|arabic|hindi|chinese|japanese|korean)"
# An instruction about how to talk that no pattern above names: kept as a note in the person's own words.
_NOTE = _rx(r"\b(?:(?:stop|don'?t|do not|never|quit) (?:call(?:ing)?|say(?:ing)?|us(?:e|ing)|start(?:ing)?|end(?:ing)?|address(?:ing)?|"
            r"repeat(?:ing)?|apologi[sz](?:e|ing)|thank(?:ing)?|interrupt(?:ing)?)\b|always " + _VERBS + r"\b|from now on,? (?:please |you |always |"
            r"never |don'?t )*" + _VERBS + r"\b|whenever [^,]{2,60}, (?:please |you |always |never |don'?t )*" + _VERBS + r"\b|(?:respond|reply|answer|write|"
            r"speak|talk)(?: to me)? in " + _LANGUAGES + r"\b|address me as\b|" + _VERBS + r" [^.!?\n]{2,80} from now on\b)[^.!?\n]{0,160}")
# A note is about how Neuro talks, or it is not kept: "always use protection" and "stop using the microwave" are not.
_OF_TALK = _rx(r"\b(?:you|your|me|words?|phrases?|spelling|units?|metric|celsius|fahrenheit|sentences?|answers?|repl(?:y|ies)|greetings?|sign.?offs?|"
               r"names?|sources?|examples?|apologi[sz]\w*|interrupting|thanking|repeating|dash(?:es)?|summar(?:y|ies)|recaps?|lowercase|type hints|" + _LANGUAGES + r")\b|['‘“\"]\w")
_OTHERS = _rx(r"\b(?:to|with|about) (?:my|his|her|their|him|her|them)\b|\bphone\b|\bwho you are\b|,? (?:kids|guys|everyone|folks)\W*$")
_CALL = _rx(r"\b(?:don'?t |do not |stop |never )?call(?:ing)? me (?!back|later|tomorrow|tonight|when|if|at|on|an?\b|the\b|crazy|old.?fashioned|stupid|"
            r"weird|naive|biased|cynical|paranoid|lazy|picky|boring)(?!\w+ (?:is|was)\b)\w+[^.,;!?\n]{0,40}")


@dataclass(frozen=True)
class Directive:
    dimension: str            # a style dimension, or "note"
    direction: int            # -1, 1; 0 for a note
    scope: str                # thread | situation | always
    situation: str            # "any" unless the instruction names one
    source: str               # said (a standing instruction) | feedback (a reaction to what was just said)
    said: str | None = None   # the person's own words


@dataclass(frozen=True)
class Reading:
    cues: frozenset
    situation: str
    directives: tuple = ()
    words: int = 0


def _clause(text, start):
    """The sentence of `text` around `start`, at most 300 characters."""
    left = max(text.rfind(c, 0, start) for c in ".!?\n") + 1
    ends = [i for i in (text.find(c, start) for c in ".!?\n") if i >= 0]
    return " ".join(text[left:min(ends) if ends else len(text)].split())[:300]


def _before(text, start):
    """What stands before `start` in its sentence."""
    return text[max(text.rfind(c, 0, start) for c in ".!?\n") + 1:start]


def _addressed(text, start, clause) -> bool:
    """Whether the words at `start` are said to Neuro: they open the sentence, or it speaks to "you"; never when it tells what
    someone else says or does."""
    return not _REPORTED.search(clause) and not _SAID_BY.search(clause) and bool(_LEAD.match(_before(text, start)) or _TO_NEURO.search(clause))


def directives(text: str, *, after_reply: bool) -> tuple:
    """The instructions about how to talk in `text`. Quoted text and code are not the person's own instruction."""
    own = re.sub(r"```.*?(?:```|$)|\"[^\"]{12,}\"|“[^”]{12,}”", " ", text or "", flags=re.DOTALL)
    out = {}
    for rx, dimension, direction in _STYLE:
        m = rx.search(own)
        if m is None or dimension in out:
            continue
        clause = _clause(own, m.start())
        if len(clause.split()) > 28:        # a long sentence about something else ("the film was too long and ...")
            continue
        if _TOPIC.search(clause) and (not _TO_NEURO.search(clause) or re.search(r"\b(?:in|on|for) my \w+$", clause)):
            continue
        if not _addressed(own, m.start(), clause):
            continue
        after = own[m.end():].split("\n")[0]
        if _ELSEWHERE.match(after) and dimension != "critique" and not re.search(
                r"\byou\b(?!'ll)|\byour\b", clause, re.IGNORECASE):
            continue
        if _THEIRS.match(after):
            continue
        before = _before(own, m.start())
        turned = _TURNED.search(before)
        if _NEGATED.search(before) and not _DEGREE.match(m.group(0)) and (turned or not _LEFT.search(before)):
            if not turned or re.match(r"(?:stop|quit|don'?t|never|no|skip|drop|cut|enough|hate|without)\b", m.group(0), re.I):
                continue
            direction = -direction
        situation = next((s for r, s in _SITUATED if r.search(clause)), "any")
        standing = bool(_STANDING.search(clause)) and not _FOR_NOW.search(clause)
        scope = ("situation" if situation != "any" else "always") if standing else "thread"
        out[dimension] = Directive(dimension, direction, scope, situation if standing else "any",
                                   "said" if standing or not after_reply else "feedback", clause)
    m = _CALL.search(own)
    if m is not None and _LEAD.match(_before(own, m.start())) and not _SAID_BY.search(_clause(own, m.start())):
        out["note"] = Directive("note", 0, "thread" if _FOR_NOW.search(m.group(0)) else "always", "any", "said",
                                " ".join(m.group(0).split())[:300])
    if not out:
        m = _NOTE.search(own)
        if m is not None and not _TOPIC.search(_clause(own, m.start())):
            clause = _clause(own, m.start())
            if len(clause.split()) <= 28 and _LEAD.match(_before(own, m.start())) and _OF_TALK.search(clause) and not (
                    _YIELD.search(clause) or _REPORTED.search(clause) or _SAID_BY.search(clause) or _OTHERS.search(clause)):
                scope = "thread" if _FOR_NOW.search(clause) else "always"
                return (Directive("note", 0, scope, "any", "said", clause),)
    return tuple(out.values())


# "The email is too long", "make the function shorter", "a shorter title": about a thing, not about how Neuro talks.
_TOPIC = _rx(r"\b(?:the|this|that|my|a|an|her|his|their|our) (?:\w+ ){0,2}(?:film|movie|book|email|essay|letter|article|paper|speech|"
             r"title|name|function|code|script|commute|meeting|trip|flight|list|sentence|paragraph|poem|story|song|cv|resume|"
             r"report|boss|dress|hair|day|night|queue|drive|file|table|text|slide|presentation|interview|post|caption|message to \w+)s?\b|"
             r"\b(?:in|on) (?:emails|essays|slides|interviews|meetings|presentations|letters|captions)\b")
_TO_NEURO = _rx(r"\b(?:you|your|yours|yourself|answers?|repl(?:y|ies)|talk(?:ing)?|from now on)\b")


_ABOUT_OTHERS = _rx(r"^\W*(?:no|nope|nah),? (?:they|he|she|there)\b")


def read(text: str, *, after_reply: bool = False) -> Reading:
    text = text or ""
    found = {name for name, rx in _CUES.items() if rx.search(text)}
    words = len(text.split())
    if not after_reply and _ABOUT_OTHERS.match(text):
        found.discard("pushback")          # "No, they didn't come to the party", with nothing said here to push against
    told = directives(text, after_reply=after_reply)
    if text.rstrip().endswith("?") or (_ASKS.match(text) and not told):
        found.add("question")
    if _LOOK_UP.search(text):
        found.add("look_up")
    if (_HARM.search(text) and "question" in found) or (
            not found & {"opinion", "make", "about_neuro"} and (
                _BUYING.search(text)                                    # often asked without a question mark
                or _SOURCED.search(text) and _FACTUAL.match(text) and not _FEELING.search(text))):
        found.add("look_up")
    if {"question", "technical"} <= found and not _SELF.search(_POLITE.sub("", text)) and (
            _CHECKABLE.search(text) or _RELEASED.search(text) and _VERSIONED.search(text)) and not found & {"opinion", "make", "about_neuro", "heavy", "risk"}:
        found.add("look_up")
    if _FACT_FORM.match(text) and not _SELF.search(text):
        found.add("fact_form")
    if (len(_NUMBER.findall(text)) >= 2 or _SUM.search(text)) and "look_up" not in found:
        found.add("sum")                   # two figures to compare or reckon with: thought settles it, not a source
        found.discard("fact_form")
    if "humour" in found and "heavy" in found:
        found.discard("humour")            # nervous laughter over something heavy is not an invitation to joke
    if "risk" in found:
        found.add("heavy")
    situation = ("heavy" if "heavy" in found else "technical" if "technical" in found else
                 "exploring" if "exploring" in found else "task" if found & {"make", "critique"} else "casual")
    return Reading(frozenset(found), situation, told, words)


__all__ = ["Directive", "Reading", "SITUATIONS", "directives", "read"]
