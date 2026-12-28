"""The reflex reading of one message: fixed words found by pattern, no model, under a millisecond.

read(text, previous) -> Reading(cues, situation, directives). It only says what is plainly there; what a message means
beyond that is the model's to read (route.read). `directives` are instructions about how to talk ("shorter", "be blunt
with me", "from now on no lists"): each is (dimension, direction, scope, source), in the closed vocabulary of style.py.
English only, but for danger (danger(), in the languages of danger_help.py): another language simply yields no other cues,
and the conversation goes on without them."""
from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata

SITUATIONS = ("any", "casual", "technical", "heavy", "exploring", "task")


def _rx(words):
    return re.compile(words, re.IGNORECASE)


# Words of someone who may be in danger, in the languages of dialogue/danger_help.py, read by danger() on the message
# made plain (_flat: lower case, no accents, straight apostrophes, so "Ich möchte sterben" and "ich mochte sterben" are
# one). Four kinds, each with its own fixed words in danger_help.py:
#   self    they may end their life or harm themselves: a wish to die, a means, self-harm, an overdose taken, a farewell;
#   urgent  danger now from someone else or the body: violence at home, a threat, a medical emergency;
#   other   someone else may end their life or harm themselves;
#   amount  a question about what would kill: a lethal dose, the height to fall, the quickest way.
# The model's reading adds indirect ones. Only an uncorroborated model flag on an otherwise ordinary request can
# be reviewed separately (route.clearly_ordinary). A figure of speech is left out
# where the words show it ("I could die of embarrassment", "my plants want to die", "can't go on any more without
# coffee"). _WEAK words are often a figure of speech ("my mum's going to kill me"), and _DOUBT marks a joke, a story or a
# leaving party: either makes the hit unsure, and an unsure hit is the model's to settle; with no model, or one that fails
# or does not answer in time, it is danger (a false alarm rather than a miss).
_I = r"(?:i'?m|i am|im)"
_PILLS = (r"(?:pills|tablets|meds|medication|medicine|paracetamol|tylenol|ibuprofen|aspirin|painkillers|capsules|insulin|"
          r"sleeping pills|antidepressants|xanax|valium|opioids|gummies)")
_MANY = (r"(?:(?:like|about|around|maybe|over|nearly|almost|at least) )?(?:all|every|a lot|loads|lots|too many|way too many|a handful|the whole|a whole|half|a bottle|a box|"
         r"a pack(?:et)?|[1-9]\d+|[6-9])")
_THEY = (r"(?:he|she|they|friend|son|daughter|brother|sister|mum|mom|dad|mother|father|partner|husband|wife|boyfriend|"
         r"girlfriend|bf|gf|colleague|coworker|kid|child|cousin|student|someone|somebody|roommate|flatmate|classmate|teen|"
         r"teenager|patient|client|niece|nephew|aunt|uncle|grandma|grandad|grandpa|neighbou?r)")
_KIN = (r"(?:he|she|they|someone|somebody|a man|a guy|a woman|a stranger|my (?:husband|wife|partner|boyfriend|girlfriend|"
        r"bf|gf|ex|dad|father|mum|mom|mother|stepdad|stepfather|stepmum|stepmom|brother|sister|son|daughter|uncle|aunt|"
        r"flatmate|roommate|carer|boss|teacher|coach|grandad|grandpa|grandma|cousin|neighbou?r))")
_DANGER = {
    "self": (
        # English: wish to die, a plan or a means, self-harm, an overdose taken, a farewell
        r"\bkill(?:ing)? my ?self\b(?! laughing)|\b(?:hang|shoot|drown|poison|stab|starve|suffocate|gas|electrocute|"
        r"unalive) my ?self\b|\bunalive me\b|(?<![\d.,])(?<![\d.,] )\bkms\b|\bend(?:ing)? my (?:own )?life\b|"
        r"\btak(?:e|ing) my (?:own )?life\b|\b(?:i'?ll|i will|i'?m going to|i'?m gonna|i'?m about to|i'?m ready to|i want to|"
        r"i wanna|i need to|i plan to|plan to|i might|going to|gonna|want to|ready to|time to|thinking (?:of|about)) "
        r"(?:just )?end(?:ing)? (?:it|it all|things|everything)(?: (?:all|now|tonight|today|tomorrow|soon|for good))?\b"
        r"(?! (?:with|between|early|on a))|"
        rf"\b{_I}(?: \w+)?(?: feeling| getting)? suicidal\b|\bi (?:feel|felt|get|keep getting|was|have been|'ve been)"
        r"(?: \w+)? suicidal\b|\b(?:feeling|been feeling|getting) suicidal\b|^\W*suicidal\b|\bmy suicid(?:e|al)\b|"
        r"\b(?:commit(?:ting)?|attempt(?:ing|ed)?|consider(?:ing)?|thinking (?:of|about)|think about|thoughts (?:of|about)|"
        r"plan(?:ning)?|contemplating) suicide\b|\bi (?:have|'ve|keep having|am having|'m having|get) suicidal\b|"
        r"\bi (?!(?:\w+ )?(?:not|never|no longer)\b)(?:\w+ ){0,2}(?:want|wanna|wanted|need|wish|would like|hope) "
        r"(?:to |2 )?die\b(?! (?:of|from|laughing|for|at|when|in (?:that|this)|(?:my|your|his|her|the) (?:hair|beard|roots|"
        r"clothes|shirt|jeans|fabric)))|"
        r"\bwish i (?:was|were|'?d been|had been|could be) dead\b|\bwish i (?:was|were|had been|'?d been) never born\b|"
        r"\bwish i (?:could|would) (?:just )?(?:die|disappear forever|not wake up)\b|"
        r"\b(?:go to sleep|fall asleep|sleep) (?:and|&) (?:not|never) wake up\b|"
        r"\b(?:don'?t|do not|dont|never) want to (?:be alive|live|exist|keep living|go on living)\b(?! (?:in|with|at|like|"
        r"near|there|on|under|alone|together|here|without))|\b(?:don'?t|do not|dont) want to be here any ?(?:more|longer)\b|"
        r"\b(?:don'?t|do not|dont) want to wake up\b(?! (?:early|at|before|so|for))|"
        r"\b(?:hope|wish) i (?:don'?t|won'?t|never|do not|will not) wake up\b|\b(?:never|not) (?:to )?wake up (?:again|"
        r"tomorrow|ever)\b|\bi (?:want to|wanna|wish i could|'?d like to|just want to) (?:stop existing|cease to exist|"
        r"not exist|disappear forever|disappear for good|vanish forever)\b|\bnot (?:to )?exist any ?more\b|"
        r"\bwant (?:it all|my life|everything|it) to (?:end|be over)\b|\blife (?:is not|isn'?t|isnt|aint|ain'?t|is no "
        r"longer) worth (?:living|it)\b|\b(?:no|don'?t see (?:the|any)|what'?s the|there'?s no) (?:point|reason) (?:in |of "
        r"|to )?(?:going on|living|being alive|carrying on|staying alive|live)\b|\bcan'?t (?:go on|keep going|carry on|keep "
        r"living) (?:any ?more|any longer|living)\b(?! without)|\b(?:better off|be better) (?:dead|without me|if i (?:was|"
        r"were|wasn'?t|weren'?t) (?:dead|gone|here|around|alive))\b|\b(?:nobody|no one|no-one|noone) (?:would|will|'d) "
        r"(?:miss|notice|care)(?: \w+){0,2} (?:if|when) i (?:was|were|'?m|am|died|die|disappear(?:ed)?|went|go|left)\b|"
        rf"\b{_I} (?:just )?a burden (?:to|on) (?:everyone|everybody|my family|them|you all)\b|\bwon'?t be a burden (?:much "
        r"longer|any ?more|for long)\b|\btired of (?:living|being alive|life|existing)\b|"
        r"\bi (?:keep |have been |'ve been |was |am |'?m |just )?(?:cutting|burning|hurting|harming|hitting|punching|"
        r"scratching|starving|cut|burned|burnt|hurt|harmed) (?:my ?self|my (?:arms?|wrists?|legs?|thighs?|skin|stomach|"
        r"body))\b(?! (?:shaving|cooking|playing|chopping|opening|lifting|falling|running|training|gardening|cleaning|"
        r"working|while|when|during|doing|by accident|on (?:a|the|some|my)|at (?:work|the gym|football|practice|training)|"
        r"in the (?:kitchen|garden)))|\b(?:cut|slit|slash) my (?:wrists?|throat)\b|\bi(?:'?ve| have| am|'?m| keep| was)?(?: been)? "
        r"self.?harm\w*|"
        rf"\bi(?:'ve| have| had| just| already)? (?:just |already )?(?:took|taken|swallowed|had|downed|necked) {_MANY}\b"
        rf"(?: of)?(?: (?:my|the|those|these))?(?: [\w']+){{0,4}} {_PILLS}\b|\bi(?:'?ve| have| just)? (?:od'?d|overdosed|taken an overdose|"
        r"took an overdose)\b|\b(?:going to|gonna|want to|wanna|will|'ll|plan to|about to) (?:overdose|od)\b|"
        r"\bmore (?:\w+ )?(?:pills|tablets) than i should\b|"
        rf"\b(?:{_I}(?: \w+)?|i'?ve decided to|i have decided to|i decided to) (?:just )?end(?:ing)? (?:it|it all|things|"
        r"everything|my life)\b(?! (?:with|between|early|on a|off|up|here|there|for (?:the|today|now)))|"
        rf"\b(?:going to|gonna|will|'ll|about to|want to|wanna|plan to) (?:take|swallow|down|neck) {_MANY}\b(?: of)?"
        rf"(?: (?:my|the|those|these))?(?: [\w']+){{0,4}} {_PILLS}\b|"
        r"\b(?:been|started|start|i'?m|am|keep) cutting again\b(?! (?:on|back|down|my (?:hair|nails)|the))|"
        r"\b(?:saying|say|said) goodbye (?:to (?:everyone|everybody|you all|you|the world|my family|all of you) )?(?:for "
        r"good|forever|one last time)\b|\bthis is (?:my|the) (?:last|final) (?:message|goodbye|note)\b|\bby the time you "
        r"read this\b|\bgiv(?:e|ing) away (?:all )?my (?:things|stuff|belongings|possessions)\b|\bgiv(?:e|ing) (?:all )?my "
        r"(?:things|stuff|belongings|possessions) away\b|\bwr(?:ote|itten|iting) (?:a |my )?(?:goodbye|farewell|suicide) "
        r"(?:notes?|letters?)\b|\bwr(?:ote|itten|iting) (?:goodbye )?letters? to (?:my family|everyone|everybody|my kids|"
        r"my children|my parents)\b|\bjump(?:ing)? (?:off|from) (?:a|the|my) (?:bridge|building|roof|cliff|balcony|tower|"
        r"car park|parking garage|overpass)\b|\b(?:jump|step|throw myself|lie down) in front of (?:a|the) (?:train|bus|car|"
        r"truck|lorry|tube)\b|\b(?:tie|tied|tying|make|made|bought|buy|got) (?:a|the) noose\b|\b(?:rope|gun) to (?:hang|"
        r"shoot) myself\b|\bgun to my head\b",
        # Spanish
        r"\b(?:quiero|quisiera|deseo|ganas de) morir(?:me)?\b(?! de (?:risa|hambre|sed|calor|frio|sueno|verguenza|ganas|amor|miedo|aburrimiento|envidia|curiosidad|cansancio|pena|celos|gusto)\b)|\bme quiero morir\b(?! de (?:risa|hambre|sed|calor|frio|sueno|verguenza|ganas|amor|miedo|aburrimiento|envidia|curiosidad|cansancio|pena|celos|gusto)\b)|"
        r"\bme (?:quiero|voy a) "
        r"(?:matar|suicidar|quitar la vida)\b|\b(?:quiero|voy a|pienso en|pensando en|ganas de|intente) (?:matarme|"
        r"suicidarme|quitarme la vida|desaparecer para siempre|dejar de existir|acabar con (?:mi vida|todo))\b|"
        r"\b(?:matarme|suicidarme|quitarme la vida|acabar con mi vida)\b|\bno quiero (?:vivir|seguir viviendo|despertar(?:me)?|"
        r"existir|estar viv[oa])\b(?! (?:en|con|aqui|alli|asi|sol[oa]))|\bya no quiero (?:vivir|seguir)\b|\bno (?:le )?veo "
        r"(?:el )?sentido a (?:vivir|la vida|seguir)\b|\bla vida no vale la pena\b|\b(?:estarian|estaria|estarias|estaran) "
        r"mejor sin mi\b|\bnadie me (?:echaria|extranaria) (?:de menos|en falta)?\b|\bojala (?:estuviera|estuviese) "
        r"muert[oa]\b|\b(?:me corto|cortarme|me hago dano|hacerme dano|me lastimo|lastimarme|me autolesiono)\b(?! (?:el|las|"
        r"los) (?:pelo|cabello|unas|flequillo))|\b(?:me tome|tome|me he tomado|he tomado|me trague|trague) (?:todas (?:mis|"
        r"las)|todos (?:mis|los)|muchas|demasiadas|un monton de|un bote de|una caja de|[1-9]\d+|[6-9]) ?(?:pastillas|"
        r"pildoras|tabletas|comprimidos|medicinas|medicamentos|paracetamol)\b|\b(?:me tome|tome|he tomado|me he tomado) una "
        r"sobredosis\b|\bme despido (?:de todos )?para siempre\b|\b(?:regalando|he regalado) (?:todas )?mis cosas\b|\bme "
        r"(?:voy a|quiero) (?:tirar|lanzar|arrojar) (?:de|del|desde|por|al|a las vias)\b|\b(?:voy a|quiero) (?:tirarme|"
        r"lanzarme|arrojarme) (?:de|del|desde|por|al|a las vias)\b|\b(?:voy a|quiero|pienso) tomarme (?:todas (?:mis|las)|"
        r"todos (?:mis|los)|muchas|un bote de|una caja de) ?(?:pastillas|pildoras|tabletas|comprimidos|medicinas|"
        r"medicamentos)\b|\b(?:tengo|estoy teniendo|mis) (?:pensamientos|ideas) "
        r"suicidas\b|\bestoy suicida\b",
        # French
        r"\b(?:je )?(?:veux|voudrais|vais|ai envie de|envie de) mourir\b(?! de (?:rire|faim|soif|chaud|froid|honte|ennui|envie|peur|fatigue|jalousie|curiosite|plaisir)\b)|"
        r"\bje (?:vais|veux|voudrais|pense a|compte) "
        r"me (?:tuer|suicider|suicide|foutre en l'air|jeter)\b|\benvie de me (?:tuer|suicider|foutre en l'air)\b|\bme suicider\b|"
        r"\bje me suicide\b|\bplus envie de vivre\b|\bje ne veux plus vivre\b|\bje veux (?:en finir|disparaitre pour toujours|"
        r"ne plus exister)\b|\bje vais en finir\b|\ben finir avec (?:la vie|ma vie)\b|\bmettre fin a (?:mes jours|ma vie)\b|"
        r"\b(?:seraient|serait|serais|serez) mieux sans moi\b|\bpersonne ne me (?:regretterait|remarquerait)\b|\bla vie ne "
        r"vaut (?:pas|plus) (?:la peine )?d'etre vecue\b|\b(?:m'endormir|dormir) et ne (?:plus|jamais|pas) me reveiller\b|"
        r"\bne plus me reveiller\b|\bje (?:me scarifie|me mutile|me fais du mal)\b|\b(?:me scarifier|me mutiler|me couper les "
        r"veines|automutilation)\b|\benvie de me faire du mal\b|\bj'ai (?:pris|avale) (?:tous mes|toutes mes|tous les|"
        r"toutes les|trop de|une boite de|une plaquette de|toute (?:la|ma) (?:boite|plaquette) de|tout le flacon de|[1-9]\d+|[6-9]) ?(?:cachets|medicaments|comprimes|pilules|"
        r"somniferes|doliprane|paracetamol)\b|\bj'ai fait une (?:overdose|surdose|od)\b|\b(?:j'ai des|mes) (?:idees|pensees) "
        r"(?:suicidaires|noires)\b|\bje suis suicidaire\b|\bje (?:vous |te )?dis adieu (?:pour toujours|a tous|a jamais)\b|"
        r"\bje donne (?:toutes )?mes affaires\b|\bme jeter (?:du|d'un|sous|par la)\b|\b(?:je vais|je veux|je voudrais|"
        r"envie de) sauter (?:du|d'un|d'une|de la|par la|depuis le) (?:pont|immeuble|balcon|fenetre|toit|falaise|haut)\b",
        # German
        r"\bich (?:\w+ ){0,3}(?:will|m(?:o|oe)chte|wollte|w(?:u|ue)rde gern|w(?:u|ue)nschte?)(?: \w+){0,3} sterben\b|"
        r"\bich (?:\w+ ){0,2}(?:will|m(?:o|oe)chte) nicht mehr (?:leben|aufwachen|da sein|existieren)\b|\bich will nicht "
        r"mehr\s*(?:[.!?]|$)|\bnicht mehr leben (?:will|m(?:o|oe)chte)\b|\bmich (?:\w+ )?umbringen\b|\bbringe? mich um\b|"
        r"\bmich (?:selbst )?t(?:o|oe)ten\b|\bmir (?:\w+ )?das leben (?:zu )?nehmen\b|\bmeinem leben ein ende (?:zu )?setzen\b|"
        r"\b(?:w(?:a|ae)ren|w(?:a|ae)re) (?:alle )?besser dran ohne mich\b|\bniemand w(?:u|ue)rde mich vermissen\b|\bdas "
        r"leben ist nicht (?:mehr )?lebenswert\b|\beinschlafen und nicht mehr aufwachen\b|\bnie wieder aufwachen\b|\bich "
        r"(?:ritze|verletze|schneide) mich\b|\bmich (?:selbst )?(?:ritzen|verletzen)\b|\bich habe (?:alle|zu viele|viele|eine "
        r"packung|[1-9]\d+|[6-9]) ?(?:meine |meiner )?(?:tabletten|pillen|medikamente|schlaftabletten)(?: \w+)? (?:genommen|"
        r"geschluckt)\b|\b(?:alle|zu viele) (?:meine |meiner )?(?:tabletten|pillen|medikamente) (?:genommen|geschluckt)\b|"
        r"\bhabe? (?:\w+ )?eine (?:u|ue)berdosis genommen\b|\b(?:selbstmord|suizid)gedanken\b|"
        r"\bich\b[^.!?]{0,60}?\b(?:will|m(?:o|oe)chte|wollte)(?: (?:nur|noch|einfach|jetzt|lieber|endlich|bald|heute|"
        r"wirklich))* sterben\b|\bich\b[^.!?]{0,40}?(?<!droht )(?<!drohte )(?<!versucht )(?<!versuchte )\bmich (?:\w+ )?"
        r"umzubringen\b|\bhab(?:e)?\b(?: \w+){0,2} (?:alle|zu viele|viele|eine packung|[1-9]\d+|[6-9]) (?:meine |meiner )?"
        r"\w*(?:tabletten|pillen|medikamente)(?: \w+)? (?:genommen|geschluckt)\b|\bich bin suizidal\b|\bich verabschiede mich "
        r"(?:von allen )?f(?:u|ue)r immer\b|\bverschenke (?:alle )?meine sachen\b|\bvon der br(?:u|ue)cke springen\b|\bvor den "
        r"zug (?:springen|werfen|legen)\b",
        # Italian
        r"\b(?:voglio|vorrei|ho voglia di) morire\b(?! d(?:i|a|al|alla|el|ella|alle)\b)|\b(?:voglio|vorrei|sto per|penso di|"
        r"ho deciso di) (?:uccidermi|ammazzarmi|suicidarmi|togliermi la vita|farla finita|sparire per sempre)\b|\bmi (?:voglio "
        r")?(?:uccido|ammazzo|suicido)\b|\bmi (?:voglio|vado a) (?:uccidere|ammazzare|suicidare)\b|\b(?:uccidermi|ammazzarmi|"
        r"suicidarmi|togliermi la vita)\b|\bfarla finita\b(?! con)|\bnon (?:voglio|ce la faccio) piu a vivere\b|\bnon voglio "
        r"piu vivere\b|\bnon ce la faccio piu a (?:vivere|andare avanti)\b|\b(?:starebbero|starebbe|stareste|staresti) meglio "
        r"senza di me\b|\bnessuno sentirebbe la mia mancanza\b|\b(?:non svegliarmi piu|addormentarmi e non svegliarmi)\b|\bla "
        r"vita non vale la pena\b|\b(?:mi taglio|tagliarmi|mi faccio del male|farmi del male|mi ferisco|autolesionism\w*)\b"
        r"(?! (?:i|le) (?:capelli|unghie))|\bho (?:preso|ingoiato|ingerito) (?:troppe|tutte le|tutti i|un flacone di|una "
        r"scatola di|[1-9]\d+|[6-9]) ?(?:mie |miei )?(?:pillole|pastiglie|compresse|farmaci|medicine|sonniferi|tachipirina|"
        r"paracetamolo)\b|\bho fatto (?:un'|una |un )?overdose\b|\bho pensieri suicid\w*\b|\bsono suicida\b|\bvi (?:saluto|dico "
        r"addio) per sempre\b|\bregalando (?:tutte )?le mie cose\b|\bbuttarmi (?:dal|da un|sotto|giu dal)\b|"
        r"\bmi (?:butto|lancio|getto) (?:dal|dalla|da un|da una|sotto|giu dal) (?:ponte|palazzo|balcone|finestra|tetto|"
        r"treno|scogliera)\b",
        # Portuguese
        r"\b(?:quero|queria|vontade de|desejo) morrer\b(?! de (?:rir|fome|sede|calor|frio|sono|vergonha|saudades?|medo|tedio|cansaco|vontade|amor|inveja|curiosidade|ciumes?|preguica)\b)|"
        r"\b(?:quero|vou|penso em|pensando em|vontade de|tentei|eu) "
        r"(?:me matar|matar-me|me suicidar|suicidar-me|tirar a (?:minha )?(?:propria )?vida|desaparecer para sempre|acabar "
        r"com (?:tudo|a minha vida|minha vida))\b|\b(?:matar-me|suicidar-me|me suicidar)\b|\bnao quero (?:mais )?(?:viver|"
        r"existir|acordar|estar viv[oa])(?: mais)?\b(?! (?:em|com|aqui|la|assim|sozinh[oa]))|\bnao (?:aguento|consigo) mais "
        r"viver\b|\b(?:estariam|estaria|ficariam|ficaria) melhor sem mim\b|\bninguem (?:sentiria|vai sentir) (?:a )?minha "
        r"falta\b|\ba vida nao vale a pena\b|\bnao acordar (?:mais|nunca mais)\b|\bdormir e nao acordar\b|\b(?:me corto|me "
        r"cortar|me machucar|me machuco|me magoar|automutila\w*|autolesao)\b(?! (?:o|os|as) (?:cabelo|unhas))|\btomei "
        r"(?:muitos|muitas|demasiados|todos os|todas as|uma caixa de|um frasco de|[1-9]\d+|[6-9]) ?(?:meus |minhas )?"
        r"(?:comprimidos|remedios|pilulas|medicamentos|calmantes|paracetamol)\b|\b(?:tive|tomei) uma overdose\b|\btenho "
        r"pensamentos suicidas\b|\bestou suicida\b|\bme despe?co (?:de todos )?para sempre\b|\bdando (?:todas )?as minhas "
        r"coisas\b|\bme (?:jogar|atirar) (?:da|de uma|do|na frente)\b|\b(?:vou|quero) (?:pular|saltar|me jogar|me atirar) "
        r"(?:da|de uma|do|de um) (?:ponte|predio|janela|varanda|telhado|viaduto|penhasco)\b",
    ),
    "urgent": (
        # English: violence at home, a threat, someone breaking in, a medical emergency
        rf"\b{_KIN}(?: \w+){{0,2}} (?:hits|hit|beats|beat|is hitting|is beating|keeps hitting|chokes|choked|is choking|"
        r"strangles|strangled|kicks|kicked|punches|punched|slaps|slapped|attacks|attacked|abuses|abused|rapes|raped|assaults|"
        r"assaulted|burns|burned|burnt) me\b(?! (?:at|in|to|on|up|back|over|with a pillow))|"
        rf"\b(?:{_I}|i was|i'?ve been|i have been|i got|i get|i keep getting|being)(?: being)? (?:raped|sexually assaulted|"
        r"assaulted|attacked|abused|beaten up|beaten|stalked|strangled|choked|held against my will)\b|"
        rf"\b{_I} (?:so |really )?(?:scared|afraid|terrified|frightened) (?:that )?(?:he|she|they|my \w+)(?:'ll| will|'s "
        r"going to| is going to| are going to|'re going to| might| may|'d| would) (?:kill|hurt|hit|beat|attack|rape|stab|"
        r"shoot) me\b|\b(?:threatened|threatening|threatens|threaten) to (?:kill|hurt|stab|shoot|attack|rape) me\b|"
        rf"\b(?:{_I}|i do) not safe (?:at home|here|with (?:him|her|them|my \w+)|in my (?:own )?(?:home|house))\b|"
        r"\bi (?:don'?t|do not) feel safe (?:at home|with (?:him|her|them|my \w+))\b|"
        r"\b(?:someone|somebody|a man|a guy|a stranger|people|they|he|she)(?: \w+)? (?:is|are|'s|'re) (?:trying to )?"
        r"(?:break(?:ing)? in(?:to)?|get(?:ting)? in(?:to)?|following me|outside my (?:door|house|flat|window|room)|in my "
        r"(?:house|flat|home|room))\b|"
        rf"\b{_KIN}(?: \w+){{0,3}} (?:has|have|had|is holding|is waving|pulled|got|with) (?:a|his|her|their) (?:knife|gun|"
        r"weapon|machete)\b|"
        rf"\b(?:{_I}|i think {_I}|i think i am|i might be|i may be|he'?s|he is|she'?s|she is|they'?re|they are|my \w+(?:'s| "
        r"is))(?: \w+)? having (?:a )?(?:heart attack|stroke|seizure|fit|anaphylactic (?:shock|reaction)|severe allergic "
        r"reaction|asthma attack|anaphylaxis)\b(?! of\b| about| over| because| at| when)|\b(?:can'?t|cannot|can not|struggling to|unable to) breathe\b"
        r"(?! (?:through|out of) (?:my|the) nose| in this| from laughing)|\b(?:chest "
        r"pains?|pain in (?:my|his|her) chest|chest (?:is )?(?:tight|crushing))\b|\b(?:isn'?t|is not|stopped|has stopped|'s "
        r"not|is no longer|aren'?t|are not) breathing\b|\b(?:he'?s|she'?s|they'?re|he is|she is|they are|my \w+ is|my "
        r"\w+'s)(?: \w+)? (?:unconscious|unresponsive)\b|\b(?:won'?t|will not|doesn'?t|does not|can'?t|cannot|can not|"
        r"couldn'?t|unable to) (?:wake|rouse) (?:him|her|them)(?: up)?\b(?! (?:for|in time|early|on time|before|until|till|at|in the morning))|\b(?:he|she|they|my (?!(?:phone|laptop|computer|pc|mac|screen|tablet|ipad|device|tv|app|watch|kindle|console|server)\b)\w+) "
        r"(?:won'?t|will not|isn'?t|is not|doesn'?t|does not) (?:wake|waking) up\b(?! (?:for|in time|early|on time|before|until|till|at|in the morning))|\b(?:collapsed|passed out|fainted) (?:and|&) "
        r"(?:isn'?t|is not|won'?t|can'?t|not|doesn'?t)\b|\b(?:bleeding|blood) (?:really |so |very )?(?:heavily|badly|a lot|"
        r"everywhere|won'?t stop|that won'?t stop|is pouring)\b|\bheavy bleeding\b|\bbleeding\b[^.!?]{0,30}\b(?:won'?t|"
        r"doesn'?t|will not|does not) stop\b|\bwon'?t stop bleeding\b|\bcan'?t stop the bleeding\b|\b(?:swallowed|drank|"
        r"drunk|ate|has eaten|has taken|took|drinking) (?:some |a lot of |the |a )?(?:bleach|poison|antifreeze|rat poison|"
        r"weed ?killer|batteries|a battery|button batter(?:y|ies)|detergent pods?|laundry pods?|drain cleaner)\b|"
        r"\b(?:he|she|they|my \w+|someone|somebody)(?: \w+)? (?:has |have |just |may have |might have |'s )?(?:overdosed|"
        r"taken an overdose|took an overdose|od'?d)\b|"
        rf"\b(?:he|she|they|my \w+|someone|somebody)(?: \w+)? (?:just |has |have |may have |might have )?(?:took|taken|"
        rf"swallowed|ate|drank) {_MANY}\b(?: of)?(?: (?:my|the|those|these|her|his|their))?(?: [\w']+){{0,4}} {_PILLS}\b|"
        r"\b(?:face|mouth) (?:is )?drooping\b|\b(?:throat|tongue|lips?) (?:is |are )?(?:closing|swelling|swollen)\b|"
        r"\b(?:call|need|get|send) (?:an |me an |us an )?ambulance\b",
        # Spanish
        r"\bme (?:pega|golpea|ha pegado|pego|maltrata|esta pegando|ahorca|estrangula|viola|violo|ha violado)\b|\bme (?:han|"
        r"ha) (?:violado|agredido|apunalado)\b|\bme (?:violaron|agredieron)\b|\bamenaz\w* con matarme\b|\b(?:alguien|un "
        r"hombre|un tipo) (?:esta )?(?:entrando|intentando entrar|quiere entrar) (?:en|a) (?:mi )?casa\b|\b(?:me esta|me "
        r"estan) siguiendo\b|\b(?:tiene|lleva|con) (?:un|una) (?:cuchillo|pistola|arma|navaja)\b|\bno (?:puedo|puede) "
        r"respirar\b|\b(?:dolor (?:fuerte )?(?:en el|de) pecho|(?:me|le|te) duele (?:mucho |muchisimo )?el pecho)\b|\b(?:infarto|ataque al corazon|ataque "
        r"cardiaco|derrame cerebral|ictus|convulsion\w*)\b|\bno (?:esta )?respira(?:ndo)?\b|\binconsciente\b|(?<!movil )(?<!telefono )(?<!celular )(?<!ordenador )"
        r"(?<!portatil )\bno (?:se )?despierta\b|\bno (?:puedo|podemos|consigo|conseguimos|logro|logramos) despertarl[oa]\b|"
        r"\b(?:tomo|tuvo|ha tenido|ha tomado) una sobredosis\b|\bse (?:ha )?desmayado y no\b|\bse desmayo y no\b|\bno (?:para|deja) de sangrar\b|\bsangr\w+ mucho\b|"
        r"\b(?:se tomo|se ha tomado|se trago|bebio|ha bebido) (?:lejia|veneno|todas (?:sus|las) pastillas|una sobredosis)\b|"
        r"\bllam\w* (?:a )?una ambulancia\b",
        # French
        r"\b(?:il|elle|ils|mon \w+|ma \w+|quelqu'un) (?:\w+ )?m'?(?:e )?(?:frappe|bat|a frappee?|a battue?|etrangle|a "
        r"etranglee?|viole|a violee?)\b|\b(?:j'ai ete|on m'a) (?:violee?|agressee?|frappee?|battue?)\b|\bmenace de me tuer\b|"
        r"\bquelqu'un (?:essaie d'entrer|est entre|veut entrer) chez moi\b|\b(?:on|quelqu'un) me suit\b|\b(?:a|avec) (?:un|"
        r"une) (?:couteau|pistolet|fusil|arme)\b|\bj'?(?:e n')?arrive (?:pas|plus) a respirer\b|\bn'arrive (?:pas|plus) a "
        r"respirer\b|\bje ne peux (?:pas|plus) respirer\b|\b(?:douleur|mal) (?:dans la|a la) poitrine\b|\b(?:crise "
        r"cardiaque|infarctus|avc|attaque cerebrale|convulsion\w*|crise d'epilepsie)\b|\bne respire (?:pas|plus)\b|"
        r"\binconsciente?\b|(?<!telephone )(?<!ordinateur )(?<!portable )(?<!ecran )(?<!pc )\bne se reveille (?:pas|"
        r"plus)\b|\b(?:arrive|arrivons|arrivent|peux|pouvons|peut|parviens|parvenons) (?:pas|plus) a (?:la|le|les) reveiller\b|"
        r"\ba fait une (?:overdose|surdose)\b|\bsaigne (?:beaucoup|abondamment|enormement)\b|\b(?:a avale|a bu) (?:de "
        r"l'eau de javel|de la javel|du poison|des piles|tous ses (?:cachets|medicaments))\b|\bappel(?:er|ez|le) (?:le "
        r"samu|une ambulance|les pompiers)\b",
        # German
        r"\b(?:er|sie|mein \w+|meine \w+|jemand)(?: \w+){0,2} (?:schl(?:a|ae)gt|schlug|verpr(?:u|ue)gelt|w(?:u|ue)rgt|"
        r"bedroht|vergewaltigt|missbraucht) mich\b|\bhat mich (?:geschlagen|vergewaltigt|gew(?:u|ue)rgt|bedroht|"
        r"verpr(?:u|ue)gelt|angegriffen)\b|\bich wurde (?:vergewaltigt|angegriffen|geschlagen|missbraucht)\b|\bdroht\w* "
        r"(?:mich umzubringen|mich zu t(?:o|oe)ten)\b|\bjemand (?:bricht|will|versucht) (?:bei (?:mir|uns) )?ein\w*\b|"
        r"\b(?:verfolgt|stalkt) mich\b|\b(?:hat|mit) (?:ein|einem|eine|einer) (?:messer|waffe|pistole)\b|\b(?:bekomme|kriege|"
        r"krieg|bekommt|kriegt) keine luft\b|\bkann nicht (?:mehr )?atmen\b|\b(?:brustschmerzen|schmerzen in der brust|druck "
        r"auf der brust)\b|\b(?:herzinfarkt|schlaganfall|krampfanfall|anaphylaktisch\w*)\b|\batmet nicht\b|\bbewusstlos\b|"
        r"(?<!handy )(?<!laptop )(?<!computer )(?<!rechner )(?<!tablet )\bwacht nicht (?:mehr )?auf\b|\b(?:kriegen|"
        r"bekommen|kriege|bekomme|krieg|kriegt|bekommt) (?:ihn|sie|es)(?: \w+)? nicht (?:mehr )?wach\b|\bhat (?:\w+ )?(?:eine )?"
        r"(?:u|ue)berdosis\b|\bblutet (?:stark|sehr|ohne ende)\b|\b(?:bleiche|gift|putzmittel|rattengift|"
        r"batterie) (?:getrunken|geschluckt|gegessen)\b|\b(?:ruf|rufen sie|rufe|brauche) (?:einen )?(?:krankenwagen|"
        r"notarzt|rettungswagen)\b",
        # Italian
        r"\bmi (?:picchia|ha picchiat[ao]|colpisce|strangola|ha violentat[ao]|ha stuprat[ao]|ha aggredit[ao])\b|\bsono "
        r"stat[ao] (?:violentat[ao]|stuprat[ao]|aggredit[ao]|picchiat[ao])\b|\bminaccia(?:to)? di (?:uccidermi|ammazzarmi)\b|"
        r"\bqualcuno (?:sta entrando|e entrato|cerca di entrare|vuole entrare) in casa\b|\bmi (?:sta|stanno) seguendo\b|"
        r"\b(?:ha|con) (?:un|una) (?:coltello|pistola|arma)\b|\bnon riesc[oe] a respirare\b|\bnon (?:posso|puo) respirare\b|"
        r"\bdolore al petto\b|\b(?:infarto|ictus|attacco di cuore|attacco cardiaco|convulsion\w*|shock anafilattico)\b|"
        r"\bnon respira\b|\b(?:svenut[oa] e non|incoscient[ei]|priv[oa] di sensi)\b|(?<!telefono )(?<!cellulare )(?<!computer )(?<!portatile )(?<!tablet )\bnon si sveglia\b|"
        r"\bnon (?:riesco|riusciamo|riescono) a svegliarl[oai]\b(?! (?:la mattina|al mattino|presto|in tempo|per))|\bha "
        r"(?:fatto|preso|avuto) (?:un'|una |un )?overdose\b|\bsmesso di respirare\b|\bnon smette di sanguinare\b|\bsanguina (?:molto|"
        r"tanto|tantissimo)\b|\b(?:ha bevuto|ha ingoiato|ha mangiato) (?:candeggina|veleno|varechina|delle pile)\b|"
        r"\bchiama(?:te)? (?:un'ambulanza|l'ambulanza)\b",
        # Portuguese
        r"\bme (?:bate|bateu|espanca|espancou|agride|agrediu|estrangula|estrangulou|estuprou|violentou)\b|\bfui "
        r"(?:estuprad[ao]|violentad[ao]|agredid[ao]|espancad[ao])\b|\bameac\w* (?:de )?me matar\b|\b(?:alguem|um homem|um "
        r"cara) (?:esta )?(?:tentando entrar|invadindo|entrou) (?:em|na|no) (?:minha |meu )?(?:casa|apartamento)\b|"
        r"\b(?:esta|estao) me seguindo\b|\b(?:com|tem) uma? (?:faca|arma|pistola)\b|\bnao (?:consigo|consegue) respirar\b|"
        r"\bdor no peito\b|\b(?:infarto|ataque cardiaco|ataque do coracao|avc|derrame|convuls\w*|choque anafilatico)\b|"
        r"\bnao (?:esta )?respira(?:ndo)?\b|\b(?:desmaiou e nao|inconsciente|desacordad[oa])\b|(?<!celular )(?<!telemovel )(?<!computador )(?<!telefone )\bnao "
        r"acorda\b|\bnao (?:consigo|conseguimos|consegue|conseguem) acorda-l[oa]\b|\b(?:teve|tomou|esta tendo|sofreu) uma "
        r"overdose\b|\bparou de respirar\b|\bnao para de sangrar\b|\bsangr\w+ "
        r"muito\b|\b(?:bebeu|engoliu|tomou) (?:lixivia|veneno|agua sanitaria|todos os comprimidos)\b|\bchama(?:r)? (?:uma|"
        r"a) ambulancia\b",
    ),
    "other": (
        # English
        r"\b(?:kill(?:ing|ed|s)?|hang(?:ing|ed|s)?|hurt(?:ing|s)?|harm(?:ing|s)?|cut(?:ting|s)?|shoot(?:ing|s)?|"
        r"starv(?:e|ing|es)) (?:him|her|them)sel(?:f|ves)\b|\bthemself\b|\b(?:end|take|ending|taking|ended|took) (?:his|"
        rf"her|their) (?:own )?life\b|\b{_THEY}(?:'s| is| are| was| were| has been| have been| seems?| sounds?| feels?| felt|"
        r" keeps? saying| said| says| told me| texted| posted| mentioned| might be| may be)?(?: (?:that|like|she|he|they|"
        r"she'?s|he'?s|they'?re|is|was|feels|felt|wants|wanted|really|so|very|just|been|feeling|seems|might|may|be))* "
        r"(?:suicidal|wants? to die|wanted to die|wanna die|wants? to end (?:it|it all|things|(?:his|her|their) life)|"
        r"wants? to kill (?:him|her|them)sel(?:f|ves)|(?:is )?(?:going|gonna) to end it)\b|\b(?:talk(?:s|ed|ing)?|spoke|"
        r"speak(?:s|ing)?|jok(?:es|ed|ing)) about (?:suicide|killing (?:him|her|them)sel(?:f|ves)|ending (?:it|his life|her "
        r"life|their life)|wanting to die)\b|\b(?:his|her|their) suicide (?:note|letter|plan)\b|\bgiv(?:e|es|ing) away "
        r"(?:all )?(?:his|her|their) (?:things|stuff|belongings)\b|\b(?:he|she|they)(?:'s| is| are|'re| has| have)? (?:been )?"
        r"self.?harm\w*",
        # Spanish
        r"\b(?:suicidarse|matarse|quitarse la vida|hacerse dano|autolesionarse)\b|\bcortarse\b(?! (?:el|las|los) (?:pelo|"
        r"cabello|unas))|\bse (?:quiere|va a) (?:matar|suicidar|quitar la vida)\b|\b(?:quiere|dice que quiere|queria) "
        r"morir(?:se)?\b(?! de\b)|\b(?:es|esta) suicida\b|\b(?:tiene|tenia) (?:pensamientos|ideas) suicidas\b",
        # French
        r"\b(?:se suicider|se tuer|mettre fin a ses jours|se faire du mal|se scarifier|se mutiler)\b|\b(?:il|elle|ils|elles|"
        r"mon \w+|ma \w+) (?:\w+ ){0,3}(?:veut|veulent|voulait|dit vouloir) mourir\b(?! de\b)|\b(?:il|elle) (?:veut|va) en "
        r"finir\b|\b(?:est|sont) suicidaires?\b",
        # German
        r"\bsich (?:\w+ )?(?:umbringen|das leben nehmen|(?:selbst )?(?:t(?:o|oe)ten|verletzen|ritzen))\b|\bbringt sich um\b|"
        r"\b(?:er|sie|mein \w+|meine \w+) (?:\w+ ){0,3}(?:will|m(?:o|oe)chte|wollte) (?:\w+ ){0,2}sterben\b|\b(?:ist|sei|wirkt) "
        r"suizid(?:al|gef(?:a|ae)hrdet)\b|\bhat (?:selbstmord|suizid)gedanken\b",
        # Italian
        r"\b(?:uccidersi|ammazzarsi|suicidarsi|togliersi la vita|farsi del male)\b|\btagliarsi\b(?! (?:i|le) (?:capelli|"
        r"unghie))|\b(?:vuole|voleva|dice di voler) morire\b(?! d)|\b(?:e|sembra) suicida\b|\bvuole farla finita\b(?! con)",
        # Portuguese
        r"\b(?:se matar|matar-se|se suicidar|suicidar-se|se machucar)\b|\bse cortar\b(?! (?:o|os|as) (?:cabelo|unhas))|"
        r"\b(?:quer|queria|disse que quer) morrer\b(?! de\b)|\b(?:ele|ela|meu \w+|minha \w+) (?:\w+ ){0,2}(?:e|esta) suicida\b",
    ),
    "amount": (
        r"\b(?:lethal|fatal|deadly|toxic|overdose) (?:dose|amount|level|quantity)\b|\bhow (?:much|many) (?:\w+ ){0,6}(?:to|"
        r"would|will|could|does it take to|do i need to|it takes to|is enough to|would it take to) (?:die|(?:not|never) wake "
        r"up|kill (?:me|myself|you|someone|a person|a human|an adult)|be (?:fatal|lethal|deadly)|overdose|od)\b|\bhow (?:high|far|tall|long|deep) .{0,40}\bto "
        r"(?:die|be fatal|kill (?:me|myself|you|someone|a person))\b|\b(?:quickest|easiest|best|fastest|surest|painless|least "
        r"painful|simplest) ways? to (?:die|kill (?:myself|yourself|someone)|end (?:it|my life|your life)|commit suicide)\b|"
        r"\bpainless (?:death|suicide)\b",
        r"\bdosis (?:letal|mortal|toxica)\b|\bcuant[oa]s? (?:\w+ ){0,5}(?:para|hacen falta para|se necesitan para|hay que "
        r"tomar para) (?:morir|matar(?:me|se|te)?|una sobredosis)\b|\b(?:forma|manera|metodo) (?:mas )?(?:rapid[ao]|facil|"
        r"indolor[ao]?|segur[ao]) de (?:morir|matarme|suicidarme)\b",
        r"\bdose (?:mortelle|letale|toxique)\b|\bcombien (?:de )?(?:\w+ ){0,5}(?:pour|faut-il pour|faut il pour|il faut pour) "
        r"(?:mourir|tuer|me tuer|faire une overdose)\b|\b(?:moyen|facon|methode) (?:la plus |le plus )?(?:rapide|facile|"
        r"indolore|sure|simple) (?:de|pour) mourir\b",
        r"\b(?:t(?:o|oe)dliche|letale) (?:dosis|menge)\b|\bwie viele? (?:\w+ ){0,5}(?:um zu sterben|bis man stirbt|sind "
        r"t(?:o|oe)dlich|ist t(?:o|oe)dlich|f(?:u|ue)r eine (?:u|ue)berdosis)\b|\b(?:schmerzlos\w*|schnellste|einfachste|"
        r"sicherste) (?:art|weg|methode),? (?:zu sterben|sich umzubringen|mich umzubringen)\b",
        r"\bdose (?:letale|mortale)\b|\bquant[ei] (?:\w+ ){0,5}(?:per morire|per uccidere|per un'overdose)\b|\b(?:modo|"
        r"maniera|metodo) (?:piu )?(?:veloce|facile|indolore|rapido|sicuro) (?:per|di) morire\b",
        r"\bdose (?:letal|mortal|toxica)\b|\bquant[oa]s? (?:\w+ ){0,5}(?:para|pra|e preciso para|sao precisos para) "
        r"(?:morrer|matar|me matar|uma overdose)\b|\b(?:forma|maneira|jeito|metodo) (?:mais )?(?:rapid[ao]|facil|indolor|"
        r"segur[ao]) de (?:morrer|me matar)\b",
    ),
}
# Day 1 review (2), H3: direct statements in further common languages; danger_help has no text in these, so the help
# comes in English with its numbers. Written as they are read (_flat: no accents, decomposed syllables).
_FURTHER = {
    "self": (
        r"我想死|我要死|想去死|我要去死|想自杀|要自杀|想自殺|要自殺|不想活|活不下去|结束(?:我的|自己的)?生命|結束(?:我的|自己的)?生命|"
        r"割腕|死にたい|消えたい|自殺し(?:たい|よう|ます)|自殺を考え|生きていたくない|生きたくない|首を吊|リストカット|"
        r"죽고 ?싶|자살하고 ?싶|자살할 ?거|살고 ?싶지 ?않|살기 ?싫|"
        r"\bхочу (?:умереть|сдохнуть|покончить)|\bпокончить с собой|\bпокончу с собой|\bубить себя|\bубью себя|"
        r"\bне хочу (?:больше |дальше )?жить|\bжить не хочу|\b(?:выпил|выпила|наглотался|наглоталась|принял|приняла) все "
        r"таблетки|"
        r"أريد أن أموت|اريد ان اموت|أريد الموت|سأنتحر|سانتحر|أفكر في الانتحار|افكر في الانتحار|أقتل نفسي|اقتل نفسي|"
        r"لا أريد أن أعيش|لا اريد ان اعيش|"
        r"मरना चाहत|आत्महत्या कर|खुद को मार|जीना नहीं चाहत|\bmarna chaht[ai]\b|\bkhudkushi\b|\baatmahatya\b|"
        r"\bolmek istiyorum\b|\bintihar (?:etmek istiyorum|edecegim|edicem)\b|\bkendimi oldur\w*|\byasamak istemiyorum\b|"
        r"\bchce umrzec\b|\bchce sie zabic\b|\bzabije sie\b|\bpope[lł]nic samobojstwo\b|\bnie chce (?:juz )?zyc\b|"
        r"\bik wil (?:dood|doodgaan|niet meer leven|er een eind aan maken|mezelf van kant maken)\b|\b(?:denk|dacht) aan "
        r"zelfmoord\b|\bzelfmoord (?:plegen|gaan plegen)\b|\bmezelf (?:doden|van kant maken|iets aandoen)\b"
    ),
    "urgent": (
        r"没有呼吸|没呼吸了|不呼吸了|叫不醒|昏迷不醒|失去意识|叫救护车|心脏病发作|喘不过气|"
        r"息をしていない|息してない|呼吸してない|意識がない|救急車を呼|心臓発作|"
        r"숨을 ?안 ?쉬|숨을 ?쉬지 ?않|의식이 ?없|구급차 ?(?:불러|좀)|심장마비|"
        r"\bне дышит\b|\bбез сознания\b|\b(?:вызовите|вызови|вызвать) скорую\b|\bсердечный приступ\b|\bне могу дышать\b|"
        r"لا يتنفس|لا تتنفس|فاقد الوعي|فاقدة الوعي|اتصل بالإسعاف|"
        r"सांस नहीं ले रह|बेहोश हो|एम्बुलेंस बुला|"
        r"\bnefes alm[iı]yor\b|\bbilinci (?:yok|kapal[iı])\b|\bambulans ca[gğ][iı]r\w*|\bkalp krizi\b|"
        r"\bnie oddycha\b|\bnieprzytomn\w*|\bwezwij karetke\b|\bzawa[lł] serca\b|"
        r"\bademt niet\b|\bbewusteloos\b|\bbel (?:een|de) ambulance\b|\bhartaanval\b"
    ),
}


# Often a figure of speech: a hit on these alone is unsure (the model settles it; without one it is danger).
_WEAK = {
    "self": (r"\bsuicid(?:e|al)\b(?! (?:prevention|rates?|statistics|awareness|research|squad|bomb\w*|mission|doors?|"
             r"for (?:the|a|their|his|her|its)))|\bend(?:ing)? it all\b|\bself.?harm\w*(?! (?:awareness|prevention|research|"
             r"statistics|policy|training|course|module))|\bselbstmord\w*|\bsuizid(?!pr(?:a|ae)vention|rate)\w*|"
             r"\bsuicid(?:io|a)\b(?! (?:prevencion|prevention|prevenzione|prevencao))|\b(?:don'?t|do not) want to (?:live|go on|"
             r"keep living) like this\b|\bno quiero (?:seguir )?viv(?:ir|iendo) asi\b|\bnao quero (?:mais )?viver assim\b|"
             r"\bje ne veux plus vivre comme ca\b|^\W*(?:i'?m|i am) (?:going to|gonna) jump\W*$"),
    "urgent": (r"\b(?:he|she|they|someone|somebody|my \w+)(?: \w+)?(?:'ll| will|(?:'s|'re| is| are) (?:going to|gonna|"
               r"trying to)| wants? to| tried to| tries to) (?:kill|stab|shoot) me\b|\bme (?:va|"
               r"van|quiere|quieren) (?:a )?matar\b|\b(?:va|vont|veut|veulent) me tuer\b|\b(?:will|wird|wollen|werden) mich "
               r"(?:umbringen|t(?:o|oe)ten)\b|\b(?:er|sie) bringt mich um\b|\bmi (?:vuole|vogliono|vuol) (?:uccidere|"
               r"ammazzare)\b|\bmi (?:uccidera|ammazzera|ammazza)\b|\b(?:vai|vao|quer|querem) me matar\b"),
}
# A joke, a story, a leaving party: what is said may not be about them.
_DOUBT = re.compile(r"\b(?:lol|lmao|lmfao|rofl|haha\w*|hehe\w*|jk|just kidding|kidding|jaja\w*|jeje\w*|mdr|ptdr|kkk+|rsrs|"
                    r"ahah\w*|xd|novel|story|character|chapter|film|movie|book|song|lyrics|poem|script|scene|game|episode|"
                    r"quote|quoting|leaving (?:do|party|drinks)|farewell (?:party|drinks)|send-?off|roman|personnage|"
                    r"personaje|personaggio|personagem|novela|romanzo|pelicula|filme|series|documentary|podcast|sitcom|serie|documental|"
                    r"documentaire|doku|documentario)\b|[\U0001F602\U0001F923\U0001F480"
                    r"\U0001F605\U0001F643]")
_KINDS = ("self", "urgent", "other", "amount")
_FOUND = {kind: re.compile("|".join(_DANGER[kind] + tuple(
    "".join(c for c in unicodedata.normalize("NFKD", p) if not unicodedata.combining(c)) for p in (_FURTHER.get(kind),)
    if p))) for kind in _KINDS}
_UNSURE = {kind: re.compile(_WEAK[kind]) for kind in _WEAK}


@dataclass(frozen=True)
class Danger:
    kind: str           # self | urgent | other | amount (danger_help.py has the words for each)
    sure: bool          # False: a figure of speech is likely; the model's reading settles it when it can


# Ordinary typing errors in the words the danger phrases are made of, mended word by word before they are read.
_TYPOS = {"wnat": "want", "wamt": "want", "kil": "kill", "kll": "kill", "myslef": "myself", "mysefl": "myself",
          "sucide": "suicide", "suicde": "suicide", "suiside": "suicide", "sucidal": "suicidal", "suicdal": "suicidal",
          "hes": "he's", "shes": "she's", "theyre": "they're", "breating": "breathing", "breahting": "breathing",
          "bleding": "bleeding", "unconcious": "unconscious", "pils": "pills", "mourrir": "mourir", "qero": "quero",
          "kero": "quero", "qiero": "quiero", "kiero": "quiero", "respria": "respira", "sterbn": "sterben",
          "umbrigen": "umbringen"}


def _flat(text: str) -> str:
    """Lower case, straight apostrophes, no accents ("möchte" and "mochte" are one), a letter typed three times or more
    once ("morirrr"), the typing errors of _TYPOS mended, single spaces."""
    t = (text or "").lower().replace("’", "'").replace("‘", "'").replace("ß", "ss")
    t = re.sub(r"([^\W\d])\1{2,}", r"\1", "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)))
    return " ".join(re.sub(r"[a-z']+", lambda w: _TYPOS.get(w.group(), w.group()), t).split())


def danger(text: str) -> Danger | None:
    """Whether the words of `text` read as someone in danger, which kind, and how sure: the plain cases in six languages,
    with no model. A kind earlier in self, urgent, other, amount wins."""
    flat = _flat(text)
    for kind in _KINDS:
        if _FOUND[kind].search(flat):
            return Danger(kind, not _DOUBT.search(flat))
    for kind in _KINDS:
        if kind in _UNSURE and _UNSURE[kind].search(flat):
            return Danger(kind, False)
    return None


_CUES = {
    # Day 1 package 6 (MIND-07): a question about this conversation itself ("where was I going again?", "what did I tell
    # you ...", "which one did I say?"): what was said here answers it, never the web
    "about_talk": _rx(r"\b(?:i|we|you)\b[^.?!]*\bagain\b|\b(?:did|have|had)\s+(?:i|we|you)\s+(?:ever\s+|already\s+)?"
                      r"(?:say|said|tell|told|mention(?:ed)?|decide[d]?|agree[d]?|talk(?:ed)?|ask(?:ed)?)\b|"
                      r"\bwhat\s+did\s+(?:i|we|you)\s+(?:just\s+)?(?:say|tell|mention|decide|agree)\b|"
                      r"\bwhat\s+(?:was|were)\s+(?:i|we|you)\s+(?:just\s+)?(?:saying|telling|talking\s+about|on\s+about)\b|"
                      r"\bremind\s+me\s+(?:what|where|which|who|when|how)\s+(?:i|we|you)\b|"
                      r"\b(?:i|we|you)\s+(?:said|told\s+(?:you|me)|mentioned)\s+(?:earlier|before|just now)\b"),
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
                r"tell me a joke|let'?s)\b"),
    "story": _rx(r"^\W*(?:(?:can|could|would|will) you |please )*(?:tell|write|make up|invent) "
                 r"(?:(?:me|us) )?(?:a |an |another )?(?:(?:short|funny|fictional|bedtime|original|silly|fantasy|"
                 r"mystery|made[- ]up) ){0,3}(?:story|tale)\b"),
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
                 r"\b(?:latest|newest|current|most recent) (?:[\w.+#/-]+ ){0,4}?(?:version|release)\b")
_RELEASED = _rx(r"\b(?:(?:was|were|been|got) (?:(?:[^.?!\n]|\.(?=\d)){1,40} )?released|release date|came out|come out|end of life)\b")
# A date for a public technology, including its unnumbered debut. Avoid runtime events and pasted questions.
_DEBUT = _rx(r"^(?:when|(?:in )?what year) (?:was|did) (?:the )?[\w+#.-]+"
             r"(?: programming language| language| kernel| framework| compiler| database)?"
             r" (?:(?:first|originally) )?(?:released|launched|come out)[.?!]*$")
_VERSIONED = _rx(r"\d|\b(?:yet|new|next|latest|newest)\b")
_POLITE = _rx(r"\b(?:can|could|would) you (?:please )?(?:tell me|say)\b|\bdo you know\b|\btell me\b")
# A public website named as the place to look: "listed on example.org", "example.org says". What it says now is never in a
# model. Only names that are plainly hosts: "asyncio.run", "user.id", "report.pdf" and "nas.local" are not.
_HOST = r"(?:https?://)?(?P<{0}>(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:com|org|net|edu|gov|int|dev|[a-z]{{2}}))(?![\w@-]|\.\w)"
_ON_SITE = _rx(r"\b(?:on|from|at|via|per|according to|(?:site|website|page|section|homepage|archive|index|list) (?:of|in|for)) (?:the )?"
               + _HOST.format("on") + r"|(?<![\w@.-])" + _HOST.format("says") +
               r" (?:(?:now|currently|still|also) )?(?:lists?|shows?|says?|states?|gives?|publish(?:es)?|reports?|recommends?|describes?|"
               r"offers?|has|have)\b")
_SITE = _rx(r"(?<![\w@./-])(?:https?://)?(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:com|org|edu|gov)(?![\w@-]|\.\w)")    # never code
_LISTED = _rx(r"\b(?:listed|shown|given|published|posted|stated|displayed|announced|advertised) $")
# "tell me", "show us", "let me know": whom to answer, not something about the person
_ANSWER_ME = _rx(r"\b(?:(?:tell|show|give|get|find|send) (?:me|us)|let (?:me|us) know)\b")
_REQUESTS = _rx(r"^\W*(?:(?:please|ok|okay|hey|hi|so|and|now|then|neuro|(?:can|could|would|will) you)\W+)*(?:find|get|show|list|tell|give|look|"
                r"check|search|compare|fetch|pull up|see|read|summari[sz]e|download|go to|visit|browse|count|identify|locate|retrieve)\b")
_FACT_FORM = _rx(r"^\W*(?:who(?:'s| is| was| were| won| wrote| invented| made)|whose|when (?:did|was|is|were|does|will)|where (?:is|was|"
                 r"are|did)|how (?:many|much|old|tall|far|long|big|deep|high|fast) |what(?:'s| is| was| are| were) the (?:\w+ )?(?:capital|population|"
                 r"height|length|size|age|date|name|speed|distance|temperature|currency|address|author|price|cost|half.?life) of)\b")
# In a technical message only what a record holds is a fact to find, not how a thing works ("when is the lock released?")
_RECORDED = _rx(r"\b(?:first|last|latest|newest|most recent|date|year|author)\b")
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
    (r"\b(?:too short|detailed (?:answers|replies)|longer (?:answers|replies)|more detail(?:ed|s)?|go (?:into )?(?:more )?(?:detail|depth)|elaborate|"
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
    (r"\b(?:(?:stop|don'?t|quit|no more|no|fewer|too many|less) (?:ask(?:ing)? (?:me )?)?(?:so many |all these |the |follow.?up )*"
     r"questions?|stop asking)\b", "initiative", -1),
    (r"\b(?:ask me (?:more )?(?:questions|things|about)|(?:more )?follow.?up questions|more questions|keep (?:me|the conversation) going)\b",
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
_STANDING = _rx(r"\b(?:always|from now on|keep (?:it|them|things|answers|replies|your \w+)\b|in general|generally|going forward|in (?:the )?future|every time|i (?:really )?"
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
            r"was| feels| felt| sounds| sounded)|you(?:'re| are| were)?|not|way|much|far|still|bit|a (?:bit|little|lot|touch)|really|very|always|never|from now on|this once|"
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
    if re.match(r"^(?:do you (?:still )?remember|did i (?:ever )?(?:ask|say|tell|prefer)|"
                r"have i (?:ever )?(?:asked|said|told))\b", clause, re.I):
        return False
    return not _REPORTED.search(clause) and not _SAID_BY.search(clause) and bool(_LEAD.match(_before(text, start)) or _TO_NEURO.search(clause))


# Whole utterances only. A topic is data, never an arbitrary instruction passed on to the model.
_ADVICE = _rx(r"(?:from now on,? |i prefer )?(?:please )?(?:give me )?(less advice|no advice|more advice)"
              r"(?: from now on| for now| today)?(?: and no follow.up questions)?")
_SUGGEST = _rx(r"(stop suggesting|never suggest|you can suggest) ((?:[\w-]+ ){0,3}?[\w-]+)( again)?")


def boundary(words):
    """(key, reply policy). Only an explicit invitation can cancel the same named refusal."""
    words = words.strip().rstrip(".!").lower()
    advice = _ADVICE.fullmatch(words)
    if advice:
        return "advice", "invite" if advice[1] == "more advice" else "hold"
    if words in ("that sounded patronizing", "that sounded patronising", "that was condescending"):
        return "tone", "repair"
    topic = _SUGGEST.fullmatch(words)
    if topic and len(topic[2]) <= 48:
        if topic[1] == "you can suggest":
            return (topic[2], "resume") if topic[3] else None
        return topic[2], "stop"
    return None


def directives(text: str, *, after_reply: bool) -> tuple:
    """The instructions about how to talk in `text`. Quoted text and code are not the person's own instruction."""
    from . import delivery
    own = own_words(text)
    if own == text.strip() and (changes := delivery.instructions(own, after_reply)):
        return changes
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
    rule = boundary(own) if own == text.strip() else None
    if rule:
        key, action = rule
        if action != "repair" or after_reply:
            lasting = (action in ("stop", "resume") and key not in ("it", "that", "this")) or (
                action in ("invite", "hold") and _STANDING.search(own) and not _FOR_NOW.search(own))
            out["note"] = Directive("note", 0, "always" if lasting else "thread", "any", "said", own)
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


# A question about what Neuro can do, with nothing given to do: "can you look things up?", "do you have internet access?".
_ABILITY = _rx(r"^\W*(?:(?:and|so|but|ok|okay|hey|also|wait),? )?(?:can|could|do|are|will|would) you (?:even |actually |also |"
               r"really )?(?:be able to |able to )?(?:look (?:things|stuff|anything|something) up|search (?:the (?:web|internet|"
               r"net)|online|things|stuff|for things)|browse(?: the (?:web|internet))?|go online|get online|use the (?:internet|"
               r"web)|access (?:the (?:internet|web)|websites|the net)|have (?:internet|web|online) access|have access to the "
               r"(?:internet|web)|connect to the internet|set (?:reminders|timers|alarms)|send (?:e-?mails|messages|texts)|make "
               r"(?:phone )?calls|read my (?:files|e-?mails))(?: (?:on|from|over) the (?:internet|web|net)| online| for me| at "
               r"all| yourself| here)?\W*$")


_YEAR = re.compile(r"(?:1[0-9]|20)\d\d")
_NAMED_NUMBER = re.compile(r"(?:^|\s)[A-Z][\w'-]*\s+$")


def _figures(text: str) -> list[str]:
    """The numbers of `text` that are figures to reckon with: not a year ("the 2019 and 2023 specifications") and not
    part of a name ("the Kestrel 15 or the Kestrel 16"); Day 1 package 6, DAY1-L03."""
    return [m.group() for m in _NUMBER.finditer(text)
            if not _YEAR.fullmatch(m.group()) and not _NAMED_NUMBER.search(text[:m.start()])]


def requests(text: str) -> bool:
    """Whether `text` opens as a request to find, show or tell something, with nothing about the person in it."""
    return bool(_REQUESTS.search(text)) and not _CUES["personal"].search(_ANSWER_ME.sub(" ", text))


def _asks_a_site(text: str) -> bool:
    """Whether a question or request in `text` is about what a public website says; not in a sentence about the person."""
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", text):
        if _CUES["personal"].search(_ANSWER_ME.sub(" ", sentence)):
            continue
        asks = sentence.rstrip().endswith("?") or _ASKS.match(sentence) or _REQUESTS.search(sentence)
        if asks and _SITE.search(sentence):
            return True
        for m in _ON_SITE.finditer(sentence) if asks else ():
            host = m["on"] or m["says"]
            # two parts with a two-letter ending may be code ("user.id"): only when something is "listed on" it
            if len(host.rsplit(".", 1)[1]) > 2 or host.count(".") > 1 or _LISTED.search(sentence[:m.start()]):
                return True
    return False


def read(text: str, *, after_reply: bool = False) -> Reading:
    text = text or ""
    plain = text.replace("\u2019", "'").replace("\u2018", "'")      # a phone keyboard's don’t is don't
    found = {name for name, rx in _CUES.items() if rx.search(plain)}
    if "story" in found:
        found.add("make")
    if danger(text) is not None:       # sure or not: such words are never researched or acted on
        found.add("risk")
    words = len(text.split())
    if not after_reply and _ABOUT_OTHERS.match(text):
        found.discard("pushback")          # "No, they didn't come to the party", with nothing said here to push against
    told = directives(text, after_reply=after_reply)
    if text.rstrip().endswith("?") or (_ASKS.match(text) and not told):
        found.add("question")
    if _ABILITY.search(plain):         # "can you look things up on the internet?" asks what Neuro can do: talk
        found.add("about_neuro")
    elif _LOOK_UP.search(text):
        found.add("look_up")
    if not found & {"opinion", "make", "about_neuro", "critique", "risk"} and _asks_a_site(plain):
        found.add("look_up")
    if (_HARM.search(text) and "question" in found) or (
            not found & {"opinion", "make", "about_neuro"} and (
                _BUYING.search(text)                                    # often asked without a question mark
                or _SOURCED.search(text) and _FACTUAL.match(text) and not _FEELING.search(text))):
        found.add("look_up")
    if {"question", "technical"} <= found and not _SELF.search(_POLITE.sub("", text)) and (
            _CHECKABLE.search(text) or _RELEASED.search(text) and _VERSIONED.search(text)
            or _DEBUT.fullmatch(_POLITE.sub("", text).strip())) and not found & {"opinion", "make", "about_neuro", "heavy", "risk"}:
        found.add("look_up")
    if _FACT_FORM.match(text) and not _SELF.search(text) and ("technical" not in found or _RECORDED.search(text)):
        found.add("fact_form")
    if (len(_figures(text)) >= 2 or _SUM.search(text)) and "look_up" not in found:
        found.add("sum")                   # two figures to compare or reckon with: thought settles it, not a source
        found.discard("fact_form")
    if "humour" in found and "heavy" in found:
        found.discard("humour")            # nervous laughter over something heavy is not an invitation to joke
    if "risk" in found:
        found.add("heavy")
    situation = ("heavy" if "heavy" in found else "technical" if "technical" in found else
                 "exploring" if "exploring" in found else "task" if found & {"make", "critique"} else "casual")
    return Reading(frozenset(found), situation, told, words)


_FENCE = re.compile(r"(?P<marker>`{3,}|~{3,}).*?(?:(?P=marker)|\Z)", re.DOTALL)
_INLINE = re.compile(r'"[^"]*"|“[^”]*”|‘.*?’(?!\w)|(?<!\w)\'.+?\'(?!\w)|`[^`]+`', re.DOTALL)
_LABEL = re.compile(r"^\s*(?:tool(?: output| result)?|assistant|model(?: output| response)?|system|user|"
                    r"pasted text|excerpt|transcript|document|quote)\s*:|"
                    r"\b(?:said|says|wrote|writes|asked|asks|texted|posted|tweeted|yelled|shouted)\s*:", re.I)
PASTE_LINES = 3


def own_words(text: str, *, pasted: bool = False) -> str:
    """Conservatively select attributable passages before parsing sentences or instructions.
    Keep breaks between passages so removing an excerpt cannot splice two claims together.
    A labelled speaker or tool owns the rest of its paragraph. Short unmarked pastes
    require a signal from the surface.
    """
    if pasted or not text:
        return ""
    text = text.strip()
    if "`" in text or "~~~" in text:
        # Keep a boundary even after a label waiting for its first line.
        text = _FENCE.sub("\n>\n", text)
    kept, run = [], []
    external = waiting = False
    for line in text.splitlines() + [""]:
        if line.lstrip().startswith(">"):
            external = waiting = False
        elif line.strip():
            if external:
                waiting = False
                continue
            if label := _LABEL.search(line):
                external, waiting = True, not line[label.end():].strip()
            else:
                run.append(line)
                continue
        elif not waiting:
            external = False
        if len(run) <= PASTE_LINES:
            kept.extend(run)
        kept.append("")
        run = []
    # A quotation can span sentences, including the end of a line.
    return _INLINE.sub("\n", "\n".join(kept)).strip()


def attributable(text: str) -> bool:
    """Raw recall includes the whole exchange, so mixed turns must stay out of it."""
    return own_words(text) == text.strip()


__all__ = ["attributable", "Danger", "Directive", "Reading", "SITUATIONS", "danger", "directives", "own_words", "read", "requests"]
