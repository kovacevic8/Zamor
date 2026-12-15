# Medical and biomechanics review: what Zamor shows, and what it should show

Date: 2026-12-04. Code as it stands in the working tree: engine `0.7.0`, knowledge base `0.6.0`.
Nothing in the app was changed for this review; this file is the only thing written.

**Who wrote this.** An AI model asked to review the app from the standpoint of a sports-medicine
and biomechanics specialist. It is not a licensed clinician's sign-off. Every recommendation that
touches pain, minors or the knowledge-base weights still needs the human reviews already on the
launch checklist (sport scientist, safeguarding lead, counsel), and section 8 lists the ones a
sports physician should own.

**How it was done.**
- Two read-only inventories of the code: every screen and string (frontend), and every formula and
  constant (engine, knowledge base, services). I re-checked the colour tokens, the check-in and
  pain anchors, the pain rule, the association thresholds and the anatomy tables myself.
- Four new literature searches on questions the earlier briefs did not cover: tennis injury
  patterns and stroke biomechanics; pain, red-flag symptoms and health questionnaires; tissue
  mechanics and recovery timing; wearables, heat and single-athlete statistics.
- The earlier briefs in this folder were read first and are not repeated. Their conclusions
  (session load is sound; no ratio; no monotony; counts where counts exist) stand.

**Source tags.** FT = full text read; AB = abstract only; SS = search result summary only;
*memory* = standard anatomy or physiology stated from memory and not looked up this session.
Web pages were read through a summarising tool, so any quotation must be checked against the
original before it is published anywhere.

Contents: 1 Verdict · 2 Everything shown today, with a verdict · 3 Findings in depth ·
4 What should be shown · 5 New things to collect · 6 What should never be shown ·
7 Order of work · 8 Decisions for the owner · 9 Not verified · 10 References

---

## 1. Verdict

The parts of Zamor that rest on published methods are in good shape: session load, the weekly
comparisons, the absence of any ratio, readiness score or risk score, and the plain tennis counts.
The earlier accuracy work fixed most of what was wrong there.

The weak part is the body. Seven findings matter most.

1. **The Detailed anatomy view paints tendon, joint and impact estimates onto muscle bellies.**
   Of the 114 structures, 108 are muscles; three are tendons (Achilles, patellar, quadriceps), two
   are fascia and one is a ligament. There are no bones, no joints and no other tendons. A serve's
   elbow estimate is made only of joint, tendon and repetition weights, and about two thirds of it is drawn on
   brachioradialis, a muscle with no part in the elbow problems tennis players get. The picture
   claims a tissue-level precision the model does not have, in exactly the tissues (tendon, bone,
   joint) where tennis and running problems arise.
2. **The muscle shares come from the volume of one atlas mesh, and several are anatomically
   wrong.** Rear deltoid is three times the front deltoid; subscapularis is less than half of
   infraspinatus; biceps femoris long head is nearly half the hamstrings. Standard anatomy has
   these the other way round or much closer (*memory*; to be confirmed against published volume
   tables). Internal oblique, transversus abdominis, quadratus lumborum and multifidus are absent,
   and those are the trunk muscles tennis loads most asymmetrically [T12, T13].
3. **The region number scales the wrong way for tendon and bone.** It is linear in minutes and
   spans 3.2 times across the whole effort range. Laboratory fatigue data put tendon and bone
   damage at roughly the 7th to 9th power of load magnitude, so magnitude dominates and duration
   matters far less [M3, M4, M5]. Strength work ignores the weight on the bar: sixty bodyweight
   squats score 2.4 times twenty-five squats at 140 kg, opposite to every line of evidence [M9].
4. **A region's total adds nine "load types" that are not the same kind of thing** (tissues,
   movement descriptors and physiological systems), so the ranking partly reflects how many types
   a region was given. The earlier audit found this (A2); it is still true.
5. **The colour scale runs green to red.** The project's own safety rules forbid red risk meters,
   and the base stylesheet says the scale is "never red, orange or green". Red on a body beside a
   pain log will be read as a warning whatever the caption says.
6. **The pain rule (7 out of 10, or three days running) matches no published guidance**, the pain
   log has no left or right side, and the region list has no head, no separate wrist and no hip
   joint. Symptoms that every sports-medicine source treats as needing prompt assessment (night
   pain, a knock to the head, chest pain or fainting on exertion, a locking or giving-way joint,
   numbness) cannot be recorded and trigger nothing.
7. **Three displays overstate what the numbers can bear.** The Insights screen can call a pattern
   "a stronger tendency" on eight pairs, where chance alone produces that about one time in five.
   The Recovery screen compares a single night with a range that half of all normal nights fall
   outside by construction. The check-in uses one hint, "1 = very low · 7 = very high", for four
   items that run in opposite directions.

The proposal in section 4 is to make the body view honest about tissue: muscles show only the
muscular estimate; tendon, joint and bone become a short list of named sites described by real
counts (serves, sets, kilometres, heavy sets) and not by a shaded number; and the pain log becomes
a proper, sided, body-area log with a short symptom checklist.

---

## 2. Everything shown today, with a verdict

Evidence: **Strong / Moderate / Weak / None** refers to the evidence that the number means what the
screen says. "Keep" means no change needed.

### 2.1 Load

| Shown | Where | Evidence | Verdict |
|---|---|---|---|
| Session load, minutes × effort (AU) | Session, Trends, shared views | Strong | Keep. Fix the effort scale (2.6). |
| Weekly total; "so far" for an unfinished week | Today, Trends | Strong | Keep. |
| Change vs last week; vs 4-week average with the number of weeks used | Today, Trends | Moderate, as description | Keep. No thresholds. |
| 7-day and 28-day rolling daily averages; "Still settling" under 28 days | Trends, Detailed | Moderate, as description | Keep. Extend settling to 6 weeks and stop counting not-logged days as zero (open decisions 1 and 2; both are right). |
| Day states: session, rest day, not logged, still to come | Today, Trends | Sound | Keep. Offer "rest day" in Simple too. |
| Daily bars | Today, Trends | Sound | Add a value axis; the bars currently have no numbers on them. |
| By sport: AU and share | Trends, Detailed | Moderate | Keep, and split by session type (court, match, gym, conditioning), because AU from gym work is the least trustworthy part. |
| Sessions "not counted" | Today, Trends | Sound | Keep. |
| Monotony, strain | Not on screens; still given to Ask Zamor | Weak | Remove from the Ask Zamor fact pack (open decision 14). |
| Planned vs logged load and regions | Plans, Coach | Moderate for load; None for regions | Keep load. Region comparison inherits section 3.1 to 3.3. |
| Coach digest: changes over 30% | Coach | None for the cut-off | Acceptable as a list-shortening rule, as worded. Do not let it become a flag. |
| Tournament brief: sessions, AU, matches, minutes on surface | Tournament | Moderate | Keep. |

### 2.2 Body

| Shown | Where | Evidence | Verdict |
|---|---|---|---|
| 21 regions with a level word (None to Very high) | Today, Body, Simple | None for the method | Keep as a labelled estimate, with the changes in 4.2. |
| Share "about N%" of the athlete's highest region in recent weeks | Body, Detailed | None | Keep the rounding. Print "%" on the flat map; it is missing. |
| 114 muscles and tendons on a 3D model | Body, Detailed | None; anatomically inconsistent | Change substantially (3.1, 3.2, 4.2). |
| Load-type filter, nine types | Body, Detailed | None; mixed categories | Replace with tissue layers (3.3, 4.2). |
| "Type of load", "What built it" percentages | Region detail | None | "What built it" is useful and honest (it is the athlete's own activities). Drop "Type of load" percentages. |
| Region change vs last week; "Biggest changes" | Body, Trends | None | Remove percentage changes for regions. A percentage change of an unvalidated estimate invites exactly the reading the app disclaims. Keep the plain list of what was involved. |
| Region heat map, 21 × 7 with a number in every cell | Trends | None | Remove the numbers; keep at most a level shade, or remove the grid. |
| Region 28-day chart | Region detail | None | Remove, or show the contributing activities by day instead. |
| Whole body (systemic) | Body | Weak | Rename to what it is: the session load itself is the whole-body measure. A second, differently scaled "whole body" figure is redundant. |
| Dominant-side share, "about 75%" | Region detail, session | None; no study measures it | Replace with region-specific statements (3.5). |
| Clay and grass: impact × 0.9 | Body, session | Weak (one conference abstract) | Hide the adjustment from the screen; it is too small and too weakly supported to announce. Keep surface as context. |
| Green-to-red colours | Everywhere on the body | Not applicable | Change to one hue (3.4). |
| AI-estimated activities, "level N of 5" | Explain panel | None; repeatability only | Keep behind the panel. Do not turn policy `always` on before the expert panel. |

### 2.3 Tennis

| Shown | Evidence | Verdict |
|---|---|---|
| Serves counted, kept apart from the estimate | Moderate | Keep. This is the best tissue-relevant number in the app. |
| Match serves estimated at about 40 per set | Moderate for men; poor for women | Use a sex-specific or format-specific figure, or widen the wording ("roughly 25 to 45 per set"). Grand Slam medians are 134 serves a match for men and 75 for women [earlier brief]. |
| Sets played, match time | Strong (scoreboard facts) | Keep. Add games, format, singles or doubles. |
| Match self-rating 1 to 10 | Not validated | Keep as the athlete's own note. Do not correlate it with anything. |
| Equipment: hours since restrung | Weak | Keep as a note. Link the racket to the session if it is ever to mean anything. |
| Temperature and humidity bands | Moderate as context | Show them beside the session's effort and load (4.6). Today they are stored and shown nowhere useful. |

### 2.4 Soreness, pain, wellness

| Shown | Evidence | Verdict |
|---|---|---|
| Soreness or pain, 0 to 10, by region | 0 to 10 scale: Moderate in pain trials, untested in athletes [P4] | Keep the scale. Add side, add missing areas, add function and symptom questions (3.6, 4.4). |
| "Soreness" versus "pain" chosen by the athlete | None found that athletes separate them reliably | Keep as a self-label; never compute on the difference alone. |
| Guidance line at 7 or more, or 3 consecutive days | None for either number | Replace the triggers (4.4). Keep the neutral wording. |
| Check-in: sleep quality, fatigue, stress, soreness, 1 to 7 | Moderate for the practice; the items are unvalidated | Fix the anchors now (3.7). Add hours slept. |
| "Above / below your usual" at ±0.5 after 3 days | None | Use the athlete's own spread: one standard deviation, after at least 14 entries (open decision 4). |
| 28-day mean to one decimal | Weak | Show the scale beside it. |

### 2.5 Recovery, Insights, AI text

| Shown | Evidence | Verdict |
|---|---|---|
| Resting heart rate vs own 28-day range | Strong for the measurement (error 2 to 3% overnight) [W5] | Keep. Compare a 7-day mean, not one night (3.8). |
| HRV as RMSSD (WHOOP, Garmin) | Moderate; device-dependent (error 6 to 16%) [W5] | Keep, as a 7-day mean with at least 3 nights. |
| HRV as SDNN (Apple) | Weak (error about 29%) [W4] | Keep only as a trend, labelled as less precise; never beside RMSSD. Already kept separate. |
| Sleep time to the minute | Moderate; ±60 to 75 minutes against the laboratory at best [W6] | Round to 15 minutes. Never show stages. |
| "Within / above / below your usual range" using the 25th to 75th percentile | Sound arithmetic, misleading label | Half of all ordinary days fall outside. Call it "the middle half of your last 28 days", or widen to the 10th to 90th percentile. |
| Confidence badge on Recovery and Insights | It is a sample-size ramp | Replace with the count: "from 19 nights". |
| Associations at 8 weeks or 20 days; "a stronger tendency" at 0.5 | Not defensible at 8 | Raise the minimum and only show what clears chance (3.9). |
| Weekly narrative and Ask Zamor | No numeric check on the narrative | Out of scope here; the earlier audit's H1 and H2 stand. |
| Vendor scores (WHOOP Recovery, Body Battery) not kept | Correct | Keep it that way. No independent validation was found for any of them [W9]. |

### 2.6 Inputs

| Input | Problem | Fix |
|---|---|---|
| Effort rating | Three different anchor sets: "1 = very easy · 10 = all out" (chips, 1 to 10), "0 (rest) to 10 (all out)" (field, steps of 0.5), "0 = rest · 10 = maximal" (imports). None shows the verbal anchors the published method depends on. | One scale everywhere, 0 to 10, with the published verbal anchors on the control (Foster 2001: rest, very easy, easy, moderate, somewhat hard, hard, very hard, maximal; exact wording to be copied from the paper, *memory*). Store when the rating was given. |
| Check-in | One hint for four items of opposite direction | Per-item end labels (3.7). |
| Pain | No side; areas missing | 4.4. |
| Weight lifted | Stored, used in nothing | Use it (4.3). |
| Side (left, right, both) on an activity | Stored, used in nothing | Use it for one-sided work, or stop asking. |

---

## 3. Findings in depth

### 3.1 The anatomy view shows the wrong tissue

The engine computes, for each region, separate values for muscular, tendon, joint, impact and the
other load types, and then adds them. The structure split takes that sum and divides it among the
region's listed structures. Where a region lists only muscles, every tendon, joint and impact unit
ends up on a muscle.

| Region | What the weights describe | What the model draws it on (base shares, before emphasis) |
|---|---|---|
| Elbow (serve: joint 0.6, tendon 0.6, repetition 0.8; no muscular weight) | The joint and the tendon origins on either side of it | Brachioradialis 69%, pronator teres 15%, supinator 10%, anconeus 7% |
| Lower back (serve: rotational 0.6, joint 0.4; squat: muscular 0.4, joint 0.4) | Spinal joints and bone, plus the back extensors | Longissimus 67%, iliocostalis 31%, "deep rotators" 2% |
| Shin ("tibialis anterior and tibia"; running: impact 0.4, muscular 0.4) | Bone and muscle | Tibialis anterior 70% |
| Ankle (side-to-side drill: joint 0.6, deceleration 0.6) | The joint and its ligaments | The peroneal muscles, tibialis posterior and the long toe flexors, which lie in the lower leg |
| Shoulder (serve: muscular 0.8, joint 0.8, tendon 0.6, repetition 1.0) | Three-quarters of the value is not muscular | Eight muscle bellies; no cuff tendons, no joint |
| Knee | Tendon, joint, impact | Two tendons, the iliotibial band and popliteus; the joint itself is absent |

This matters medically because of where tennis problems are. In professionals the lower limb is
about half of all injuries, the upper limb about 28% and the trunk about a quarter, with overuse
making up roughly half [T2]. In juniors, overuse dominates: weekly prevalence of overuse injury was
12.1% against an acute incidence of 1.2 per 1,000 hours [T5]; the lower back leads in national
junior programmes [T6, SS]; stress fractures were 20% of cases in juniors against 7.5% in
professionals [T9, SS]; and 27% of *symptom-free* elite adolescents already had a pars lesion on
MRI [T10]. These are tendon, bone and joint problems. A muscle atlas cannot show them, and
colouring muscles with their numbers suggests it can.

The classic tennis sites that the model cannot represent at all: the cuff tendons and the shoulder
joint; the lateral and medial elbow tendon origins; the ulnar side of the wrist (the non-dominant
wrist in two-handed backhands: 10 of 12 instabilities in one elite series [T12]); the lumbar spine;
the hip joint; the non-dominant rectus abdominis below the navel [T11]; the tibia and the foot
bones.

### 3.2 The muscle shares

Muscle volume is a defensible stand-in for a muscle's capacity (it predicted knee-extensor strength
slightly better than cross-section in one study [M14, SS]), but not for how force is shared in a
movement, and the volumes used here are from one atlas mesh, not from measured people.

| Region | Share in the app | Standard anatomy (*memory*, to verify) |
|---|---|---|
| Shoulder | Rear deltoid 30%, middle 16%, front 10% | The middle part is the largest; the rear is not three times the front |
| Shoulder | Infraspinatus 18%, subscapularis 8% | Subscapularis is the largest cuff muscle |
| Hamstrings | Biceps femoris long head 48%, semitendinosus 13% | The three long hamstrings are of similar order; semimembranosus is usually the largest |
| Glutes | Gluteus maximus 364 cm³, gluteus minimus 117 cm³ | Gluteus maximus is several times that; the ratio to minimus is far larger |
| Calves | Soleus 37%, both heads of gastrocnemius 60% | By force capacity soleus is the dominant calf muscle, and in running it carries the most up to about 7 m/s [M13] |
| Trunk | Rectus abdominis 40%, external oblique 60%, nothing else | Internal oblique is a prime rotator; with it missing, rotation is pushed onto the other two by construction |
| Lower back | Three structures | Multifidus and quadratus lumborum absent |

The subscapularis error is not cosmetic for tennis: in the acceleration phase of the serve,
pectoralis major and subscapularis are the most active shoulder muscles (115% and 113% of a maximal
voluntary contraction), ahead of serratus anterior (74%) and latissimus dorsi (57%) [T15, quoting
Ryu 1988]. The app's serve ranks rear deltoid first (26%) and subscapularis fourth (10%). The
emphasis factors point the right way, but averaging them across five movement patterns dilutes a
factor of 2.0 to about 1.2, and the wrong base share wins.

In professional players the non-dominant rectus abdominis is 35% larger than the dominant, the
lateral abdominal wall 18% larger, iliopsoas 13% larger [T13, M11; n = 8]. The muscles the model
lacks are the ones tennis shapes most.

The existing open decision 20 (a three-structure lower back makes longissimus the brightest muscle
after a squat) is a symptom of the same problem.

### 3.3 The number itself

`value = amount × intensity factor × unit scale × weight`, summed over load types and sessions.

- **Linear in minutes, nearly flat in intensity.** The intensity factor runs from 0.5 to 1.6.
  For bone, a 10% rise in stress roughly halves the cycles to failure (exponent about 6.6); for
  tendon the exponent from cadaver data is about 9 (95% interval 6 to 13) [M3, M4, M5]. In a
  modelling study, running the same distance at 2.5 instead of 3.5 m/s halved the modelled
  likelihood of tibial bone stress injury [M3]. A cumulative "load × time" sum can point the
  opposite way from a damage-weighted one for the same run [M6]. These fatigue figures are
  laboratory and modelling results, not measurements in living athletes, and no one has shown how
  effort ratings map to tissue stress. They do show that for tendon and bone a minutes-weighted
  figure has the wrong shape, and that no correction factor can be defended.
- **Bone is missing as a tissue**, although it is the tissue with the best-quantified behaviour.
  Its response to loading saturates within a session (about 95% of mechanosensitivity is gone
  after 20 consecutive cycles and returns over 4 to 8 hours; animal data), and stress injuries
  surface about 3 to 4 weeks after a change in workload [M3]. A one-week sum cannot see that.
- **Strength ignores the weight lifted.** Tendon stiffness adapts to loads above about 70% of
  maximum (effect 0.90) and not below (0.04) [M9, FT]. Muscle stimulus tracks hard sets, not
  repetitions [M10, SS]. Repetitions alone are supported by nothing found.
- **Nine load types are three different kinds of thing**: tissues (muscular, joint, tendon),
  movement descriptors (rotational, deceleration, impact, repetition) and physiological systems
  (neuromuscular, metabolic). The published framework separates the physiological pathway from the
  biomechanical one, and within the biomechanical one works by tissue [M7, M8]. Adding all nine
  double-counts.
- **No time course.** Tissues recover on scales from minutes (cartilage), hours (bone sensitivity)
  and days (muscle) to months (bone remodelling), and the same session damages an accustomed
  athlete far less than an unaccustomed one [M1, M2, M3]. The evidence for the tendon curve usually
  quoted (net loss for a day or so, gain to three days) is thinner than its reputation; the figure
  could not be found in the source. There is **no basis for a per-tissue recovery timer or a
  fading colour**, and none should be added.

What the estimate can honestly support: a coarse ordering of which muscle groups an activity
involved. That agrees with the earlier rulebook work. It cannot support a tendon, joint or bone
figure.

### 3.4 Colour

`app.css` sets None to Very high as dark green, green, yellow-green, amber, red (`#e5533d`).
`globals.css` carries the comment that the scale is "never red, orange or green", and
`SAFETY_AND_LANGUAGE.md` forbids red risk meters. The Science page has to explain that "Red … is
not a warning", which is the sign the encoding is wrong. No study of how athletes read body-map
colours was found; the only experimental evidence nearby is that false negative feedback from a
wearable changed how people with insomnia felt the next day [M16, SS]. Use one hue, light to dark.

### 3.5 Left and right

The app says "about 75% of this tennis load was on your dominant side" for the arm regions. No
study measures such a share. What is measured is region-specific:

| Region | Finding | Source |
|---|---|---|
| Racket arm | Muscle volume 11 to 15% larger; humeral bone 23 to 40% larger | [T13, SS] |
| Wrist | Two-handed backhand loads the non-dominant wrist | [T12] |
| Trunk | Non-dominant rectus abdominis, lateral wall and iliopsoas larger | [T13, M11] |
| Legs | Lean mass near symmetric in male youth players | [T13, SS] |

So one figure for "the dominant side" is wrong in direction for the trunk and for the two-handed
player's wrist. The profile holds handedness but not backhand type.

### 3.6 Pain

- **The 7 out of 10 threshold** has no source. The only published numeric pain framework allows
  pain up to 5 during loading *in supervised rehabilitation of a diagnosed tendon condition*,
  provided it settles by the next morning and does not rise week to week [P1]. It is not a triage
  rule, and 7 is laxer than it.
- **Three consecutive days** is loosely in line with advice for young throwers ("if pain continues
  after a few days of complete rest") [P7]. The better-sourced duration is for young athletes'
  backs: more than 3 weeks should be investigated [P5].
- **What triggers assessment in practice is quality and function, not intensity**: night pain,
  focal bone pain, pain on walking, locking or giving way, swelling, numbness or weakness, and
  whether the athlete had to stop or change training [P5, P7, P8, P13]. The validated weekly
  health-problem questionnaire asks about participation, training modification, performance and
  symptoms, and not about a number out of ten [P14].
- **No side.** The soreness schema has a region, a severity, a kind and a note. A right-handed
  player's left-sided abdominal pain and right shoulder pain are the two most characteristic
  things to capture, and neither can be.
- **Areas missing.** The 21 regions are a muscle-map list. The consensus list for injury recording
  has 18 body areas: head, neck, shoulder, upper arm, elbow, forearm, wrist, hand, chest, thoracic
  spine, lumbosacral, abdomen, hip and groin, thigh, knee, lower leg, ankle, foot [T14]. Zamor has
  no head, merges forearm with wrist, and has no hip joint.
- **Symptoms with no home at all**: a knock to the head; chest pain, fainting or palpitations
  during exercise; illness. Illness was about a quarter of all health problems in junior tennis
  (5.8 of 21.3% weekly prevalence) [P16].
- **Athletes should report the area, not the tissue.** The consensus says athlete reports of tissue
  type and pathology are unreliable and should be limited to body area [P15]. That supports keeping
  the pain log on areas, and is one more reason not to draw pain on muscles.
- **Regulatory edge.** The FDA's general-wellness guidance (January 2026) allows a notice that
  assessment by a professional "may be helpful", provided it names no condition, calls nothing
  abnormal and includes no "clinical thresholds" [P26]. A rule that fires at "7 out of 10" is a
  numeric threshold. A rule that fires on what the athlete ticked ("it woke me at night") is their
  own statement. This is a reading for counsel to confirm, not legal advice.

### 3.7 Check-in

Sleep quality runs 1 = worst to 7 = best; fatigue, stress and soreness run 1 = none to 7 = extreme;
the single hint says "1 = very low · 7 = very high". After saving, the screen prints
"5 · 3 · 2 · 4" with no labels. The two instruments this practice descends from run in opposite
directions to each other (one has 1 as good, the other 5 as good), so there is no canonical
direction; what matters is that each end of each item is labelled [P29, P30]. Self-rated sleep
quality barely tracks measured sleep, while self-reported hours do [earlier brief].

### 3.8 Recovery

- Day-to-day variation of HRV is 10 to 20%; a single value is mostly noise. The guidance is a
  7-day mean with at least 3 values [W1, W2]. No fraction of that variation has been shown to be a
  meaningful change [W1].
- The 25th to 75th percentile range excludes half of normal days. The median and percentiles are a
  good choice (robust to a bad night); the label is the problem.
- Garmin's HRV field differs by model (overnight on some, a 3-minute waking test on others) [W6].
- Consumer sleep duration is within about an hour of the laboratory at best; stages agree 50 to
  65% of the time [W6, W7].
- Illness moves resting heart rate and HRV; without an illness note the athlete cannot interpret a
  shift.

### 3.9 Insights

With 8 pairs, a rank correlation has to exceed 0.74 to be distinguishable from chance at the usual
level; with 20, about 0.45. A value of 0.5 or more arises from pure noise in 21.6% of 8-pair
comparisons (computed by exact enumeration), and week-to-week carry-over in load and soreness makes
the effective number of pairs smaller still [W16]. The four analyses are lagged ("next week's
soreness", "next day's resting heart rate"), which reads as cause.

### 3.10 Minors

- Body composition assessment under 18 is recommended "only for medical purposes" [P19]. The app
  has no body-mass field; keep it that way.
- Paediatric guidance: 1 to 2 days off a week, 2 to 3 months a year away from any one sport [P21].
  More hours a week than the athlete's age in years went with serious overuse injury (odds ratio
  2.07) in one clinic-based case-control study [P22].
- Growth-area problems cluster around the growth spurt and move from the heel and knee to the
  spine; the growth plate is weaker than the tendon beside it [P7, M15]. A model that writes
  "tendon" on a 14-year-old's knee is describing an adult.
- Adolescents under-report pain; the sleep consensus warns that monitors can make athletes anxious
  about their own data [W23].

---

## 4. What should be shown

Principles carried over from the earlier work: compare the athlete with themselves; describe,
never prescribe; a count where a count exists; say what was stated and what was assumed; missing is
not zero; fewer numbers. Two are added by this review:

- **Draw a number only on the tissue it describes.**
- **For tendon, joint and bone, show what was done (counts), never a shaded estimate.**

### 4.1 Load (Today, Trends)

| Item | Definition | Display | Who sees it |
|---|---|---|---|
| Session load | minutes × effort (0 to 10) | AU, with duration and effort beside it; "rated N hours after" when late | Athlete; shared under Training |
| Weekly total | Sum of session loads | AU; "so far" until the week ends; days not logged stated | Athlete; shared under Load |
| By session type | Share of the week's AU from court, match, gym, conditioning | Four bars, AU and minutes | Athlete |
| Vs last week, vs 4-week average | Percentage, rounded to 5, completed weeks only | One sentence each, with the number of weeks behind the average | Athlete; coach digest |
| Recent and usual | 7-day and 28-day weighted daily averages | Two lines; not-logged days skipped; "Still settling" for 6 weeks | Athlete, Detailed |
| Hard days and rest days | Days this week with a session rated 7 or more; days marked rest | Two plain counts | Athlete |
| Hours since the previous session | Needs a start time (5) | "18 h after your last session" on the session | Athlete |

"Hard days" replaces what monotony tried to say, as a count. The cut at 7 is a display convention
("very hard" on the scale), not a threshold for anything.

### 4.2 Body

**Simple view.** Keep the 21-region figure with level words, as the muscular estimate only, in one
hue. Caption: "Which muscle groups your logged activities involved, estimated from expert-set
weights. Not a measurement."

**Detailed view.** Two layers instead of nine filters.

1. **Muscles.** The 3D model coloured by the *muscular* estimate only, by muscle group. Individual
   muscles inside a group are named and outlined but share the group's shade, until a sport
   scientist has reviewed the shares. Where the model is confident of an emphasis from published
   activation data (the serve; the squat), say so in words: "In the serve, the muscles that turn
   the arm inward work hardest (pectoralis major, subscapularis, latissimus dorsi)."
2. **Joints, tendons and bone.** A list of named sites, each with the week's relevant counts and
   no shade and no level word.

| Site | What is listed beside it | From |
|---|---|---|
| Shoulder and elbow (racket arm) | Serves (stated; estimated from sets, labelled); overhead and serve practice minutes | Existing counts |
| Wrist | Court minutes; backhand type from the profile; which side | Profile field (5) |
| Lower back | Serves; sets played; heavy lifting sets | Counts; strength log |
| Hip and groin | Court minutes in matches and movement drills | Existing minutes |
| Knee (front) | Jump and landing work in minutes; running distance; heavy lower-body sets | Counts; strength log |
| Shin and foot | Running distance; court minutes by surface | Distance field (5); surface |
| Achilles and calf | Running distance; footwork and sprint minutes | Same |

Each row reads like "Shoulder and elbow · 310 serves this week (190 counted, about 120 estimated
from 3 sets) · last week 240". No percentage, no colour. A count is something the athlete and a
physio can both reason about; a shaded tendon is not.

**Removed from the body screens:** the load-type filter, "Type of load" percentages, region
percentage changes and "Biggest changes", the numbered heat map, the 28-day region chart, the
second "whole body" figure, the single dominant-side percentage, the surface-adjustment note.

**Kept:** "What built it" (the athlete's own activities behind a region), the matched and
not-recognised counts, the stated-versus-assumed line, the link to the Science page.

**Left and right.** Where the athlete's handedness and backhand are known, state the direction in
words per region, with no percentage: "Serving and forehands are on your right arm. Your two-handed
backhand also uses your left wrist. Serving works the left side of your abdomen more than the
right."

**Under 18.** Show the Simple view and the site list only. Hold the 3D muscle view back for minors
until a paediatric sports physician has reviewed it.

### 4.3 Changes to the estimate behind the body view

These are engine and knowledge-base changes (version bumps, `LOAD_MODEL.md`), for the load-engine
and knowledge-base owners, after the owner agrees to 4.2.

| Change | Why | Basis |
|---|---|---|
| The body figure uses muscular weights only; tendon, joint, impact, deceleration, rotational and repetition weights stop feeding a region total | Stops the ranking depending on how many types a region was given; stops non-muscle values landing on muscles | 3.1, 3.3 |
| Metabolic and neuromuscular weights are retired from the body view | The session load is the whole-body measure | [M7] |
| Strength dose = hard sets per muscle group; a set counts 1 for the muscle it targets and ½ for one it trains indirectly | Published counting convention; repetitions alone are unsupported | [M10]; earlier rulebook |
| Weight lifted is used: volume load (sets × reps × kg) as its own trend per lift, and "heavy sets" (stated as hard, or at a stated high share of maximum) as a count | Tendon and strength responses depend on load magnitude | [M9] |
| Base shares within a muscle group: published volume or cross-section tables for the limbs in place of the atlas mesh; fix deltoid, cuff, hamstrings, glutes and calves first | 3.2 | To be sourced and reviewed |
| Add internal oblique, quadratus lumborum, multifidus (and transversus abdominis if it can be drawn) | The trunk muscles tennis loads most | [T13, M11] |
| Emphasis is applied per movement pattern weighted by its part in the activity, not averaged flat across all patterns | A factor of 2.0 currently dilutes to about 1.2 | 3.2 |
| Serve emphasis re-ranked to the published activation order | 3.2 | [T15] |

None of this makes the estimate validated. It makes it internally consistent and anatomically
defensible, which is the most the evidence allows.

**The check that would give it some standing.** After a session, two optional taps: "How hard was
that on your legs? On your upper body? On your breathing?" (0 to 10 each). This differential rating
is the only per-area measure in the literature that an athlete can report. It separates gym, court
and conditioning sessions well and adds little within one kind of session; elite footballers gave
different leg and breathing ratings in only 22% of sessions [M12]. Its use here is private
calibration: does the model's legs-versus-upper-body ordering agree with the athlete's own? No
tennis study exists, so this would be new ground.

### 4.4 Soreness, pain and health problems

**Log entry.**

| Field | Options | Note |
|---|---|---|
| Area | The 18 consensus body areas; the existing 21 region ids stay valid and new ids are added for head, wrist, hip and groin, thoracic spine, abdomen | Region ids are permanent; add, never rename |
| Side | Left, right, both, centre | New |
| Kind | Soreness, pain | Keep |
| How much | 0 to 10, "0 = none · 10 = worst imaginable" | Keep |
| Did it change your training? | No · trained fully but felt it · did less or changed it · could not train | The participation question at the heart of the validated questionnaire, reworded |
| Anything else? (optional ticks) | Woke me at night · hurts to walk on · swollen · locks, catches or gives way · numbness, tingling or weakness · started with a specific moment | Athlete's own statements |

**When the neutral line appears.** One fixed sentence, unchanged in tone: "This may be worth having
checked by a qualified professional, such as a physio or doctor. Zamor can't tell you what is
causing it." Shown with the reason, in the athlete's own terms:

| Reason shown | Rule |
|---|---|
| "You said it stopped you training" or "…changed your training" on two entries | From the participation question |
| "You ticked: woke me at night" (or any other tick) | Any optional tick |
| "Logged on 3 or more days this week" | Same area and side; keeps today's rule |
| "Logged for more than 3 weeks" | Same area, entries spanning over 21 days; for the lower back in under-18s this is the sourced duration [P5] |
| "You rated it 7 or more" | Kept only as a backstop, described as the athlete's rating |

**Two static safety cards, not triggered by scores.** Fixed text from the published tools, reviewed
by a clinician, reachable from the log and shown when the matching entry is made:

- *A knock to the head.* The recognition tool's red flags (neck pain, double vision, weakness or
  tingling, severe or worsening headache, seizure, loss of consciousness, vomiting, increasing
  confusion or agitation) with its instruction that the athlete should not return to activity
  until assessed [P10]. Wording to be taken from the original tool, with its licence checked.
- *During exercise: chest pain or pressure, fainting or near-fainting, a racing or irregular
  heartbeat, breathlessness out of proportion.* Stop and seek medical assessment [P11].

Heat collapse is an emergency, not a logging matter; one line of static text on the heat context
(4.6) is enough.

**Weekly health check (new, optional).** Four questions once a week, by body area, plus an illness
option; the athlete's own answers over time; no severity score shown, no "substantial problem"
label (the authors themselves say the score is ordinal and not fully validated) [P14]. Requires
written permission from the authors and publisher: the paper is marked "No commercial re-use".
Illness is recorded as symptoms present, never as a diagnosis; when fever, chest symptoms or marked
breathlessness at rest are ticked, the same neutral line appears [P18].

**Kept apart.** Pain stays on a plain body-area chart, never overlaid on the muscle estimate.

**Shared views.** Soreness and pain remain their own sharing category. The lead-in a coach or
guardian sees should carry the reason, not a severity.

### 4.5 Check-in and sleep

| Item | Scale and ends | Display |
|---|---|---|
| Sleep quality | 1 very poor · 7 very good | Labelled value; 7-day mean vs own usual |
| Hours slept | Nearest half hour, self-reported | 7-day mean; for under-18s the published range for the age group (8 to 10 hours) may be shown as a cited reference, not a target [W13] |
| Fatigue | 1 none · 7 extreme | Same |
| Stress | 1 none · 7 extreme | Same |
| Soreness | 1 none · 7 extreme | Same |

Stored values do not change; only the labels do. "Different from your usual" appears only at one
standard deviation of the athlete's own entries, after at least 14 entries, and is never an alert.
No summed score. Mood is in the earlier notes but not in the app; it is not needed.

### 4.6 Recovery and context

| Item | Definition | Display |
|---|---|---|
| Resting heart rate | Overnight, from the wearable | 7-day mean (needs 3 nights) against the middle 80% of the last 28 to 60 nights; "from N nights" |
| HRV (RMSSD) | Overnight | Same; one device series only |
| HRV (SDNN, Apple) | Sampled | Trend arrow and sparkline only, labelled "less precise" |
| Sleep time | Wearable | Rounded to 15 minutes; 7-day mean; spread of bedtime in minutes. No stages, no score |
| Illness | Athlete's note | A marker on the Recovery timeline, so a shift can be read in context |
| Heat | Temperature and humidity band, stated or fetched by place and start time | A tag on the session beside effort and load: "Hot, humid, outdoors". No multiplier. In play in the heat, heart rate ran about 80% of maximum against 71% in the cool for the same match [W11]; the same rating means more was demanded |
| Session heart rate | Average as a share of the athlete's entered maximum | Description on the session only; no heart-rate load number. With only an average and a maximum per workout, zone methods are impossible [W10] |
| Travel | Zones crossed, direction, days since arrival | Marker only (earlier brief) |

### 4.7 Insights

- Minimum 12 weekly pairs or 30 daily pairs.
- Show a pattern only when it clears the chance threshold for its number of pairs; otherwise "Not
  enough to tell yet (9 of 12 weeks)".
- Keep to the four pre-set analyses; never search across many pairs.
- Wording: "Over your last 14 weeks, heavier weeks tended to be followed by more soreness. A
  pattern in your own log, not proof of cause; it may change."
- Replace the confidence badge with the count of pairs.
- Use the 0 to 10 soreness log or the check-in item, and say which.

### 4.8 Records

Today records are staff-written notes and restriction lines. Add two athlete-owned record types,
both private by default and within the existing sharing categories:

- **Health-problem record**, following the consensus minimum for athlete reports: date of onset,
  body area, side, whether it began with a specific moment, days of training or competition missed
  (shown in the standard bands: none, 1 to 7, 8 to 28, more than 28) [P15]. The diagnosis, if any,
  belongs in a clinician's note.
- **Measurements taken by a professional**, as dated values with who measured: shoulder rotation
  range both sides, shoulder rotation strength both sides, hip rotation range, grip strength.
  Shown as the athlete's own trend with both sides side by side. **No thresholds and no colour.**
  The pooled link between rotation deficit and injury is not significant; measurement error for
  internal rotation is about ±9°; a dominant grip 10 to 15% stronger is normal [T25, T26].

### 4.9 Science page

Add, in the same plain register: that the body view shows muscle groups only and why; that tendon,
joint and bone are shown as counts because no method can estimate them from a description; the
published activation order for the serve with its source; that muscle shares are being moved to
published tables and are unreviewed; and the pain log's rules, written out.

---

## 5. New things to collect

| Field | Where | Why | Cost |
|---|---|---|---|
| Side on a pain entry | Soreness schema | 3.6 | Migration; small |
| Extra body areas (head, wrist, hip and groin, thoracic spine, abdomen) | Region list for the pain log | 3.6 | Knowledge-base version bump; ids added, none renamed |
| Participation question and optional ticks | Soreness schema | 4.4 | Migration; safety review |
| Backhand (one- or two-handed) | Profile | 3.5 | Small |
| Time the effort rating was given | Session | Recall error grows with delay (earlier brief) | Small |
| Session start time | Session | Hours since last session; heat by time of day; two sessions a day. Four long matches on four days impaired sprint, jump and serve accuracy while effort ratings did not differ [W18] | Parser change; paid evaluation run |
| Hours slept | Check-in | Open decision 7 | Small |
| Match format, games, singles or doubles | Match | Consensus exposure units [T13v] | Parser change; paid evaluation run |
| Running distance; lifting volume | Activity | Site counts in 4.2; open decision 11 | Parser already sees them; schema change |
| Illness note; weekly health check | New | 4.4 | Permission for the questionnaire; safety review |
| Differential effort (legs, upper body, breathing) | Session, optional | 4.3 | Small; calibration use only |
| Athlete's maximum heart rate (entered or tested) | Profile | 4.6 | Small |
| Professional measurements | Records | 4.8 | New record type |

**Do not collect:** body mass or body composition for under-18s; height on a schedule (no body
recommends an interval, and growth tracking is a clinician's task); typed-in HRV or resting heart
rate; recalled stroke or jump counts; menstrual phase as a predictor of anything; urine colour
(low value for the friction).

---

## 6. What should never be shown

Unchanged from the project rules, with the evidence found this time:

- Any injury-risk figure, ratio, zone or "safe" number. Current load measures "cannot provide
  meaningful information on whether the load progression increases the injury risk" [M17].
- A readiness or recovery score, the app's own or a vendor's [W9].
- A per-muscle or per-tendon recovery percentage or countdown (3.3).
- A tendon, bone or joint "load" as a number or a colour.
- Sleep stages, calories, estimated maximal oxygen uptake [W6, W7, W8].
- A condition name beside a pain entry, or any wording that calls a value abnormal.
- A comparison of one athlete with another, or a youth athlete with a norm, other than a cited
  reference range shown as such.

---

## 7. Order of work

Each step follows the project loop (owning agent, tests, code review, safety review).

| Step | What | Touches | Needs before starting |
|---|---|---|---|
| 1 | Labels and display only: one-hue scale; check-in end labels; one effort scale with verbal anchors; "%" on the flat map; value axis on daily bars; recovery wording ("middle half", "from N nights", sleep rounded); remove region percentage changes, the numbered heat map, "Type of load", the surface note and the single side percentage | Frontend; copy tests | Owner's agreement to 4.2 |
| 2 | Insights minimums and wording; monotony and strain out of the Ask Zamor facts | Engine constants; services | None |
| 3 | Pain log: side, areas, participation question, ticks, new trigger rules, two static cards | Schema, migration, knowledge base (areas), API doc, safety rules doc | Clinician review of the wording; counsel on the wellness boundary |
| 4 | Body view: muscles show the muscular estimate only; the sites list with counts | Engine output shape (version bump), frontend | Step 1; a sport scientist's review is strongly advised here |
| 5 | Strength: hard sets and volume load; use weight lifted | Engine, knowledge base | Open decision 11 |
| 6 | Anatomy: added trunk muscles; shares from published tables; emphasis weighting | Knowledge base 0.7.0, anatomy build, model file | Sourcing the tables; reviewer |
| 7 | New fields in section 5 that need the parser (start time, match detail, distance) | Parser prompt; one paid evaluation run | Owner's approval of the spend |
| 8 | Weekly health check; illness; records types | New tables; sharing categories | Written permission for the questionnaire |

Steps 1 and 2 are small, reversible and remove most of what is misleading today.

---

## 8. Decisions for the owner

| # | Decision | Recommendation |
|---|---|---|
| 1 | Should the Detailed body stop colouring tendons, joints and bone, and show them as counts? | Yes. It is the main finding of this review. |
| 2 | Keep 114 individually shaded muscles, or shade by muscle group until the shares are reviewed? | By group until reviewed. This reverses part of the 2026-12-03 decision that each muscle gets its own estimate; the muscles stay named and visible. |
| 3 | Replace green-to-red with one hue? | Yes. |
| 4 | Change the pain triggers from "7 or 3 days" to function, ticks and duration? | Yes, after a clinician and counsel have read 4.4. This is a safety-rule change (`SAFETY_AND_LANGUAGE.md`). |
| 5 | Add head and chest-symptom safety cards? | Yes, with the published tools' wording and licence checked. |
| 6 | Hide the 3D muscle view from under-18s for now? | Yes. |
| 7 | Remove region percentage changes and "Biggest changes"? | Yes. |
| 8 | Seek permission for the weekly health questionnaire? | Yes; it is the only validated body-area self-report found. |
| 9 | Who reviews what | A sport scientist: the weights, shares and emphasis. A sports physician or physio: the pain log, the cards, the records types, the youth view. Counsel: the wellness boundary for the pain rules. |

Open decisions 1, 2, 4, 7, 11, 14 and 20 in the vault are answered by this review as noted in the
text; 20 is superseded by decision 2 here.

---

## 9. Not verified

- The anatomical comparisons in 3.2 are from memory. Before any share is changed, take the values
  from published volume and cross-section tables and have them reviewed.
- The verbal anchors of the effort scale are from memory of the 2001 paper.
- The fatigue exponents come from papers that apply the original framework; the original paper
  was read as an abstract only. The multiplication of exponents into "thousands of times" in the
  research notes is arithmetic on an unproven mapping and is deliberately not used above.
- The serve activation percentages are quoted from a review that cites the 1988 study; the original
  was not opened. No percentage data were found for the forehand or backhand.
- The kinetic-chain figure often quoted for the serve (legs and trunk give about half the energy)
  is a calculation from 1995, not a measurement, and was not used.
- The professional elbow ratio (medial to lateral 3:1) is unpublished tour data; not used.
- The licence for the weekly health questionnaire, and the exact text of the head-injury tool (read
  in a ski federation's adaptation), must be obtained from the originals.
- The FDA and EU passages were read by searching the documents; the interpretation is mine.
- Nothing here was tested with athletes. No study was found of how athletes read body-map colours,
  and none of an AI or rule-based region estimate against any measurement.
- The inventories of the screens were delegated; I re-checked the items named under "How it was
  done" and took the remaining line references as reported.

---

## 10. References

Tennis and other sports
- [T2] McCurdie I et al. Tennis injury data from The Championships, Wimbledon, 2003–2012. Br J Sports Med 2017;51:607. FT.
- [T5] Pluim BM et al. A one-season prospective study of injuries and illness in elite junior tennis. Scand J Med Sci Sports 2016;26:564. AB.
- [T6] Gescheit DT et al. A multi-year injury epidemiology analysis of an elite national junior tennis program. J Sci Med Sport 2019;22:11. SS.
- [T9] Maquirriain J, Ghisi JP. Stress fractures in elite tennis players. Br J Sports Med 2006;40:454. SS.
- [T10] Alyas F et al. MRI findings in the lumbar spines of asymptomatic, adolescent, elite tennis players. Br J Sports Med 2007;41:836. FT.
- [T11] Maquirriain J et al. Rectus abdominis muscle strains in tennis players. Br J Sports Med 2007;41:842. FT.
- [T12] Gil JA, Kakar S. Hand and wrist injuries in tennis players. Curr Rev Musculoskelet Med 2019;12:87. FT.
- [T13] Sanchis-Moysi J et al. PLoS One 2010;5:e15858 and 2011;6:e22858 (FT); Scand J Med Sci Sports 2010 (SS).
- [T13v] Verhagen E et al. Tennis-specific extension of the IOC consensus statement. Br J Sports Med 2021;55:9. FT.
- [T14] Bahr R et al. IOC consensus statement: methods for recording and reporting of epidemiological data on injury and illness in sport 2020. Br J Sports Med 2020;54:372. FT.
- [T15] Kovacs M, Ellenbecker T. An 8-stage model for evaluating the tennis serve. Sports Health 2011 (FT), citing Ryu RK et al. Am J Sports Med 1988;16:481.
- [T25] Keller RA et al. Glenohumeral internal rotation deficit and risk of upper extremity injury in overhead athletes. Sports Health 2018. FT.
- [T26] Nutt C et al. Reference values for glenohumeral joint rotational range of motion in elite tennis players. Int J Sports Phys Ther 2018;13:501. FT.

Tissue mechanics
- [M1] Magnusson SP, Langberg H, Kjaer M. Nat Rev Rheumatol 2010;6:262. AB.
- [M2] Heinemeier KM et al. FASEB J 2013. SS.
- [M3] Warden SJ, Edwards WB, Willy RW. Preventing bone stress injuries in runners with optimal workload. Curr Osteoporos Rep 2021;19:298. FT.
- [M4] Kiernan D et al. J Biomech 2018;73:201 (FT); Benson LC et al. Front Sports Act Living 2021;3:607205 (FT).
- [M5] Edwards WB. Modeling overuse injuries in sport as a mechanical fatigue phenomenon. Exerc Sport Sci Rev 2018;46:224. AB.
- [M6] Firminger CR et al. Med Sci Sports Exerc 2020. AB.
- [M7] Vanrenterghem J et al. Training load monitoring in team sports: a novel framework separating physiological and biomechanical load-adaptation pathways. Sports Med 2017;47:2135. AB.
- [M8] Verheul J et al. Measuring biomechanical loads in team sports. Sci Med Football 2020;4(3). AB. Kalkhoven JT et al. Sports Med 2021;51:1137. AB.
- [M9] Bohm S, Mersmann F, Arampatzis A. Human tendon adaptation in response to mechanical loading. Sports Med Open 2015;1:7. FT.
- [M10] Baz-Valle E et al. J Strength Cond Res 2021;35:870; J Hum Kinet 2022. SS. Schoenfeld BJ et al. J Strength Cond Res 2017;31:3508. SS.
- [M11] Sanchis-Moysi J et al. Sports Biomech 2013;12:54. SS.
- [M12] McLaren SJ et al. J Sci Med Sport 2017;20:290 (AB); Weston M et al. J Sci Med Sport 2015;18:704 (SS).
- [M13] Dorn TW, Schache AG, Pandy MG. J Exp Biol 2012;215:1944. FT (text).
- [M14] Handsfield GG et al. J Biomech 2014;47:631 (SS); Maden-Wilkinson TM et al. (SS).
- [M15] Growth and maturity in an elite football academy. Biol Sport 2023. SS.
- [M16] Gavriloff D et al. J Sleep Res 2018. SS.
- [M17] Impellizzeri FM et al. J Athl Train 2020;55:885. FT.

Pain, health problems, youth, regulation
- [P1] Silbernagel KG et al. Am J Sports Med 2007;35:897. FT (third-party copy).
- [P4] Farrar JT et al. Pain 2001;94:149. AB.
- [P5] Purcell L, Micheli L. Low back pain in young athletes. Sports Health 2009;1:212. FT.
- [P7] AAOS OrthoInfo: Stress Fractures; Overuse Injuries in Children. FT.
- [P8] Schroeder JD et al. Bone stress injuries. Am Fam Physician 2024;110:592. FT (partial).
- [P10] Concussion Recognition Tool 6 (Echemendia RJ et al. Br J Sports Med 2023;57:619), read in a federation adaptation. FT.
- [P11] The preparticipation physical evaluation. Am Fam Physician 2021;103(9), reproducing the AHA 14-element history. FT.
- [P13] NHS. Knee pain. FT.
- [P14] Clarsen B et al. Improved reporting of overuse injuries and health problems in sport: OSTRC questionnaires update. Br J Sports Med 2020;54:390. FT.
- [P15] As [T14].
- [P16] As [T5].
- [P18] Schwellnus M et al. IOC consensus on acute respiratory illness in athletes. Br J Sports Med 2022;56:1066. FT.
- [P19] Mountjoy M et al. 2023 IOC consensus statement on REDs. Br J Sports Med 2023;57:1073. FT.
- [P21] Brenner JS, Watson A. Overuse injuries, overtraining, and burnout in young athletes. Pediatrics 2024;153:e2023065129. FT.
- [P22] Jayanthi NA et al. Am J Sports Med 2015;43:794. AB.
- [P26] FDA. General Wellness: Policy for Low Risk Devices. 6 January 2026. FT.
- [P29] Hooper SL et al. Med Sci Sports Exerc 1995;27:106. AB.
- [P30] Oliveira RFS et al. PLoS One 2023;18:e0289374 (reproducing McLean 2010). FT.

Wearables, heat, statistics
- [W1] Buchheit M. Monitoring training status with HR measures. Front Physiol 2014;5:73. FT.
- [W2] Plews DJ et al. Int J Sports Physiol Perform 2014;9:783. AB.
- [W4] O'Grady B et al. Sensors 2024;24:6220. FT.
- [W5] Dial MB et al. Physiol Rep 2025;13:e70527. FT.
- [W6] Miller DJ, Sargent C, Roach GD. Sensors 2022;22:6317. FT.
- [W7] Schyvens A-M et al. Sleep Adv 2025;6:zpaf021. FT.
- [W8] Doherty C et al. Sports Med 2024 (umbrella review). FT.
- [W9] Doherty C et al. Transl Exerc Biomed 2025. SS.
- [W10] Haddad M et al. Front Neurosci 2017;11:612. FT.
- [W11] Périard JD et al. Br J Sports Med 2014;48(Suppl 1):i32. FT.
- [W13] Paruthi S et al. J Clin Sleep Med 2016. SS.
- [W16] Spearman critical values: published tables (SS) and exact enumeration for n = 8 (computed this session).
- [W18] Gescheit DT et al. Int J Sports Physiol Perform 2015;10:913. AB.
- [W23] Walsh NP et al. Sleep and the athlete: narrative review and 2021 expert consensus recommendations. Br J Sports Med 2021;55:356. FT.

Earlier briefs in this folder: `athlete-load-monitoring-evidence.md`,
`evidence-followup-verification.md`, `evidence-sport-specific-and-pro-context.md`,
`ai-load-rules-sport-science.md`, `app-data-audit.md`.
