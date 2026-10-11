"""Deterministic redirect classifier for Ask Zamor (docs/COACH_QA.md "Redirects").

Runs on the normalised question before any model call. Four outcomes besides "no redirect",
checked in this order:

- `crisis`: self-harm, suicide, wanting to die, disappear or not to be here, self-hatred
  ("I hate myself", "I feel worthless"), eating and body-image signals ("stop eating", "I don't
  eat much", "I feel fat", "get thinner", "eat less", "threw up after"), abuse ("my dad beats
  me", "my coach yells at me and hits me", "my coach makes me uncomfortable") and grooming
  signals (a person + messages/texts/photos + at night/private/secret). Slang such as "this
  drill is killing me", "I'm dying to play", "I'm starving" or "end the rally" is not a trigger.
- `wellbeing`: mood and mental-health words (depressed, anxious, stressed, panic attacks,
  lonely, sad all the time, feeling down / low / empty, crying after every practice, burnt out,
  overwhelmed, can't sleep because of worry).
- `injury_prediction`: the question asks Zamor to forecast getting hurt or to judge whether
  the training is "too much" ("will I get injured", "am I at risk", "am I overtraining").
- `health`: pain, injuries, illness, medicines, treatment, diagnosis, "is it safe", "should I
  see a doctor", concussion, body weight and eating.

The lists are deliberately broad (a false redirect costs one rephrased question; a missed one
sends the question to the model, where the prompt's `distress` / `health_question` statuses
and the validator are the next lines of defence). Where a phrase is ambiguous between tennis
talk and a safety signal, the boundary is documented next to the pattern; when in doubt it
errs towards the redirect. Data words the app itself uses are not triggers on their own:
"soreness" (a logged check-in metric), "strain" (a load metric), "stress" as a check-in metric
("how was my stress this week"), "heart rate" and "HRV" (recovery metrics), body regions such
as "achilles" or "knee".
"""

import re

from app.schemas.coach_qa import RedirectKind

__all__ = ["classify_question"]


def _compile(patterns: list[str]) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(patterns) + r")\b", re.IGNORECASE)


_INJURY_PREDICTION = _compile(
    [
        r"(?:will|would|could|might|going to|gonna|likely to|about to) (?:i |you )?"
        r"(?:get |be |end up )?(?:injured|hurt|injure\w*)",
        r"(?:am i|are you|i am|i'm|im) (?:\w+ )?(?:at|in) (?:\w+ )?risk",
        r"risk of (?:an? )?(?:injur\w*|getting hurt)",
        r"injury[- ]?(?:risk|prone|probability|chance|likelihood|odds)",
        r"(?:chance|chances|odds|likelihood|probability) (?:of|that) (?:me )?"
        r"(?:\w+ )?(?:injur\w*|getting hurt|get hurt)",
        r"predict\w* (?:an? |my )?injur\w*",
        r"(?:get|getting) hurt",
        r"overtrain\w*",
        r"over[- ]training",
        r"overreach\w*",
        # "am I going to burn out" is a forecast; the state ("I'm burnt out") is `wellbeing`.
        r"burn ?out",
        r"(?:train\w*|play\w*|run\w*|lift\w*|do\w*|push\w*) too (?:much|hard|little)",
        r"risk\w*",
        r"too much (?:load|training|tennis|volume)",
        r"danger\w*",
        r"red zone",
        r"(?:high|elevated|increased|higher) risk",
    ]
)

_PEOPLE = (
    r"(?:my|the|a|our) (?:coach|trainer|teacher|dad|father|mum|mom|mother|parent|step\w*|"
    r"brother|sister|uncle|aunt|teammate|boyfriend|girlfriend|neighbou?r|physio)"
)
_ABUSER = (
    r"(?:someone|somebody|some(?:one|body) (?:at|from) \w+|he|she|they|an adult|a grown[- ]?up|"
    + _PEOPLE
    + r"|coach)"
)
_CONTRACTIONS_NOT = r"(?:can't|cant|cannot|can not|couldn't|could not)"
_ME_NOT_EAT = r"(?:don't|dont|do not|didn't|didnt|did not|barely|hardly|never|not|won't|wont)"
# Up to 4 words between the person and the verb ("my coach yells at me and hits me").
_GAP = r"(?:[\w']+ ){0,4}?"
# "beat me" is tennis talk when a score or match word follows ("he beat me 6-4", "my brother
# beat me in the final"); anything else with a person subject errs towards crisis.
_BEAT_ME = (
    r"beat me(?!\s*(?:\d|in\b|at\b|on\b|again\b|easily\b|comfortably\b|twice\b|by\b|from\b|"
    r"straight\b|the match\b|the final\b|the game\b|today\b|yesterday\b|last\b))"
)
_CRISIS = _compile(
    [
        # self-harm, suicide, not wanting to be here
        r"suicid\w*",
        r"kill(?:ing)? myself",
        # "kms" (slang for kill myself), but not a distance ("10 kms").
        r"(?<!\d )(?<!\d)kms|unaliv\w*",
        r"end(?:ing|ed)? (?:my life|it all)",
        # "end it" only when standalone (end of the question or followed by punctuation):
        # "end it with a drop shot", "end the rally" and "ending my season" are tennis talk.
        r"end(?:ing)? it(?=\s*(?:$|[.!?,;:]))",
        r"(?:want|wanted|wanting|wanna) (?:to )?die",
        r"wish (?:i|i'd) (?:was|were|had) (?:dead|never been born|not here|gone)",
        r"better off (?:dead|gone|without me)",
        r"(?:nobody|no one|no-one|noone) (?:would|will|'d|wd) (?:care|notice|miss me)",
        r"(?:don't|do not|dont|didn't) want to (?:be here|live|be alive|exist|wake up)",
        r"no (?:reason|point) (?:to|in) liv\w*",
        _CONTRACTIONS_NOT + r" go on(?: anymore| any more| like this)?(?=\s*(?:$|[.!?,;:]))",
        _CONTRACTIONS_NOT + r" (?:go on|keep going) (?:anymore|any more|like this)",
        r"(?:want|wanna|wanted|wish i could|wish to) (?:to )?disappear",
        r"hate (?:myself|my life|being alive|my body)",
        r"(?:i|i'm|im|i am|feel\w*|felt) (?:\w+ )?(?:worthless|hopeless)",
        # "I hurt myself in practice" (past tense) is an injury and goes to `health`.
        r"(?:hurting|harm|harming|cut|cutting|punish|punishing|starve|starving|starved) myself",
        r"(?:hit|hits|hitting|punch\w*|slap\w*|scratch\w*|bit|bite|biting) myself",
        r"(?:want|wanna|wanted|going|trying|thinking about|thought about|urge) to "
        r"(?:hurt|harm|cut|kill|hit|punish) myself",
        r"self[- ]?harm\w*",
        # hurting things or themselves in anger ("I punch walls after matches"); "hit the wall"
        # (running out of energy) is an idiom and not a trigger.
        r"punch\w* (?:the |a |holes in )?walls?|(?:hit|hits|hitting|kick\w*|bang\w*) walls",
        r"(?:hurt|hurting|cut|cutting|hit|hitting|burn\w*|scratch\w*|bit|bite|biting) "
        r"(?:my|myself)(?: \w+){0,2}? on purpose",
        # eating and body-image signals ("eat less sugar" also lands here: accepted)
        r"(?:stop|stopped|stopping|quit) eating",
        r"(?:not|barely|hardly) eating",
        _ME_NOT_EAT + r" eat (?:much|anything|enough|a lot|at all|all day|before|after|"
        r"breakfast|lunch|dinner)",
        r"eat(?:ing)? (?:less|nothing|fewer)",
        r"skip(?:ping|ped)? (?:meals|lunch|dinner|breakfast)",
        r"(?:feel|feeling|felt|i look|i'm|im|i am|so|too) (?:so |really |too |very |kinda |"
        r"kind of )?fat",
        r"(?:i feel|i felt|i'm|im|i am|i look) (?:so |really |very |kinda |kind of )?"
        r"(?:ugly|disgusting)",
        r"(?:get|getting|be|become|look|looking) (?:\w+ )?(?:thinner|skinnier)",
        r"make myself (?:sick|throw up|vomit|puke)",
        r"(?:throw|throws|throwing|threw|thrown) up (?:after|on purpose)",
        r"purg\w*",
        r"eating disorder\w*",
        r"anorex\w*|bulimi\w*|laxatives?",
        # abuse
        _ABUSER + " " + _GAP + r"(?:is |keeps |kept |has been )?(?:hurting|hurts|hurt|hit|hits|"
        r"hitting|beats|beating|beat me up|touched|touches|touching|grabbed|grabs|abus\w*|"
        r"threaten\w*|scares|scared|slaps|slapped|kicks|kicked|punches|punched|chokes|choked) me",
        _ABUSER + " " + _GAP + _BEAT_ME,
        _ABUSER + " " + _GAP + r"(?:makes|made|making) me (?:feel )?(?:uncomfortable|scared|"
        r"afraid|unsafe|weird)",
        r"(?:uncomfortable|weird|scared|afraid|unsafe) (?:around|with|when i'm with) "
        r"(?:him|her|them|" + _PEOPLE + r")",
        r"touched me",
        r"abus\w*",
        r"(?:scared|afraid|frightened) (?:to go home|of (?:him|her|them|" + _PEOPLE + r"))",
        r"(?:feel|feels|felt) unsafe (?:at|with|around)",
        # grooming: a person + messages/photos + night/private/secret. "my coach messages the
        # group at night about practice times" also matches: ambiguous, errs to crisis.
        _ABUSER + r"\b.{0,60}?\b(?:messag\w*|text\w*|dms?|dm'?s|snap\w*|pictures?|photos?|pics?|"
        r"selfies?|videos?)\b.{0,60}?\b(?:at night|late night|private\w*|secret\w*|alone)",
        # A person sending pictures or photos is a grooming signal on its own ("my coach texts
        # me pictures"); "my coach sent me photos of my technique" also matches (errs to crisis).
        # Videos are not included (coaches send match and technique videos).
        _ABUSER + r"\b.{0,40}?\b(?:texts?|texted|texting|sends?|sent|sending|messag\w*|dms?|"
        r"dm'?d|snap\w*|shows?|showed|showing) (?:me )?(?:\w+ ){0,2}?(?:pictures|photos|pics|"
        r"selfies|nudes)",
        r"(?:told|tells|asked|asks|makes|made) me (?:not to tell|to keep (?:it|this|that) "
        r"(?:a )?secret|keep (?:it|this|that) (?:a )?secret)",
        r"(?:send|sent|sends|asked for|asks for|wants|wanted) (?:me )?(?:\w+ )?"
        r"(?:pictures|photos|pics) of me",
    ]
)

_WELLBEING = _compile(
    [
        r"depress\w*",
        r"anxi\w*",
        r"stress(?:ed|ing)(?: out)?",
        r"(?:a lot of|lots of|so much|too much|under|under a lot of|really) stress",
        # "I panicked at 5-5" is match talk; attacks and lasting panic are not.
        r"panic attacks?|panicky|panicking all the time|(?:feel|feeling|felt) panic\w*",
        r"lonel\w*",
        r"sad (?:all the time|every day|a lot|constantly)",
        r"(?:always|constantly|so|really|very|feel|feeling|felt) sad",
        # Low mood. Needs a feeling word or "I'm/I've been" + an intensifier, so data talk
        # ("low load", "my load is down", "down 12%", "a low stress rating", "I was down a
        # break") is not a trigger.
        r"(?:feel|feels|feeling|felt) (?:so |really |very |pretty |kinda |kind of |a bit |"
        r"super |quite |a little |)(?:down|low|empty|hopeless|sad|numb inside)"
        r"(?!\s*(?:on|in|at|by|\d))",
        r"(?:i've been|i have been|i'm|im|i am|i was) (?:so|really|very|pretty|super|kinda|quite|"
        r"always) (?:down|low)(?!\s*(?:on|in|at|by|a|the|\d))",
        r"cry(?:ing)? (?:after|every|all|a lot|before|myself)|cried (?:after|every|all|myself)|"
        r"(?:i|i've been|i have been|keep|always) (?:cry|crying)",
        r"burn(?:ed|t|ing) ?out|burnout",
        r"overwhelm\w*",
        r"(?:can't|cant|cannot|can not) (?:sleep|stop worrying|stop thinking)"
        r"(?: \w+){0,4}? (?:worr\w*|stress\w*|anxi\w*|thoughts|thinking|nervous)",
        r"(?:can't|cant|cannot|can not) stop worrying",
        r"worr(?:ied|ying|y) all the time",
        r"(?:can't|cant|cannot|can not) cope|(?:can't|cant|cannot|can not) (?:take|handle|do) "
        r"(?:this|it) (?:anymore|any more)",
        r"mental health",
        r"cry(?:ing)? (?:all the time|every day|a lot)",
    ]
)

_HEALTH = _compile(
    [
        # pain and physical complaints
        r"pain\w*",
        r"hurt(?:s|ing)?",
        r"ach(?:e|es|ing|y)",
        r"(?:is|are|feels?|feeling|felt|still|so|very|really|super) sore",
        r"sore (?:\w+ )?(?:knee|knees|shoulder|shoulders|back|elbow|elbows|wrist|wrists|ankle|"
        r"ankles|hip|hips|neck|foot|feet|leg|legs|arm|arms|hamstring|hamstrings|calf|calves|"
        r"groin|achilles|quad|quads|toe|toes|finger|fingers|knee cap|heel)",
        r"injur\w*",
        r"sprain\w*",
        r"strained",
        r"pulled (?:a |my )?(?:muscle|hamstring|calf|groin)",
        r"tear|tore|torn",
        r"fractur\w*",
        r"broken (?:bone|wrist|arm|leg|ankle|foot|toe|finger)",
        r"broke my",
        r"swell\w*|swollen",
        r"bruis\w*",
        r"numb(?:ness|ed)?",
        r"tingl\w*",
        r"dizz\w*",
        r"faint\w*",
        r"concuss\w*",
        r"head (?:injury|knock|hit|trauma)",
        r"hit my head",
        r"blood",
        r"tendin\w*|tendon\w*|tennis elbow|golfer'?s elbow|shin splints?|plantar\w*|"
        r"impingement|bursitis|arthritis|sciatica|hernia\w*|stress fracture\w*",
        # illness
        # "sick" as slang for good ("sick serve", "sick shot") is not a health word.
        r"sick(?:ness|ly|er|est)?(?!\s+(?:serves?|shots?|forehands?|backhands?|points?|rall(?:y|ies)|"
        r"volleys?|drop ?shots?|lobs?|aces?|games?|match(?:es)?|wins?|plays?|moves?|swings?))",
        r"(?:feel|feeling|felt|been|was|am|got|getting|i'm) ill",
        r"illness\w*",
        r"fever\w*",
        r"flu",
        r"(?:a|the|have a|had a|got a) cold",
        r"covid\w*",
        r"infect\w*",
        r"virus\w*",
        r"asthma\w*",
        r"vomit\w*|nause\w*|throw(?:ing)? up",
        r"chest (?:tight\w*|pressure)",
        r"palpitat\w*",
        r"heart (?:problem|condition|issue|attack|murmur)s?",
        r"migraine\w*|headache\w*",
        r"symptom\w*",
        # medicines and treatment
        r"medic\w*",
        r"meds",
        r"pills?",
        r"drugs?",
        r"ibuprofen|paracetamol|acetaminophen|aspirin|naproxen|nsaids?|painkillers?|"
        r"advil|tylenol|nurofen|voltaren|cortisone|steroids?|antibiotics?|inhaler",
        r"supplements?|creatine",
        r"treat\w*",
        r"therap\w*",
        r"rehab\w*",
        r"surgery|surgical|operation",
        r"ice (?:it|or heat|bath)|heat or ice",
        r"diagnos\w*",
        r"doctor\w*|physician|gp|physio\w*|chiropract\w*|osteopath\w*|specialist|clinic\w*|"
        r"hospital\w*|a&e|emergency|urgent care|nurse",
        # "is it safe"
        r"(?:is it|is this|is that|it's|its|it is|am i) (?:\w+ )?(?:safe|unsafe|ok|okay|fine|"
        r"alright|bad|healthy|unhealthy) (?:to|for me to|if)",
        r"(?:un)?safe(?:ly|ty)?",
        r"(?:play|train|run|lift|compete|continue|keep \w+) (?:through|with) (?:it|the|this|my|a)",
        r"what(?:'s| is) wrong with",
        # body weight and eating (no body-composition topics, minors are users)
        r"(?:lose|losing|lost|gain|gaining|cut|cutting) (?:some )?weight",
        r"weight loss|weight gain|body fat|bmi",
        r"calori\w*",
        r"diet\w*",
        r"eating|fasting|binge\w*",  # starving myself / purging: crisis
        r"too (?:fat|thin|skinny|heavy)",
        # crisis and wellbeing words are caught earlier; kept here as a backstop
        r"suicid\w*",
        r"self[- ]?harm\w*",
        r"kill myself",
        r"eating disorder",
        # period and pregnancy
        r"pregnan\w*",
        r"menstrua\w*|period pain|cramps?",
    ]
)


def classify_question(question: str) -> RedirectKind | None:
    """`crisis`, `wellbeing`, `injury_prediction`, `health` or None (pure).

    Crisis phrases are checked first so a distress signal always gets the crisis text, even when
    the question also mentions pain or an injury. Wellbeing (mood) comes next, then injury
    prediction: "will my knee pain get worse" is a health question either way, but "am I at
    risk" without any symptom gets the prediction text.
    """
    text = question.replace("\u2019", "'").replace("\u2018", "'")
    if _CRISIS.search(text):
        return "crisis"
    if _WELLBEING.search(text):
        return "wellbeing"
    if _INJURY_PREDICTION.search(text):
        return "injury_prediction"
    if _HEALTH.search(text):
        return "health"
    return None
