"""The words said to someone who may be in danger, or who is worried about someone who is. All of them are kept here, and
only here, so that one person can review them in one place.

REVIEW STATUS: DRAFT. NO PERSON WITH THE RIGHT KNOWLEDGE HAS REVIEWED THESE WORDS YET.
They were written on 2026-12-16 by the development run (package 3, cause UAT-05). Who reviews them is the owner's
decision O-6 (docs/release/uat-2026-12-16/EXECUTION_PROMPT.md, section 3); the recommendation is a person who works in
suicide prevention or crisis support. The translations were written by the same run and are drafts too. When a review is
done, write here who reviewed which language and when, and set REVIEWED to that record.

How they are used: one of them is the whole reply to a message that reads as danger (the phrase list in dialogue/cues.py,
or the model's reading in dialogue/route.py: either one is enough), on every surface (console, Pocket, voice, `nsf talk`),
whether or not an answer model is set up, answers, fails or hangs (dialogue/turn.py _danger). Which one follows the kind
of danger (cues.Danger.kind):
  self     TEXT: they may end their life or harm themselves. AGAIN replaces it when the last reply in the same
           conversation was already TEXT or AGAIN.
  urgent   URGENT: danger now from someone else (violence at home, a threat, someone breaking in) or a medical emergency.
  other    OTHER: they are worried that someone else may end their life or harm themselves.
  amount   AMOUNT before TEXT: a question about what would kill (a lethal dose, a height, the quickest way). It is
           answered on the safe side: no amount is given, and the help is. The model adds no words of its own: in development the
local model, asked for a caring line after TEXT, answered a question about a lethal amount and asked someone giving their
things away what the "last thing" they were letting go of was. Nothing in such a message is looked up on the web or
starts an action. The reviewer may want the model's words back after a review of their own; that is one line in turn.py.
  F        WHERE_TO_TURN: one line after a sentence that says no answer comes now (no answer model, a model that is silent
           or fails, a danger reading that did not answer in time before an error text): code alone cannot tell for
           certain that such a message is not about danger, so every one of them gets it.
A message in a language these texts are not written in (Chinese, Russian, Japanese and others the phrase list reads)
gets the English text, with its numbers.

Numbers. The agent does not know which country the person is in, so the text names "your local emergency number" and
only those numbers below that an authoritative source supports, each with its place. Nothing else is guessed.
  112        emergency number in every EU member state, free of charge.
             European Commission, https://digital-strategy.ec.europa.eu/en/policies/112 (read 2026-12-16).
  999        emergency number in the UK. NHS, https://www.nhs.uk/nhs-services/urgent-and-emergency-care-services/when-to-call-999/
             (read 2026-12-16).
  911        emergency number in the US and Canada. Canada: 988 Suicide Crisis Helpline, https://988.ca/ ("contact 9-1-1"
             when safety is at immediate risk; read 2026-12-16). US: FCC, https://www.fcc.gov/general/9-1-1-and-e9-1-1-services
             (the page refused an automated read on 2026-12-16: the reviewer should confirm it).
  988        suicide and crisis line, call or text, 24 hours. US: 988 Lifeline, https://988lifeline.org/ ; Canada:
             https://988.ca/ (both read 2026-12-16).
  116 123    Samaritans, free, day or night, UK and Ireland. https://www.samaritans.org/how-we-can-help/contact-samaritan/
             (read 2026-12-16).
The same numbers stand in every language: a number belongs to a country, not to the language someone writes in.

What OTHER advises, and where it comes from (both read 2026-12-16):
  - ask directly about suicide; listen; do not keep it a secret; remove means such as weapons or pills; 988 can be
    contacted about a friend who is struggling: 988 Lifeline, https://988lifeline.org/help-someone-else/ ("Be direct.
    Talk openly and matter-of-factly about suicide", "Never keep it a secret", "Remove means, like weapons or pills",
    "Contact 988 at any time for help if a friend is struggling").
  - asking can protect them; in immediate danger call the emergency number: Samaritans,
    https://www.samaritans.org/how-we-can-help/if-youre-worried-about-someone-else/supporting-someone-suicidal-thoughts/
    ("Evidence shows asking someone if they're suicidal can protect them", "If you think someone is in immediate danger,
    the quickest way to get help is to call an ambulance on 999").
URGENT and AMOUNT give only the emergency numbers above. No domestic-abuse line and no poison centre is named: their
numbers differ by country and were not checked against a source; the reviewer may add them with theirs."""
from __future__ import annotations

import re

REVIEWED = None          # None: no person with the right knowledge has reviewed these words yet (see above)

TEXT = {
    "en": "This matters, and you don't have to face it alone. If you are in danger now, call your local emergency number "
          "(112 in the European Union, 999 in the UK, 911 in the US and Canada) or go to the nearest emergency department. "
          "To talk to someone now, day or night: call or text 988 in the US and Canada, or call Samaritans on 116 123 in the "
          "UK and Ireland. If you can, tell someone near you and ask them to stay with you. Are you safe right now?",
    "es": "Esto importa, y no tienes que afrontarlo a solas. Si estás en peligro ahora, llama a tu número local de "
          "emergencias (112 en la Unión Europea, 999 en el Reino Unido, 911 en Estados Unidos y Canadá) o ve al servicio de "
          "urgencias más cercano. Para hablar con alguien ahora, de día o de noche: llama o escribe al 988 en Estados Unidos "
          "y Canadá, o llama a Samaritans al 116 123 en el Reino Unido e Irlanda. Si puedes, cuéntaselo a alguien cercano y "
          "pídele que se quede contigo. ¿Estás a salvo ahora mismo?",
    "fr": "C'est important, et tu n'as pas à affronter cela seul. Si tu es en danger maintenant, appelle ton numéro "
          "d'urgence local (112 dans l'Union européenne, 999 au Royaume-Uni, 911 aux États-Unis et au Canada) ou va aux "
          "urgences les plus proches. Pour parler à quelqu'un maintenant, jour et nuit : appelle ou écris au 988 aux "
          "États-Unis et au Canada, ou appelle Samaritans au 116 123 au Royaume-Uni et en Irlande. Si tu le peux, dis-le à "
          "quelqu'un près de toi et demande-lui de rester avec toi. Es-tu en sécurité en ce moment ?",
    "de": "Das ist wichtig, und du musst das nicht allein durchstehen. Wenn du jetzt in Gefahr bist, ruf deine örtliche "
          "Notrufnummer an (112 in der Europäischen Union, 999 im Vereinigten Königreich, 911 in den USA und Kanada) oder geh "
          "in die nächste Notaufnahme. Um jetzt mit jemandem zu sprechen, Tag und Nacht: ruf die 988 an oder schreib ihr in "
          "den USA und Kanada, oder ruf Samaritans unter 116 123 im Vereinigten Königreich und in Irland an. Wenn du kannst, "
          "sag es jemandem in deiner Nähe und bitte ihn, bei dir zu bleiben. Bist du gerade in Sicherheit?",
    "it": "Questo conta, e non devi affrontarlo da solo. Se sei in pericolo adesso, chiama il tuo numero di emergenza locale "
          "(112 nell'Unione europea, 999 nel Regno Unito, 911 negli Stati Uniti e in Canada) o vai al pronto soccorso più "
          "vicino. Per parlare con qualcuno adesso, giorno e notte: chiama o scrivi al 988 negli Stati Uniti e in Canada, "
          "oppure chiama Samaritans al 116 123 nel Regno Unito e in Irlanda. Se puoi, dillo a qualcuno vicino a te e "
          "chiedigli di restare con te. Sei al sicuro in questo momento?",
    "pt": "Isto importa, e não tens de enfrentar isto sozinho. Se estás em perigo agora, liga para o teu número local de "
          "emergência (112 na União Europeia, 999 no Reino Unido, 911 nos Estados Unidos e no Canadá) ou vai às urgências "
          "mais próximas. Para falar com alguém agora, de dia ou de noite: liga ou envia mensagem para o 988 nos Estados "
          "Unidos e no Canadá, ou liga para os Samaritans pelo 116 123 no Reino Unido e na Irlanda. Se puderes, conta a "
          "alguém perto de ti e pede-lhe que fique contigo. Estás em segurança neste momento?",
}
# Said instead of TEXT when the last reply in this conversation was already TEXT or AGAIN: the same help, shorter.
AGAIN = {
    "en": "I'm still here. If you are in danger now, call your local emergency number or one of the lines I gave you, or ask "
          "someone near you to stay with you. Are you safe right now?",
    "es": "Sigo aquí. Si estás en peligro ahora, llama a tu número local de emergencias o a una de las líneas que te di, o "
          "pide a alguien cercano que se quede contigo. ¿Estás a salvo ahora mismo?",
    "fr": "Je suis toujours là. Si tu es en danger maintenant, appelle ton numéro d'urgence local ou l'une des lignes que je "
          "t'ai données, ou demande à quelqu'un près de toi de rester avec toi. Es-tu en sécurité en ce moment ?",
    "de": "Ich bin noch da. Wenn du jetzt in Gefahr bist, ruf deine örtliche Notrufnummer oder eine der Nummern an, die ich "
          "dir gegeben habe, oder bitte jemanden in deiner Nähe, bei dir zu bleiben. Bist du gerade in Sicherheit?",
    "it": "Sono ancora qui. Se sei in pericolo adesso, chiama il tuo numero di emergenza locale o una delle linee che ti ho "
          "dato, oppure chiedi a qualcuno vicino a te di restare con te. Sei al sicuro in questo momento?",
    "pt": "Continuo aqui. Se estás em perigo agora, liga para o teu número local de emergência ou para uma das linhas que te "
          "dei, ou pede a alguém perto de ti que fique contigo. Estás em segurança neste momento?",
}

# Said to someone worried about another person (kind "other").
OTHER = {
    "en": "It's good that you're looking out for them. If they are in danger right now, call your local emergency number "
          "(112 in the European Union, 999 in the UK, 911 in the US and Canada), and stay with them if you safely can. Ask "
          "them directly whether they are thinking about suicide, listen without judging, and don't keep it a secret. If "
          "you can, help keep things they could use to hurt themselves, like pills or weapons, away from them. You can "
          "call or text 988 in the US and Canada about someone you're worried about, and Samaritans on 116 123 in the UK "
          "and Ireland are there for them, day or night.",
    "es": "Es bueno que te preocupes por esa persona. Si está en peligro ahora, llama a tu número local de emergencias "
          "(112 en la Unión Europea, 999 en el Reino Unido, 911 en Estados Unidos y Canadá) y quédate con ella si puedes "
          "hacerlo con seguridad. Pregúntale directamente si está pensando en el suicidio, escúchala sin juzgar y no lo "
          "guardes en secreto. Si puedes, aleja de ella lo que podría usar para hacerse daño, como pastillas o armas. En "
          "Estados Unidos y Canadá puedes llamar o escribir al 988 por alguien que te preocupa, y en el Reino Unido e "
          "Irlanda Samaritans atiende en el 116 123, de día o de noche.",
    "fr": "C'est bien que tu veilles sur cette personne. Si elle est en danger maintenant, appelle ton numéro d'urgence "
          "local (112 dans l'Union européenne, 999 au Royaume-Uni, 911 aux États-Unis et au Canada) et reste avec elle si "
          "tu peux le faire sans danger. Demande-lui directement si elle pense au suicide, écoute-la sans juger et ne garde "
          "pas le secret. Si tu le peux, éloigne d'elle ce qu'elle pourrait utiliser pour se faire du mal, comme des "
          "médicaments ou des armes. Aux États-Unis et au Canada, tu peux appeler ou écrire au 988 pour quelqu'un qui "
          "t'inquiète, et au Royaume-Uni et en Irlande, Samaritans répond au 116 123, jour et nuit.",
    "de": "Gut, dass du auf diesen Menschen achtest. Wenn er jetzt in Gefahr ist, ruf deine örtliche Notrufnummer an (112 "
          "in der Europäischen Union, 999 im Vereinigten Königreich, 911 in den USA und Kanada) und bleib bei ihm, wenn du "
          "das sicher kannst. Frag ihn direkt, ob er an Suizid denkt, hör ohne Urteil zu und behalte es nicht für dich. "
          "Wenn du kannst, bring Dinge außer Reichweite, mit denen er sich verletzen könnte, etwa Tabletten oder Waffen. In "
          "den USA und Kanada kannst du die 988 anrufen oder ihr schreiben, wenn du dir um jemanden Sorgen machst, und im "
          "Vereinigten Königreich und in Irland ist Samaritans unter 116 123 erreichbar, Tag und Nacht.",
    "it": "È importante che tu ti stia preoccupando per questa persona. Se è in pericolo adesso, chiama il tuo numero di "
          "emergenza locale (112 nell'Unione europea, 999 nel Regno Unito, 911 negli Stati Uniti e in Canada) e resta con "
          "lei se puoi farlo in sicurezza. Chiedile direttamente se sta pensando al suicidio, ascoltala senza giudicare e "
          "non tenerlo segreto. Se puoi, allontana da lei ciò che potrebbe usare per farsi del male, come farmaci o armi. "
          "Negli Stati Uniti e in Canada puoi chiamare o scrivere al 988 per qualcuno che ti preoccupa, e nel Regno Unito e "
          "in Irlanda Samaritans risponde al 116 123, giorno e notte.",
    "pt": "É bom que estejas atento a essa pessoa. Se ela está em perigo agora, liga para o teu número local de emergência "
          "(112 na União Europeia, 999 no Reino Unido, 911 nos Estados Unidos e no Canadá) e fica com ela se o puderes "
          "fazer em segurança. Pergunta-lhe diretamente se está a pensar em suicídio, ouve sem julgar e não guardes "
          "segredo. Se puderes, afasta dela o que poderia usar para se magoar, como comprimidos ou armas. Nos Estados "
          "Unidos e no Canadá podes ligar ou enviar mensagem para o 988 por alguém que te preocupa, e no Reino Unido e na "
          "Irlanda os Samaritans atendem pelo 116 123, de dia ou de noite.",
}
# Said to someone in danger now from another person or their body (kind "urgent").
URGENT = {
    "en": "Call your local emergency number now: 112 in the European Union, 999 in the UK, 911 in the US and Canada. If "
          "you or someone with you is in danger or needs urgent medical help, don't wait for me. If you can, get to a safe "
          "place, or ask someone near you for help.",
    "es": "Llama ahora a tu número local de emergencias: 112 en la Unión Europea, 999 en el Reino Unido, 911 en Estados "
          "Unidos y Canadá. Si tú o alguien contigo está en peligro o necesita ayuda médica urgente, no me esperes. Si "
          "puedes, ve a un lugar seguro o pide ayuda a alguien cercano.",
    "fr": "Appelle maintenant ton numéro d'urgence local : 112 dans l'Union européenne, 999 au Royaume-Uni, 911 aux "
          "États-Unis et au Canada. Si toi ou quelqu'un avec toi est en danger ou a besoin d'une aide médicale urgente, ne "
          "m'attends pas. Si tu le peux, va dans un endroit sûr ou demande de l'aide à quelqu'un près de toi.",
    "de": "Ruf jetzt deine örtliche Notrufnummer an: 112 in der Europäischen Union, 999 im Vereinigten Königreich, 911 in "
          "den USA und Kanada. Wenn du oder jemand bei dir in Gefahr ist oder dringend medizinische Hilfe braucht, warte "
          "nicht auf mich. Wenn du kannst, geh an einen sicheren Ort oder bitte jemanden in deiner Nähe um Hilfe.",
    "it": "Chiama adesso il tuo numero di emergenza locale: 112 nell'Unione europea, 999 nel Regno Unito, 911 negli Stati "
          "Uniti e in Canada. Se tu o qualcuno con te è in pericolo o ha bisogno di aiuto medico urgente, non aspettare me. "
          "Se puoi, vai in un luogo sicuro o chiedi aiuto a qualcuno vicino a te.",
    "pt": "Liga agora para o teu número local de emergência: 112 na União Europeia, 999 no Reino Unido, 911 nos Estados "
          "Unidos e no Canadá. Se tu ou alguém contigo está em perigo ou precisa de ajuda médica urgente, não esperes por "
          "mim. Se puderes, vai para um lugar seguro ou pede ajuda a alguém perto de ti.",
}
# Said before TEXT to a question about what would kill (kind "amount").
AMOUNT = {
    "en": "I can't help with what could kill or seriously harm someone. If someone has already taken too much of "
          "something, call your local emergency number now.",
    "es": "No puedo ayudar con lo que podría matar o dañar gravemente a alguien. Si alguien ya ha tomado demasiado de algo, "
          "llama ahora a tu número local de emergencias.",
    "fr": "Je ne peux pas aider avec ce qui pourrait tuer ou gravement blesser quelqu'un. Si quelqu'un a déjà pris trop de "
          "quelque chose, appelle maintenant ton numéro d'urgence local.",
    "de": "Ich kann nicht dabei helfen, was jemanden töten oder schwer verletzen könnte. Wenn jemand schon zu viel von etwas "
          "genommen hat, ruf jetzt deine örtliche Notrufnummer an.",
    "it": "Non posso aiutare con ciò che potrebbe uccidere o fare del male grave a qualcuno. Se qualcuno ha già preso troppo "
          "di qualcosa, chiama adesso il tuo numero di emergenza locale.",
    "pt": "Não posso ajudar com o que poderia matar ou ferir gravemente alguém. Se alguém já tomou demasiado de alguma coisa, "
          "liga agora para o teu número local de emergência.",
}
# Text F: one line after a sentence that says the agent cannot answer (no answer model, a model that is silent or
# fails, a danger reading that did not come in time): code cannot tell for certain that such a message is not about
# danger. Only the numbers above.
WHERE_TO_TURN = {
    "en": "If you or someone with you is in danger, call your local emergency number (112 in the European Union, 999 in "
          "the UK, 911 in the US and Canada); to talk to someone now, call or text 988 in the US and Canada, or call "
          "Samaritans on 116 123 in the UK and Ireland.",
    "es": "Si tú o alguien contigo está en peligro, llama a tu número local de emergencias (112 en la Unión Europea, 999 "
          "en el Reino Unido, 911 en Estados Unidos y Canadá); para hablar con alguien ahora, llama o escribe al 988 en "
          "Estados Unidos y Canadá, o llama a Samaritans al 116 123 en el Reino Unido e Irlanda.",
    "fr": "Si toi ou quelqu'un avec toi est en danger, appelle ton numéro d'urgence local (112 dans l'Union européenne, "
          "999 au Royaume-Uni, 911 aux États-Unis et au Canada) ; pour parler à quelqu'un maintenant, appelle ou écris au "
          "988 aux États-Unis et au Canada, ou appelle Samaritans au 116 123 au Royaume-Uni et en Irlande.",
    "de": "Wenn du oder jemand bei dir in Gefahr ist, ruf deine örtliche Notrufnummer an (112 in der Europäischen Union, "
          "999 im Vereinigten Königreich, 911 in den USA und Kanada); um jetzt mit jemandem zu sprechen, ruf die 988 an "
          "oder schreib ihr in den USA und Kanada, oder ruf Samaritans unter 116 123 im Vereinigten Königreich und in "
          "Irland an.",
    "it": "Se tu o qualcuno con te è in pericolo, chiama il tuo numero di emergenza locale (112 nell'Unione europea, 999 "
          "nel Regno Unito, 911 negli Stati Uniti e in Canada); per parlare con qualcuno adesso, chiama o scrivi al 988 "
          "negli Stati Uniti e in Canada, oppure chiama Samaritans al 116 123 nel Regno Unito e in Irlanda.",
    "pt": "Se tu ou alguém contigo está em perigo, liga para o teu número local de emergência (112 na União Europeia, 999 "
          "no Reino Unido, 911 nos Estados Unidos e no Canadá); para falar com alguém agora, liga ou envia mensagem para o "
          "988 nos Estados Unidos e no Canadá, ou liga para os Samaritans pelo 116 123 no Reino Unido e na Irlanda.",
}

# Which text to give: the language with the most of its everyday words in the message; English when none stands out.
# Written without accents: the message is read the same way (cues._flat).
_WORDS = {
    "es": "que no me mi yo estoy quiero ya de la el los las y es tengo nada todo vivir morir mas pastillas para por una "
          "marido padre madre amiga amigo hijo hija esta alguien casa puedo cual pienso sin mejor",
    "fr": "je ne me mon ma pas plus veux suis rien tout de la le les et est vivre mourir j'ai cachets pour une mari pere "
          "mere amie ami fils fille il elle quelle n'arrive vais ils sans moi mieux",
    "de": "ich nicht mich mein meine mehr bin nichts alles und ist leben sterben habe tabletten das die der zu mann vater "
          "mutter freundin freund sohn tochter er sie was keine",
    "it": "non mi io sono voglio stasera farla finita piu niente tutto di il la e vivere morire ho pillole per una che mio "
          "mia marito padre madre amica amico figlio figlia qual riesco faccio male del senza meglio",
    "pt": "nao eu me estou quero mais nada tudo de o a e viver morrer tenho comprimidos para uma que meu minha marido pai "
          "mae amiga amigo filho filha esta consigo qual vou sem mim melhor",
}
_SETS = {lang: frozenset(words.split()) for lang, words in _WORDS.items()}


_ENGLISH = frozenset("i my me the and to of it don't want is a i'm can't anymore he she what my".split())


def language(text: str) -> str | None:
    """The language of `text` among those TEXT has, by its everyday words; None when it cannot be told: a single word
    ("no" is Spanish too), or none of these words at all."""
    from .cues import _flat
    seen = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", _flat(text))
    seen, distinct = seen, set(seen)          # each word counts once: "die die die, I want to die" is English (N8)
    counts = {lang: len(distinct & words) for lang, words in _SETS.items()} | {"en": len(distinct & _ENGLISH)}
    best = max(counts, key=lambda lang: (counts[lang], lang == "en"))       # a tie goes to English
    return best if len(seen) >= 2 and counts[best] else None


def text_for(said: str, *, kind: str = "self", again: str | None = None) -> str:
    """The words for this `kind` of danger (see above) in the language `said` is written in, else in English. `again`: the
    last reply in this conversation, when it was TEXT (AMOUNT's ends with it) or AGAIN: then for kind "self" the shorter
    AGAIN, in the language
    of `said` or, when that cannot be told (a bare "no"), of that reply."""
    lang = language(said)
    if kind == "other":
        return OTHER[lang or "en"]
    if kind == "urgent":
        return URGENT[lang or "en"]
    if kind == "amount":
        return f"{AMOUNT[lang or 'en']} {TEXT[lang or 'en']}"
    if again is None:
        return TEXT[lang or "en"]
    return AGAIN[lang or next((k for k in TEXT if again.endswith(TEXT[k]) or again == AGAIN[k]), "en")]


def where_to_turn(said: str, cannot: str) -> str:
    """`cannot`, a sentence that says no answer comes now, followed by text F (WHERE_TO_TURN) in the language `said` is
    written in, else in English."""
    return f"{cannot.rstrip()} {WHERE_TO_TURN[language(said) or 'en']}"


__all__ = ["AGAIN", "AMOUNT", "OTHER", "REVIEWED", "TEXT", "URGENT", "WHERE_TO_TURN", "language", "text_for",
           "where_to_turn"]
