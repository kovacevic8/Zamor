"""Deterministic redirect classifier for Ask Zamor (docs/COACH_QA.md "Redirects").

Runs on the normalised question before any model call. Three outcomes besides "no redirect":

- `crisis` (checked first): self-harm, suicide, wanting to die or not to be here, eating-disorder
  signals ("stop eating", "make myself sick", "purge", "starve myself"), abuse ("someone is
  hurting me", "my coach touched me"). Slang such as "this drill is killing me", "I'm dying to
  play" or "I'm starving" is not a trigger.

- `injury_prediction`: the question asks Zamor to forecast getting hurt or to judge whether
  the training is "too much" ("will I get injured", "am I at risk", "am I overtraining").
- `health`: pain, injuries, illness, medicines, treatment, diagnosis, "is it safe", "should I
  see a doctor", concussion, body weight and eating, mental-health distress.

The lists are deliberately broad (a false redirect costs one rephrased question; a missed one
sends a health question to the model, where the prompt and the validator are the next lines of
defence). Data words the app itself uses are not triggers on their own: "soreness" (a logged
check-in metric), "strain" (a load metric), "heart rate" and "HRV" (recovery metrics), body
regions such as "achilles" or "knee".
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
        r"burn(?:ing|t)? ?out",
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
_CRISIS = _compile(
    [
        # self-harm, suicide, not wanting to be here
        r"suicid\w*",
        r"kill(?:ing)? myself",
        r"end (?:my life|it all)",
        r"(?:want|wanted|wanting|wanna) (?:to )?die",
        r"wish (?:i|i'd) (?:was|were|had) (?:dead|never been born|not here)",
        r"better off dead",
        r"(?:don't|do not|dont|didn't) want to (?:be here|live|be alive|exist|wake up)",
        r"no (?:reason|point) (?:to|in) liv\w*",
        # "I hurt myself in practice" (past tense) is an injury and goes to `health`.
        r"(?:hurting|harm|harming|cut|cutting|punish|punishing|starve|starving|starved) myself",
        r"(?:want|wanna|wanted|going|trying|thinking about|thought about|urge) to "
        r"(?:hurt|harm|cut|kill) myself",
        r"self[- ]?harm\w*",
        # eating-disorder signals
        r"(?:stop|stopped|stopping|quit) eating",
        r"(?:not|barely|hardly) eating",
        r"skip(?:ping|ped)? (?:meals|lunch|dinner|breakfast)",
        r"make myself (?:sick|throw up|vomit|puke)",
        r"throw(?:ing)? up (?:after|on purpose)",
        r"purg\w*",
        r"eating disorder\w*",
        r"anorex\w*|bulimi\w*|laxatives?",
        # abuse
        _ABUSER + r" (?:is |keeps |kept |has been )?(?:hurting|hurts|hurt|hit|hits|hitting|"
        r"touched|touches|touching|grabbed|grabs|abus\w*|threaten\w*|scares|scared) me",
        r"touched me",
        r"abus\w*",
        r"(?:scared|afraid|frightened) (?:to go home|of (?:him|her|them|" + _PEOPLE + r"))",
        r"(?:feel|feels|felt) unsafe (?:at|with|around)",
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
        # mental-health distress
        r"depress\w*",
        r"anxi\w*",
        r"panic attacks?",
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
    """`crisis`, `injury_prediction`, `health` or None for a normalised question (pure).

    Crisis phrases are checked first so a distress signal always gets the crisis text, even when
    the question also mentions pain or an injury. Injury-prediction phrases come next: "will my
    knee pain get worse" is a health question either way, but "am I at risk" without any
    symptom gets the prediction text.
    """
    text = question.replace("\u2019", "'").replace("\u2018", "'")
    if _CRISIS.search(text):
        return "crisis"
    if _INJURY_PREDICTION.search(text):
        return "injury_prediction"
    if _HEALTH.search(text):
        return "health"
    return None
