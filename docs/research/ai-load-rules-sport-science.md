# Rules for estimating load per body region from a session description: sport-science evidence and a proposed rule set

Date: 2026-12-03. Status: research brief plus a proposal. Nothing here is implemented.

Scope: what sport science supports for estimating load per body region, muscle and tendon from a
plain-language description of a session, and a fully specified rule set that an AI model could
follow and a program could check. It builds on `docs/LOAD_MODEL.md` (sections 1, 4, 12, 13) and
the briefs in `docs/research/` and does not repeat their findings on session RPE recall, ACWR,
serve counts or pitch-count tables.

How to read the evidence labels:

- **FT** = full text retrieved and read through a page-extraction tool. Pages longer than about
  100,000 characters were read only up to that point; this is marked "FT, partial".
- **AB** = abstract only.
- **SS** = search-engine summary or secondary source only; the paper itself was not opened.
- **MEM** = cited from memory, not checked in this session. Do not rely on it without checking.

Every constant in the proposed rule set (section 8) is marked **from [n]** (a source in the
reference list) or **set by us, not validated**.

---

## 1. Short answer

1. **No published, validated method estimates load on a muscle, tendon or joint from a text
   description.** That was the conclusion of the first brief (section 9) and nothing found here
   changes it. Tissue loads are measured or modelled in a laboratory with motion capture and force
   plates [3][4][10], and even there two accepted methods disagree by a factor of about 1.6 to 2
   for the same tendon in the same activity (Achilles tendon in running: 5.2 body weights by
   inverse dynamics [2, SS], 8.2 to 10.1 by shear-wave tensiometry [10]).
2. **What the literature does give is good enough to order things, not to measure them.** There
   are published rankings of exercises by Achilles tendon, patellar tendon and patellofemoral
   joint load [2][3][4]; a tested convention for counting resistance-training sets per muscle
   (a set counts 1 for the muscle it targets and 0.5 for a muscle it trains indirectly) [14];
   simulation studies of which muscles carry running [11][12]; and EMG reviews that say which
   muscles a lift involves [16][17][18]. Each of these supports a coarse ordinal scale.
3. **The most defensible rule set is therefore coarse on purpose**: session load stays
   minutes x session RPE [1]; each region gets a five-step involvement level (0, 0.25, 0.5,
   0.75, 1) per tissue class, taken from a published ranking where one exists and labelled as
   expert-set where it does not; a region's value is its share of session load on its own scale
   (not normalised across regions); counts, when the athlete gives them, are kept as counts in
   physical units next to the estimate; and ranks are reported in groups, because the scale cannot
   separate values that are close.
4. **Precision beyond that would be invented.** "As precise as humanly possible" is, on the
   present evidence, four non-zero levels per region and tissue class plus real counts. The rule
   set below can be followed exactly and checked by a program, but an exact calculation on
   coarse inputs is still a coarse estimate.

---

## 2. Whole-session load

| Measure | Formula | Valid for | Not valid for | Source |
|---|---|---|---|---|
| Session RPE load | minutes x RPE (CR-10), AU | Whole-session internal load across sports; correlates with heart-rate methods at r about 0.5 to 0.9 depending on sport and session type (soccer 0.50-0.78, basketball 0.70-0.85, swimming 0.55-0.92, tennis training 0.74). Reliability ICC 0.55 to 0.95 | Weaker in intermittent, plyometric and speed sessions (taekwondo r about 0.31) ; says nothing about where in the body the load fell | [1] AB, [5] FT partial |
| Differential RPE (dRPE) | separate ratings for legs (RPE-L), breathlessness (RPE-B), upper body (RPE-U), technical (RPE-T), each x minutes | Separating central from leg, upper-body and cognitive exertion. In rugby union training the differential ratings together explained 66-91% of the variance in session RPE load, and the dominant rating changed with session type (legs for high-intensity intervals, upper body for upper-body resistance work) | Four body areas at most; it is a rating the athlete gives, not something that can be derived from a description. Within-player variability is moderate to high | [6] AB/SS, [7] AB/SS, [8] FT |
| TRIMP (Banister, Edwards, Lucia) | Banister: minutes x heart-rate reserve x a lactate-derived weight. Edwards: minutes in five HR zones (50-60% ... 90-100% HRmax) weighted 1 to 5. Lucia: minutes below VT1, between VT1 and VT2, above VT2, weighted 1, 2, 3 | Steady endurance work with heart rate | Needs heart-rate data; underrates strength, sprint and intermittent work; Edwards' weights "not validated with a known physiological response" | [5] FT partial |
| MET (Compendium) | MET x minutes; 1 MET = 3.5 ml O2/kg/min, about 1 kcal/kg/h | Group-level energy cost of an activity type. 2024 update: 1,114 activities, 912 measured by calorimetry | Not for precise individual energy cost (resting rate varies with age, sex, body composition); adults 19-59 only; live team sports and water activities are hard to measure; says nothing about local tissue load | [9] FT |

MET values usable as a fallback for the systemic (`whole_body`, metabolic) estimate, from the 2024
Compendium web tables [9] (FT of the tables):

| Activity | Code | MET |
|---|---|---|
| Tennis, singles | 15690 | 8.0 |
| Tennis, doubles | 15685 | 4.5 |
| Tennis, hitting balls, non-game play, moderate | 15695 | 5.0 |
| Running 6.0-6.3 mph (10 min/mile) | 12050 | 9.3 |
| Running 7.5 mph (8 min/mile) | 12080 | 11.8 |
| Running 10 mph (6 min/mile) | 12120 | 14.8 |
| Jogging, self-selected pace | 12020 | 7.5 |
| Basketball, game | 15040 | 8.0 |
| Soccer, competitive | 15605 | 9.5 |
| Volleyball, competitive, in gymnasium | 15711 | 6.0 |
| Golf, walking, carrying clubs | 15265 | 4.3 |
| Softball, pitching | 15640 | 6.0 |
| Resistance training, squats/deadlifts, slow or explosive | 02052 | 5.0 |
| Resistance training, multiple exercises, 8-15 reps | 02054 | 3.5 |
| Resistance training, vigorous (power lifting, body building) | 02050 | 6.0 |
| Rope skipping, general | 02068 | 11.0 |

The resistance-training rows show why MET cannot stand in for local load: a heavy squat session
is rated 5.0 MET, lower than easy jogging.

**What dRPE implies for the rule set.** dRPE is the only published idea that puts a number on
"how hard was this for the legs" separately from the session, and it does so on each area's own
0-10 scale multiplied by minutes [6][8]. A region value defined as *minutes x (session RPE x
involvement)* has the same form: involvement is a stand-in for the ratio of local to session
exertion. That is the reason the proposal keeps region values on their own scale instead of
splitting session load into shares that sum to 100% (section 8.6). No study was found that
validates deriving a local rating from a description rather than asking for it.

Internal and external load are related but not interchangeable: in team sports session RPE load
correlates with total distance at r = 0.79 (90% CI 0.74-0.83) and less with every other external
measure [13] (AB/SS).

---

## 3. Resistance training

### 3.1 What can be counted

| Measure | Definition | What the evidence says | Source |
|---|---|---|---|
| Volume load | sets x reps x kg | Correlated trivially with cortisol and moderately with lactate in the study cited in the earlier brief; depends on the exercise (a 100 kg squat and a 15 kg curl are not comparable), so it cannot be summed across exercises into a per-muscle number | earlier brief, section 6 |
| Relative intensity | % of 1RM | EMG amplitude of the prime movers rises with %1RM (bench press, pectoralis major: 21% MVIC at 20% 1RM, 56% at 60%, 81% at 80%) | [18] FT |
| Set RPE / reps in reserve (RIR) | RPE 10 = 0 RIR, RPE 9 = 1 RIR, and so on | Tracks bar velocity (r = -0.88 experienced, -0.77 novice squatters). Hypertrophy improves as sets end closer to failure; strength gains are similar across a wide RIR range; model fit "modest". People under-predict reps to failure by about 1 rep (earlier brief) | [19] AB/SS, [20] AB/SS |
| Hard sets per muscle group per week | number of sets taken near failure that train the muscle | The unit the dose-response literature uses. Schoenfeld 2017: 15 studies, higher weekly sets gave more hypertrophy (effect-size difference 0.241, a 3.9% difference in gain) | [15] AB/SS |
| Direct vs indirect ("fractional") sets | a set counts 1 for a muscle it targets directly, 0.5 for a muscle it trains indirectly | Pelland et al.: 67 studies, 2,058 participants. Indirect sets were weighted 1 ("total"), 0.5 ("fractional") or 0 ("direct"); the fractional method had the strongest relative evidence for hypertrophy and was used for the primary models. Diminishing returns with volume, more pronounced for strength | [14] AB (journal version is paywalled; the preprint returned 403) |

The 0.5 for an indirect set is the single best-supported number for a "secondary muscle" weight
in this whole field: it is the value that predicted outcomes best among the three that were
tried (0, 0.5, 1) across 67 training studies [14]. It is not a measured share of force, and
values between 0 and 1 other than 0.5 were not tested. How Pelland et al. assigned each exercise
to "direct" or "indirect" for each muscle was not read (abstract only).

### 3.2 EMG: which muscles, and how much

EMG reviews report amplitude as a percentage of a maximal voluntary isometric contraction (%MVIC).
Neto et al. [17] use four bands that are common in this literature: low 0-20%, moderate 21-40%,
high 41-60%, very high above 60%.

**Gluteus maximus** (systematic review, 16 studies) [17] FT:

| Exercise | Gluteus maximus, mean %MVIC (SD) | Load |
|---|---|---|
| Step-up | 169 (101) | 6RM |
| Lateral step-up | 114 (55) | 6RM |
| Hex-bar deadlift | 88 (16) | 1RM |
| Barbell hip thrust | 82 (19); range across variants 49-105 | 1RM to 40% 1RM |
| Belt squat | 71 (29) | 5RM |
| Split squat | 70 (15) | 3RM |
| Lunge | 66 (13) | 10RM |
| Conventional deadlift | 65 (42); range 35-94 | 1RM or 12RM |
| Back squat, parallel | 60 (23); range across studies 13-93 | 1RM to 10RM |
| Front squat | 41 (5) | 1RM or 10RM |
| Sumo deadlift | 37 (28) | 12RM |

**Deadlift and variants** (systematic review; no meta-analysis possible) [16] FT partial:

| Exercise (study, load) | Erector spinae | Gluteus maximus | Biceps femoris | Semitendinosus | Vastus lateralis | Rectus femoris |
|---|---|---|---|---|---|---|
| Conventional (Andersen 2018, 1RM) | about 86 | about 95 | about 108 | | | |
| Conventional (Escamilla 2002, 12RM) | | 35 (27) | 28 (19) | 27 (23) | 40 (22) | 19 (16) |
| Hex bar (Andersen 2018, 1RM) | about 82 | about 88 | about 83 | | | |
| Sumo (Escamilla 2002, 12RM) | | 37 (28) | 29 (19) | 31 (23) | 48 (24) | 18 (13) |
| Stiff-leg (Iversen 2017, 10RM, peak, concentric) | about 69 | about 42 | about 38 | about 44 | about 13 | about 6 |
| Stiff-leg (Bourne 2017, 12RM, concentric) | | | about 55 | about 50 | | |

The review's own summary: erector spinae and quadriceps were more active than gluteus maximus and
biceps femoris in the deadlift; in the Romanian deadlift the hamstrings were more active than the
erector spinae.

**Bench press** (systematic review, 14 studies) [18] FT: pectoralis major and triceps brachii
had similar activity, both higher than the anterior deltoid. Calatayud 2016: pectoralis major 21,
38, 52, 56, 81 %MVIC and triceps 31, 47, 55, 60, 80 %MVIC at 20, 40, 50, 60, 80% 1RM. Calatayud
2015 at 6RM: pectoralis major 53 (mean), anterior deltoid 60 (mean). Above 80% 1RM values
"typically exceed" 100% MVIC.

**Pull-up and chin-up** (25 participants) [21] AB/SS: latissimus dorsi 117-130% MVIC, biceps
brachii 78-96% MVIC across the variants; biceps higher in the chin-up.

**Back squat, quadriceps and hamstrings**: Escamilla's review reports "moderate to high
quadriceps, hamstrings, and gastrocnemius activity" [22] (AB); no per-muscle numbers were
retrieved.

Where sources agree well enough to use (ordinal statements only):

| Exercise | Prime movers (very high band at heavy loads) | Clearly lower |
|---|---|---|
| Back squat | quadriceps (vasti); gluteus maximus at the top of the "high" band on average | rectus femoris below the vasti (deadlift data [16]; for the squat MEM); hamstrings |
| Conventional deadlift | erector spinae, gluteus maximus, hamstrings (at 1RM) | quadriceps moderate; rectus femoris low |
| Stiff-leg / Romanian deadlift | hamstrings, erector spinae | quadriceps low (6-14% MVIC) |
| Bench press | pectoralis major, triceps | anterior deltoid somewhat lower |
| Pull-up / chin-up | latissimus dorsi, biceps | |
| Hip thrust, step-up, split squat, lunge | gluteus maximus | |

### 3.3 Where EMG amplitude is not a valid proxy for load

Vigotsky et al. [23] (FT, partial) are explicit:

- sEMG is "a measure of muscle excitation", not of activation or force; "the inherent
  heterogeneity and dynamic nature of the neuromuscular system preclude the deduction of muscle
  force from normalized sEMG signals".
- "A muscle can produce force with an sEMG amplitude of zero due to its passive properties."
  Muscle length, velocity and contraction history change the amplitude-force relation, so
  comparisons across exercises need controls that most studies lack.
- Normalising to MVIC is itself a problem (a submaximal "maximum" inflates every value). That is
  why values above 100% MVIC appear in the tables above (step-up 169%, lats 117-130%).
- Crosstalk, electrode shift in dynamic movements and fatigue all change amplitude without a
  change in force.
- "sEMG amplitude alone cannot be used to predict hypertrophic outcomes in highly-fatiguing
  conditions"; "it is unknown if greater muscle excitation measured with sEMG is predictive of
  long-term adaptation".

The reviews confirm the practical consequence. The same muscle in the same lift ranges from 13%
to 93% MVIC between studies (gluteus maximus, back squat [17]) and from 35 (SD 27) at 12RM to
about 95 at 1RM (conventional deadlift [16]). The deadlift review found "no unified criteria for
the sEMG normalization method" and could not pool the data.

Consequences for the rule set:

1. Use EMG only to decide **which band** a muscle falls in for an exercise (involved a lot, some,
   a little), never as a multiplier. A muscle at 80% MVIC is not doing twice the work of one at
   40%.
2. Never compare %MVIC between different muscles to split a load (the lats at 120% and the
   biceps at 90% in a pull-up does not mean a 57:43 split).
3. Tendon and joint load cannot be read from EMG at all; passive force does not show up in it.

---

## 4. Tendon and joint loading

### 4.1 Published exercise rankings

One laboratory (Baxter, Silbernagel and colleagues) has published three rankings built the same
way: motion capture and force plates, inverse dynamics, joint moment divided by a moment arm,
force in body weights (BW), and a "loading index" from 0 to 1.

| Structure | Participants | Exercises | Index weights | Tier cut-offs | Source |
|---|---|---|---|---|---|
| Achilles tendon | 8 healthy adults | 25 | peak 50%, impulse 30%, rate 20% | four tiers at 0.25, 0.50, 0.75 | [2] AB plus SS for the weights and tiers |
| Patellar tendon | 20 healthy adults | 35 | peak 50%, impulse 30%, rate 20% | three tiers at 0.33, 0.66 | [3] FT |
| Patellofemoral joint | 20 healthy adults (same sample) | 35 | peak 50%, impulse 50%, rate 0% | three tiers at 0.333, 0.667 | [4] FT |

In each, every metric is divided by its maximum across the exercise list before weighting, so an
index is comparable only within its own paper. The authors of [3] and [4] state that the weights
are their own judgment and that other weights change the ranking.

**Achilles tendon** [2]: peak load ranged more than 12-fold, from 0.5 BW (seated heel raise) to
7.3 BW (single-leg forward hop) (AB). Walking 3.3 BW and running 5.2 BW (SS, a newspaper report
of the paper). Tier 4 (index above 0.75): single-leg hopping, single-leg drop jump, single-leg
lateral and forward hopping. Tier 3: running, two-legged drop jump. Tier 2: walking, lunges, high
step-down. Most of the 25 exercises fell in tiers 1 and 2 (SS). The full table was not
retrieved; the paper is not open access.

**Patellar tendon** [3] (FT; group means, right leg, body-weight exercises unless stated):

| Exercise | Index | Peak (BW) | Impulse (BW.s) | Rate (BW/s) |
|---|---|---|---|---|
| Walking | 0.106 | 0.8 | 0.2 | 13.4 |
| Low step-up | 0.187 | 1.6 | 0.4 | 12.6 |
| Two-leg squat to 60 degrees | 0.224 | 1.8 | 1.5 | 4.7 |
| High step-up | 0.321 | 2.7 | 0.7 | 21.4 |
| Bulgarian squat | 0.406 | 3.0 | 2.9 | 10.1 |
| One-leg squat to 60 degrees | 0.411 | 3.2 | 2.9 | 8.1 |
| Two-leg squat, full | 0.428 | 3.4 | 2.7 | 9.2 |
| Lunge | 0.471 | 3.3 | 3.6 | 16.8 |
| One-leg drop landing | 0.509 | 3.7 | 1.7 | 51.4 |
| Two-leg drop landing | 0.517 | 3.9 | 1.7 | 48.1 |
| Two-leg drop vertical jump | 0.563 | 4.4 | 1.8 | 46.1 |
| Spanish squat, 3 s | 0.563 | 2.8 | 8.2 | 1.6 |
| Run-and-stop | 0.569 | 4.0 | 1.0 | 79.6 |
| One-leg squat, full | 0.580 | 4.3 | 4.4 | 11.3 |
| Two-leg countermovement jump | 0.610 | 4.3 | 3.1 | 50.7 |
| Running | 0.612 | 4.8 | 0.5 | 75.7 |
| One-leg maximal forward hop | 0.666 | 4.6 | 1.9 | 83.9 |
| One-leg countermovement hop | 0.711 | 4.7 | 4.5 | 57.4 |
| Run-and-cut | 0.725 | 5.5 | 0.7 | 96.2 |
| One-leg decline squat | 0.747 | 5.2 | 6.8 | 12.3 |

(20 of the 35 rows; the rest are hop and jump variants between 0.40 and 0.67.) Between-person SD
of the peak is typically 15-30% of the mean (running 4.8 +/- 0.8; run-and-cut 5.5 +/- 1.2).

**Patellofemoral joint** [4] (FT). The paper prints the index for only six exercises; the others
below are **computed by us** from its table with its own formula (0.5 x peak/8.2 + 0.5 x
impulse/13.0). The formula reproduces the printed values (walking 0.040 vs 0.042, running 0.348
vs 0.350, run-and-cut 0.464 vs 0.463, Bulgarian squat 0.456 vs 0.460, one-leg full squat 0.667 vs
0.669).

| Exercise | Peak (BW) | Impulse (BW.s) | Index |
|---|---|---|---|
| Walking | 0.6 | 0.1 | 0.042 (printed) |
| Two-leg squat to 60 degrees | 2.5 | 1.9 | 0.226 (computed) |
| Running | 5.4 | 0.5 | 0.350 (printed) |
| Run-and-stop | 5.2 | 1.3 | 0.367 (computed) |
| Two-leg squat, full | 4.5 | 3.8 | 0.421 (computed) |
| Two-leg drop landing | 5.9 | 2.5 | 0.456 (computed) |
| Bulgarian squat | 4.7 | 4.4 | 0.460 (printed) |
| Run-and-cut | 7.1 | 0.8 | 0.463 (printed) |
| Lunge | 5.1 | 5.2 | 0.511 (computed) |
| Two-leg drop vertical jump | 6.8 | 2.6 | 0.515 (computed) |
| Two-leg countermovement jump | 6.4 | 4.5 | 0.563 (computed) |
| One-leg squat, full | 6.9 | 6.4 | 0.669 (printed) |
| Spanish squat, 3 s | 4.5 | 13.0 | 0.774 (printed) |
| One-leg decline squat | 8.2 | 9.7 | 0.875 (printed) |

Limits the authors state [3][4]: young healthy adults only; sagittal-plane knee model; net joint
moment, so muscle co-contraction is ignored (loads may be underestimated); fixed exercise order;
indices are group means; no added external load was studied.

### 4.2 Running: forces per step

| Quantity | Value | Source |
|---|---|---|
| Peak vertical ground reaction force | 2.7 BW at 3.5 m/s rising to 3.6 BW at 7.0 m/s, then flat | [11] FT partial |
| Achilles tendon peak, inverse dynamics | 5.2 BW (preferred speed) | [2] SS |
| Achilles tendon peak, shear-wave tensiometry | walking 4.5 BW; running 8.2 BW at 2.68 m/s, 8.7 BW at 3.35 m/s, 10.1 BW at 4.47 m/s (11 adults; BW values computed from N/kg) | [10] FT |
| Patellar tendon peak | 4.8 BW (SD 0.8) | [3] FT |
| Patellofemoral joint peak | 5.4 BW (SD 1.2) | [4] FT |
| Distal tibia compression peak | typically 6-14 BW in the literature; about 8 BW at midstance against an impact peak of about 2 BW | [24] FT partial |
| Hamstrings peak (terminal swing) | 4.6 BW at 7.0 m/s, 9.0 BW at 9.0 m/s | [11] FT partial |
| Gluteus maximus peak (terminal swing) | 1.0 BW at 7.0 m/s, 2.2 BW at 9.0 m/s | [11] FT partial |

Two results matter for any rule that uses "impact":

- **Ground reaction force is a poor guide to what the tissue carries.** In ten runners over 30
  speed and slope conditions, impact peak and loading rate correlated *negatively* with peak
  tibial force (r = -0.29 and -0.20); 76 of 80 subject-specific correlations were not strongly
  positive. Most bone load in running comes from muscle contraction, not from the ground [24].
  On level ground, speed alone tracked peak tibial force (r = 0.97).
- **The measured value depends on the method.** For the Achilles tendon in running the two
  methods above differ by a factor of 1.6 to 2. Any number of "body weights" in a rule is
  therefore a convention chosen from one study, not a fact about the athlete.

### 4.3 Cumulative load

Edwards [25] (AB/SS) treats overuse of bone and tendon as mechanical fatigue: damage per loading
cycle rises with stress magnitude far faster than linearly, so the number of cycles matters less
than how large each one is. A secondary source describes his "weighted impulse", in which load
magnitude is raised to a tissue-specific power before summing over cycles, and reports that
loading rate is not thought to matter for bone. **The exponents were not retrieved**, and they
come from tests on excised tissue. The rule set therefore does not use an exponent; it reports
count x peak in body weights and the peak separately, and says that a linear sum understates the
weight of the largest loads.

Kalkhoven et al. [26] (AB; cited in the first brief): "a notable absence of validation between
current training load measures and tissue-level mechanical loads".

---

## 5. Sport movement demands

### 5.1 Tennis

| Quantity | Value | Source |
|---|---|---|
| Serves per match (Australian Open, Hawk-Eye medians) | men 134, women 75 | earlier brief [1] there |
| Forehands / backhands per match | men 237 / 219; women 120 / 110 | earlier brief |
| Strokes per rally | about 2.5-3 (2006 review); 4.1 men, 3.9 women (2023 meta-analysis) | [27] SS, [28] SS |
| Changes of direction per point | about 4 | [27] SS |
| Running distance | about 3 m per shot, 8-12 m per point; 9.6 m per point and about 2.3 km per match pooled | [27] SS, [28] SS |
| High-intensity efforts, best-of-three match | 300-500 | [27] SS |
| Serve, shoulder and elbow kinetics | loads rise with serve speed and are higher in men; less skilled players produce higher joint kinetics for the same ball speed. **No torque values in Nm were retrieved** | [29] SS, [30] AB/SS |
| Serve EMG | peak rotator-cuff activity 40-113% MVIC and serratus anterior about 75% MVIC for serve and volley combined | [31] SS |
| Session RPE vs heart rate | r = 0.74 training, 0.57 simulated match | [5] FT partial |

There is no published per-stroke load for the shoulder, elbow, wrist or trunk that could be
multiplied by a stroke count, and no dRPE study in tennis was found. Region weights for tennis
therefore remain expert-set; the only measured inputs are counts.

### 5.2 Running

Simulation studies (OpenSim-type models driven by measured motion):

- One runner at 3.96 m/s: the quadriceps were the largest contributor to braking and gave nearly
  half of peak vertical support in early stance; gluteus maximus, gluteus medius and adductor
  magnus together gave about half of peak support just after contact; soleus and gastrocnemius
  gave more than half of peak support and over twice the peak forward acceleration in late
  stance; the arms contributed less than 1% [12] FT. One subject, one speed.
- Nine runners, 3.5 to 9.0 m/s: soleus, gastrocnemius and vasti together supplied about 75% of
  the vertical support impulse at all speeds, soleus alone up to about 50%. Up to 7 m/s the rise
  in vertical force came almost entirely from soleus; above 7 m/s hamstrings and gluteus maximus
  forces in swing doubled (table in section 4.2) and iliopsoas, gluteus medius and rectus
  femoris forces rose significantly; vasti showed no significant speed effect [11] FT partial
  (the per-muscle table is an image and was not read).

"Per kilometre" is arithmetic, not a finding: steps per leg per km = cadence (steps/min) x pace
(min/km) / 2. At 170 steps/min and 5:30 per km that is 467.5 steps per leg per km. Self-reported
distance differs from GPS with limits of agreement of -28% to +40% (earlier brief).

### 5.3 Other sports

| Sport | What is available | Source |
|---|---|---|
| Baseball pitching | 26 skilled adult pitchers: 67 N.m shoulder internal-rotation torque and 64 N.m elbow varus torque just before maximum external rotation; 1,090 N shoulder compressive force after release. A later comparison reports elbow varus torque of 99 (SD 17) and 86 (SD 17) N.m in two groups. Pitch-count tables: earlier brief | [32] AB/SS |
| Volleyball | Five matches, seven elite men: 20.7 jumps per set for middle blockers, 31.7 for the setter, 13.3 for outside hitters (50, 77 and 32 per hour); mean jump height 0.45-0.58 m, about 75% of each player's maximum. Jumps per week varied from 50 to 666 within one squad (earlier brief). Spike landings 3.6-3.7 BW vs block landings 2.8 BW peak vertical force | [33] FT, [34] SS |
| Basketball | 42 (SD 6) jumps per game for backcourt and 56 (SD 2) for frontcourt professionals; evidence on accelerations and decelerations "not yet conclusive" | [35] SS |
| Soccer | High-intensity decelerations are more frequent than accelerations (standardised difference -1.74), up to 2.9 times as frequent. No per-match counts retrieved | [36] AB/SS |
| Swimming | About 2,500 shoulder revolutions per session for elite swimmers; weekly figures in secondary sources conflict (18,000 vs 30,000 per shoulder). At 8-10 strokes per 25 m, about 320-400 arm cycles per shoulder per km (our arithmetic) | [37] SS |
| Golf | Peak L4-L5 compression in the swing reported from about 6 to more than 8 BW, peak shear about 1.6 BW, depending on the model. Exposure units (balls hit, holes): earlier brief | [38] SS |

For all of these, what exists is a **count** and, at best, one group-mean peak load for one
joint. None gives a per-region breakdown.

---

## 6. Existing approaches to per-muscle or per-region scoring

| Approach | What it does | Validation |
|---|---|---|
| "Sets per muscle" counters in strength-log apps (Hevy and others) | Each exercise is tagged with primary and secondary muscles; sets are summed per muscle. Hevy's own guide suggests counting the primary muscle as one set and secondary muscles as half a set, and adds that this "is not ideal because some exercises target secondary muscles better than others". Whether the app's charts apply the half weight was not confirmed | None published by the vendor. The 1 / 0.5 convention has indirect support from [14] | [39] SS |
| Fitbod-style recovery models | A 0-100% "recovery" figure per muscle group, driven by recent volume, intensity and time since training, assumed to return to 100% in up to seven days; cardio imported from other apps also lowers it. The formula is not published; the vendor's pages contradict each other on the look-back window (7 vs 12 days) | No independent or peer-reviewed validation found. The vendor cites the size of its data set, which is not a validation | [40] SS |
| Loading-index rankings (section 4.1) | Lab-measured group means per exercise, combined with judgment weights into a 0-1 index | Internally consistent; the authors say the weights are judgment. Not validated against any outcome | [2][3][4] |
| Musculoskeletal modelling (OpenSim and similar) | Measured motion and ground forces drive a model that solves for muscle forces and joint contact forces | Checked against instrumented knee implants in walking: total knee contact force RMS error about 0.2-0.6 BW in the better studies (the blinded "grand challenge" entries had errors of about 260-400 N); the split between medial and lateral compartment and muscle timing were predicted less well. Few subjects, mostly elderly, mostly walking | [41] SS |
| Video-based modelling (OpenCap) | Two or more smartphone videos drive the same kind of model | Kinematic error about 4-5 degrees on average after an update; dynamics described as accurate by its authors; error values for joint loads were not retrieved | [42] SS |
| Wearable tendon sensing (shear-wave tensiometry) | Direct estimate of tendon force from wave speed | Laboratory use, 11 participants; "currently requires expertise" | [10] FT |

Two points for Zamor. First, every commercial per-muscle number found rests on a hand-made
exercise-to-muscle table, exactly like the current knowledge base; none has been validated, so
there is no better table to copy. Second, the approaches that have been checked against a
measurement all need motion data. Nothing takes text as input.

---

## 7. What cannot be estimated from text, and measured error sizes

Cannot be estimated from a description at all:

- **Absolute tissue force or stress** in any structure. It depends on technique, anatomy (moment
  arms, tendon cross-section), speed, fatigue and co-contraction, none of which is in the text.
- **The individual.** All published values are group means of 8 to 26 healthy young adults. The
  between-person SD of a peak tendon load is 15-30% of the mean [3][4]; how a given athlete
  distributes load between muscles is unknown.
- **Left and right**, unless the athlete says so (the dominant-side rule of LOAD_MODEL section 8
  is an expert estimate).
- **The split between muscles inside a region.** No method exists; EMG cannot give it (section
  3.3) and models need motion data.
- **Counts the athlete did not give.** Jumps, serves, cuts and steps vary several-fold between
  players and sessions (volleyball: 50 to 666 jumps a week in one squad).
- **Anything about tissue state or capacity**: what a given load means for a given tendon.

Error sizes where someone has measured them:

| What | Error | Source |
|---|---|---|
| Achilles tendon peak in running, method vs method | 5.2 BW vs 8.2-10.1 BW (factor 1.6-2) | [2] SS, [10] |
| Peak tendon or joint load between people, same exercise | SD 15-30% of the mean | [3][4] |
| Knee contact force from a full lab model, walking | RMS error about 0.2-0.6 BW | [41] SS |
| Ground reaction force as a proxy for tibial load | r = -0.29 (impact peak), -0.20 (loading rate) | [24] |
| EMG %MVIC for one muscle in one lift, between studies | 13% to 93% (gluteus maximus, back squat) | [17] |
| Session RPE vs heart-rate load | r about 0.5-0.9; about 0.3 in plyometric and speed sessions | [5] |
| Session RPE recalled after 72 h | typical error 35% | earlier brief |
| Self-reported running distance vs GPS | limits of agreement -28% to +40% | earlier brief |
| Self-reported jump count | 23% of players within 25 jumps of the device | earlier brief |
| Predicted reps to failure | off by about 1 rep on average | earlier brief |
| An AI model's estimate of load from a text description | **no study found** | search on 2026-12-03 |

The last row is the important one: the step the owner has decided on has no published accuracy
figure. The only way to get one is to measure it in Zamor (section 10).

---

## 8. Proposed rule set

Design principles, each following from the evidence above:

1. Session load stays Foster's minutes x RPE [1]. Nothing in the rule set changes it.
2. A region's value is **session load x involvement**, on the region's own scale. This has the
   form of a differential RPE load [6][8].
3. Involvement has five allowed values only. The literature supports bands, not decimals.
4. Muscle, tendon and joint/bone are kept as three separate values per region, because the
   evidence for each comes from a different kind of study and they are not interchangeable
   (sections 3.3, 4.2).
5. Counts the athlete reports are kept in physical units beside the estimate and are never
   converted into AU by an invented factor (first brief, section 9; strength section of the
   second brief).
6. Every number carries an evidence level, and confidence is computed from it.
7. Ranks are reported in groups.

A note on roles. `CLAUDE.md` rule 1 says the LLM never computes load. The owner's decision of
2026-12-03 changes that. The rule set is written so that the model's contribution is
classification (segments, activities, levels, evidence labels) and the arithmetic can be
recomputed by a program from the model's stated inputs. A mismatch between the model's
arithmetic and the program's is then detectable, and the program's value can be the one stored.
Whether the model or the program produces the final numbers is a decision for the owner; the
rules are the same either way.

### 8.1 Inputs

Per session:

| Input | Required | If missing |
|---|---|---|
| `duration_min` | yes | no session load and no region values (as today) |
| `session_rpe` (0-10) | yes for AU values | default 5 ("hard" is 5 on Foster's scale; **set by us**), input factor 0.8 (LOAD_MODEL section 4) |
| `body_mass_kg` | no | physical side-values that need it are not computed |
| hours since the session when logged | no | assume under 24 h |

Per segment (one activity or one exercise):

| Input | Used for |
|---|---|
| `activity` (a knowledge-base id, or a free description the model must classify) | involvement levels |
| `minutes` | segment load |
| `rpe` of the segment | segment load; defaults to the session RPE |
| `sets`, `reps`, `kg`, `rir` or set RPE, `one_rm_kg` | resistance exercises |
| counts: `serves`, `jumps`, `throws`, `km`, `metres` (swim), `balls_hit`, `steps` or `cadence` | count modifier and physical side-values |

### 8.2 Step 1: session load

```
L = duration_min x session_rpe                      [AU]   from [1]
```

### 8.3 Step 2: segments and segment loads

Split the session into segments. Segment minutes must sum to `duration_min`.

- Minutes stated by the athlete are used as given.
- A resistance block without stated minutes gets `MIN_PER_SET = 3` minutes per set
  (**set by us, not validated**; it stands for one set plus its rest).
- Remaining minutes are divided equally among the segments without stated minutes
  (**set by us**).
- If the stated and defaulted minutes exceed `duration_min`, scale all defaulted minutes down
  proportionally; if stated minutes alone exceed it, trust `duration_min` and scale all.

```
raw_s  = minutes_s x rpe_s
load_s = L x raw_s / sum over segments of raw_s      [AU]
```

So segment loads always sum to L. With one RPE for the whole session this reduces to
`load_s = minutes_s x session_rpe`.

**Resistance block: split between exercises by hard sets.** Within a resistance block the
block's load is shared between exercises in proportion to hard sets, not to kilograms:

```
h(set) = 1.0  if RIR <= 3 or set RPE >= 7 or the athlete describes it as hard / to failure
         0.5  if RIR 4-5 or set RPE 5-6 or described as easy / moderate
         0.25 if RIR >= 6 or set RPE <= 4 or a warm-up set
         1.0  if nothing is known (input factor 0.8)
H_e    = sum of h over the sets of exercise e
load_e = load_block x H_e / sum over exercises of H_e
```

- RPE to RIR: `RIR = 10 - set RPE` from [19].
- If `one_rm_kg` and `reps` are known and RIR is not: reps to failure
  `RTF = 30 x (one_rm_kg / kg - 1)` (Epley's equation rearranged; MEM, a standard formula),
  `RIR = RTF - reps`, floor 0.
- The three thresholds and the values 1.0 / 0.5 / 0.25 are **set by us, not validated**. Their
  direction follows [20] (sets nearer failure count for more); the dose-response literature
  counts sets taken near failure [14][15].
- Kilograms are not used to split a block, because volume load is not comparable between
  exercises (section 3.1). They are used in 8.7.

### 8.4 Step 3: involvement levels

For every segment, every region gets a level `I` in each of three tissue classes. The knowledge
base's nine load types map onto the classes as follows (**set by us**):

| Tissue class | KB load types | Meaning |
|---|---|---|
| `muscle` | muscular, neuromuscular | how hard the region's muscles work |
| `tendon` | tendon | high or repeated tension in the region's tendons |
| `joint_bone` | joint, impact, deceleration, rotational | compression, landing and braking at joints and bone |
| (none) | repetition | not a tissue class; it becomes the count modifier of 8.5 |
| (none) | metabolic | `whole_body` only; see 8.9 |

The involvement scale. Only these five values are allowed.

| Level | Muscle class: anchor | Tendon and joint/bone class: anchor | Numeric weight | Where the number comes from |
|---|---|---|---|---|
| 0 | not involved | no meaningful load | 0 | definition |
| 1 minor | stabiliser or brief contributor; EMG band 0-20% MVIC where data exist | loading index up to 0.25 (walking-like: walking is 0.106 patellar tendon, 0.042 patellofemoral) | 0.25 | bands from [17]; index from [2][3][4]; the weight 0.25 is **set by us** |
| 2 secondary | synergist; an "indirect" set; EMG band 21-40% | loading index above 0.25 up to 0.50 (body-weight full squat 0.428; patellofemoral running 0.350) | 0.5 | **from [14]** for the muscle class (indirect set = 0.5); for the other classes the index itself |
| 3 major | works hard but is not the limiting muscle; EMG band 41-60% | loading index above 0.50 up to 0.75 (running 0.612, run-and-cut 0.725 patellar tendon; Achilles tier 3) | 0.75 | bands from [17]; the weight 0.75 is **set by us** |
| 4 primary | prime mover, a "direct" set; EMG band above 60% at working loads | loading index above 0.75 (one-leg decline squat patellofemoral 0.875; Achilles tier 4: single-leg hops) | 1.0 | **from [14]** for the muscle class (direct set = 1); for the other classes the index itself |

Notes on the scale:

- For the tendon and joint/bone classes the level is the published loading index rounded **up**
  to the next quarter. This is a mapping **set by us**; it replaces the papers' own tier
  cut-offs (which differ between papers) with one rule. The index is defined per repetition or
  step.
- For the muscle class the two anchored numbers are 1 and 0.5 [14]. The EMG bands only decide
  which level applies when a review reports the muscle for that exercise; they are not
  multipliers (section 3.3). Where the EMG band and the direct/indirect reading disagree, use
  the direct/indirect reading for 1.0 vs 0.5 and the EMG band only to move one step (to 0.75 or
  0.25).
- For a time-based sport activity the level describes the activity's dominant repeated action
  for that region (the step in running, the cut in a lateral drill, the serve in serve
  practice).

How the model chooses a level, in this order:

1. The activity is in the level table (below, and in time the knowledge base): use the table.
   Evidence level as listed there.
2. Not in the table, but a resistance exercise: the muscle whose joint action the exercise is
   built around is level 4; other muscles that move the load through the range are level 2;
   muscles that only hold position are level 1. Evidence level D.
3. Not in the table, another activity: use the levels of the closest table activity and say
   which. Evidence level C if the closest activity has level A or B data, otherwise D.
4. Nothing close: the activity is "unmapped"; it contributes to session load only.

Starter level table (to be reviewed; each cell is level x class, with its evidence level A-D as
defined in 8.10).

Resistance exercises, muscle class:

| Exercise | 1.0 | 0.75 | 0.5 | 0.25 | Basis |
|---|---|---|---|---|---|
| Back squat | quadriceps | hip_glutes | hip_adductors, lumbar | hamstrings, calves, trunk_obliques | gluteus maximus 60% mean, upper end of "high" [17] (B); quadriceps as prime mover [22] (B); others D |
| Conventional deadlift | hip_glutes, hamstrings, lumbar | | quadriceps, upper_back, forearm_wrist, hand | trunk_obliques | [16] at 1RM (B); grip and upper back D |
| Romanian / stiff-leg deadlift | hamstrings | lumbar, hip_glutes | forearm_wrist, hand, upper_back | quadriceps | [16] (B); quadriceps 6-14% (B) |
| Hip thrust | hip_glutes | | hamstrings | quadriceps, lumbar | [17] (B); others D |
| Lunge / split squat / step-up | hip_glutes, quadriceps | | hip_adductors, hamstrings | calves, trunk_obliques | [17] (B) for glutes; others D |
| Bench press | chest, upper_arm (triceps) | shoulder (front deltoid) | | forearm_wrist, upper_back | [18] (B) |
| Pull-up / chin-up | upper_back (lats), upper_arm (biceps) | | forearm_wrist, hand, shoulder | trunk_obliques, elbow | [21] (B, abstract); others D |

Resistance exercises, tendon and joint/bone class (body-weight values; 8.7 adjusts for added
load):

| Exercise | knee `tendon` | knee `joint_bone` | achilles `tendon` | Basis |
|---|---|---|---|---|
| Squat to 60 degrees | 0.25 (0.224) | 0.25 (0.226) | 0.25 | [3][4] (B); Achilles: squats in the lower tiers [2] (C) |
| Squat, full depth | 0.5 (0.428) | 0.5 (0.421) | 0.25 | [3][4] (B) |
| Lunge | 0.5 (0.471) | 0.75 (0.511) | 0.5 (tier 2) | [3][4] (B), [2] (B, secondary) |
| Bulgarian squat | 0.5 (0.406) | 0.5 (0.460) | 0.25 | [3][4] (B) |
| One-leg squat, full | 0.75 (0.580) | 0.75 (0.669) | 0.25 | [3][4] (B) |
| Countermovement jump, two legs | 0.75 (0.610) | 0.75 (0.563) | 0.75 | [3][4] (B); Achilles by analogy with drop jump (C) |
| Single-leg hops | 0.75 (0.57-0.71) | 0.5 (0.305 fast hops) | 1.0 (tier 4) | [3][4] (B), [2] (B, secondary) |

Running (steady, about 2.5 to 4.5 m/s):

| Region | muscle | tendon | joint_bone | Basis |
|---|---|---|---|---|
| calves | 1.0 | | | soleus and gastrocnemius the largest contributors to support and propulsion [11][12] (B) |
| quadriceps | 0.75 | | | largest contributor to braking and early-stance support [12]; with the calf about 75% of support impulse [11] (B) |
| hip_glutes | 0.75 | | | about half of peak support after contact, with adductor magnus [12] (B, one subject) |
| hamstrings | 0.5 (1.0 above about 7 m/s) | | | swing-phase force doubles from 7 to 9 m/s [11] (B) |
| hip_flexors | 0.5 (0.75 above about 7 m/s) | | | iliopsoas force rises with speed [11] (B) |
| hip_adductors | 0.25 | | | adductor magnus named with the glutes [12] (C) |
| shin | 0.25 | | 0.75 | tibialis anterior [12] (C); tibial compression 6-14 BW, far above ground reaction force [24]; no index exists, level **set by us** (D) |
| trunk_obliques, lumbar | 0.25 | | | D |
| achilles | | 0.75 | | tier 3 [2] (B, secondary) |
| knee | | 0.75 (0.612) | 0.5 (0.350) | [3][4] (B) |
| foot | | 0.5 | 0.5 | no data found (D) |
| ankle_foot | | | 0.5 | no data found (D) |

Arms and neck: 0 (arms contributed under 1% [12]).

Tennis (all muscle-class levels are D, expert-set, because no per-region data exist; tendon and
joint levels for the legs are by analogy with run-and-cut and run-and-stop, C):

| Region | Lateral / footwork drills with hitting | Serve practice |
|---|---|---|
| quadriceps, hip_glutes, hip_adductors, calves | muscle 0.75 | muscle 0.5 |
| hamstrings, lumbar, trunk_obliques | muscle 0.5 | muscle 0.75 (trunk, lumbar), 0.25 (hamstrings) |
| shoulder | muscle 0.5 | muscle 1.0, tendon 0.75, joint_bone 0.75 |
| upper_arm, forearm_wrist | muscle 0.5 | muscle 0.75 |
| elbow | joint_bone 0.25 | joint_bone 0.75 |
| knee | tendon 0.75 (run-and-cut 0.725), joint_bone 0.5 (run-and-cut 0.463) | tendon 0.5, joint_bone 0.25 |
| achilles | tendon 0.75 (running tier 3) | tendon 0.5 |
| ankle_foot, foot | joint_bone 0.5 | joint_bone 0.25 |

The current knowledge base holds 80 activities with weights in steps of 0.2. Converting it to
this scale is a review task for the knowledge curator and a sport scientist, not something this
brief does.

### 8.5 Step 4: count modifier

When the athlete gives a count for an action that the level table ties to a region and class
(the table marks the pair with a `count_key`, for example `serves` on shoulder and elbow in a
tennis match), the value for that pair is scaled:

```
c = clamp(N_reported / N_expected, 0.5, 2.0)        clamp limits set by us, not validated
c = 1.0 when no count is reported
```

`N_expected` is the count the level was written for:

| Count | N_expected | Label |
|---|---|---|
| serves, tennis match | 40 per set | set by us (earlier brief; Australian Open medians are 134 per match for men, 75 for women) |
| serves, serve practice | 5 per minute | from the earlier brief (72.5 serves in a 10-15 minute block) |
| jumps, volleyball match | 50 per hour (middle), 77 (setter), 32 (outside); 50 if position unknown | from [33] (seven players) |
| jumps, basketball game | 49 per game (midpoint of 42 and 56) | from [35], secondary |
| steps, running | 170 steps per minute x minutes | set by us (a common cadence; individual range is wide) |
| arm cycles, swimming | 360 per km per shoulder | set by us from 8-10 strokes per 25 m [37] |
| pitches, throws, golf balls | none | no expected value; no modifier; the count is shown as a count |

The modifier is linear and clamped because nothing supports a specific curve; the clamp stops one
reported number from moving a value by more than a factor of two.

For running, distance does not change the step count (steps come from minutes and cadence); it
gives speed, and speed selects the row variant in the level table (hamstrings and hip flexors
above about 7 m/s).

### 8.6 Step 5: region values (own scale, not normalised shares)

```
class_value[r][k] = sum over segments s of load_s x I[s][r][k] x c[s][r][k]      [AU]
region_value[r]   = max over the three classes k of class_value[r][k]            [AU]
relative[r]       = region_value[r] / L
```

**Own scale, not shares that sum to 100%.** Reasons:

1. With normalised shares, adding bench press to a leg session would lower the quadriceps value
   although the legs did the same work. Mechanical load on a tissue does not depend on what
   other tissues did [26].
2. Differential RPE, the nearest published construct, rates each area on its own 0-10 scale and
   multiplies each by the full session duration [6][8].
3. The knowledge base already works this way (LOAD_MODEL section 12.2: weights are not
   normalised across regions).

**Maximum over classes, not the sum.** Today a region's total is the sum over its load types
(LOAD_MODEL section 6.9), so a region with three load types can reach three times the value of a
region with one, for the same minutes. Taking the largest class keeps every region on one scale
and gives a check a program can run: `region_value[r] <= 2 x L` always, and `<= L` when no count
modifier is above 1. This is a change from the current engine and is **set by us**; the three
class values are all kept and shown.

What the number means, in words suitable for the app: "an estimate of how much of this session's
load involved this body area, in the same units as session load". It is not a force.

### 8.7 External load and physical side-values

These are kept **beside** the AU values, in their own units, and only when the inputs exist.

Resistance exercise, per muscle region (unit: sets):

```
fractional_sets[r] = sum over exercises of H_e x (1.0 if I_muscle = 1.0 or 0.75,
                                                  0.5 if I_muscle = 0.5,
                                                  0   otherwise)
```

This is the fractional method of [14] (1 and 0.5 from the source; treating level 0.75 as direct
and 0.25 as zero is **set by us**). It is the one per-muscle quantity in this document that has
been tested against training outcomes.

Volume load per exercise (unit: kg): `sets x reps x kg`, shown per exercise, never summed across
exercises and never converted to AU.

Tendon and joint cycles (unit: BW.cycles per side), when a count and a published peak exist:

```
cycles_load[structure] = N x peak_BW[structure][action] x ext
ext = (body_mass_kg + kg) / body_mass_kg   for loaded squats, lunges and step-ups, capped at 2.0
ext = 1                                    otherwise
```

| Structure | Action | peak_BW | Source |
|---|---|---|---|
| Patellar tendon | running step 4.8; full squat rep 3.4; lunge 3.3; countermovement jump 4.3; drop landing 3.9; run-and-cut 5.5 | [3] |
| Patellofemoral joint | running step 5.4; full squat rep 4.5; lunge 5.1; countermovement jump 6.4; run-and-cut 7.1 | [4] |
| Achilles tendon | running step 8.2 at 2.68 m/s, 8.7 at 3.35 m/s, 10.1 at 4.47 m/s, linear interpolation between; walking step 4.5 | [10] |

- `ext` assumes knee load grows in proportion to the total weight carried. That is a
  simplification **set by us, not validated**; the source studies used body weight only. If
  `body_mass_kg` is unknown, no cycles value is computed for a loaded lift.
- For the Achilles tendon the tensiometry values [10] are used because the full table of [2]
  was not available; the inverse-dynamics value (5.2 BW) would give a number about 40% lower.
  The app must present these as "counts weighted by a published average", not as the athlete's
  tendon force.
- The sum is linear. Fatigue research suggests larger loads count for much more than a linear
  sum gives them (section 4.3); the peak is therefore shown next to the sum.

Counts with no published per-action load (serves, pitches, golf balls, swim metres): shown as the
count itself.

### 8.8 Step 6: muscles and tendons within a region

The existing method (LOAD_MODEL section 13) shares a region's total between its structures by
`base_share x emphasis`. Proposed changes:

1. **Split by class.** Muscles share the region's `muscle` class value. Tendons, fascia and
   ligaments share the `tendon` class value (and, where the region has no tendon value, the
   `joint_bone` value). A muscle is then never ranked against a tendon inside a sum.
2. **Emphasis uses the same five levels** instead of 0.5 / 1.5 / 2.0:

```
e[s][m]       = level of muscle m in the exercise or action (0.25, 0.5, 0.75 or 1.0);
                1.0 for every muscle when nothing is known
share[s][m]   = base_share[m] x e[s][m] / sum over the region's muscles of base_share x e
value[m]      = sum over segments of class_value contribution x share[s][m]
```

   A muscle named as a prime mover in the level table's basis gets 1.0; the region's other
   muscles get 0.25 when the source shows them clearly lower (rectus femoris in deadlifts [16]),
   otherwise 0.5. **Set by us.**
3. `base_share` stays proportional to muscle volume (KB 0.6.0). Physiological cross-sectional
   area would be the better basis, because maximal force scales with it and not with volume
   (MEM; no source read in this session). Label unchanged: expert estimate.
4. A region with one tendon gives it the whole tendon value (Achilles). In the knee region the
   patellar tendon takes the tendon class value and the quadriceps tendon the same value
   (they are in series; **set by us**) instead of a 0.4 / 0.3 split.
5. Structure confidence stays region confidence x 0.5 (LOAD_MODEL section 13.5).

The evidence does not support any within-region split (sections 3.3, 7). This step orders the
structures of a region plausibly; it measures nothing.

### 8.9 Whole body

`whole_body` keeps session load L as its value. When RPE is missing and the activity is in the
Compendium, a separate systemic figure can be shown: `MET x minutes` (MET-minutes) and, with body
mass, `kcal = MET x body_mass_kg x hours` [9]. It is a group-average energy figure and is never
mixed with AU.

### 8.10 Ranking

1. Sort regions by `region_value` descending; break exact ties by region id.
2. Group them: a region joins the current group if `10 x value >= 9 x (the group's top value)`
   (integer comparison, to avoid rounding effects); otherwise it starts a new group. Regions in
   one group share a rank. The 10% width is **set by us, not validated**; it is far narrower
   than the real uncertainty, so groups are a minimum of honesty, not a statement of it.
3. Band each region against the session's top region: at or above 2/3 of the top value "higher",
   1/3 to 2/3 "middle", below 1/3 "lower" (**set by us**; three bands were the first brief's
   recommendation).
4. Structures are ranked only inside their own region and class. Across regions their values
   also reflect how finely the anatomy model divides each region (LOAD_MODEL section 13.9).
5. Regions with value 0 are not ranked.

### 8.11 Confidence

Evidence level of each level-table cell:

| Level | Meaning | Confidence |
|---|---|---|
| A | The athlete reported a count and a published per-action load exists for this structure and action (applies to the physical side-values of 8.7) | 0.8 |
| B | A published group measurement classifies this exact exercise or activity for this region (loading index, simulation study, EMG review, fractional-set convention) | 0.6 |
| C | By analogy with a measured exercise or activity, named in the table | 0.4 |
| D | Expert-set; no data found | 0.3 |

All four values are **set by us, not validated**. D is at 0.3 and A below 1.0 because nothing
here is measured on the athlete.

```
evidence[r]   = value-weighted mean over the contributions to region_value[r] of the
                confidence of the cell each came from
input_factor  = product of:  0.8 if session RPE was defaulted
                             0.8 if any segment's minutes were defaulted
                             0.8 if set effort was unknown for a resistance block
                             0.8 if body mass was needed and assumed (side-values only)
                             0.7 if logged 24-72 h after the session, 0.5 if later
confidence[r] = parser_confidence x evidence[r] x input_factor
structure     = confidence[r] x 0.5
source        = ai_estimated
```

The 0.8 factors follow the existing engine (LOAD_MODEL section 4); 0.7 and 0.5 follow the recall
tiers of the follow-up brief (72-hour recall has a typical error of 35%); all are **set by us**.

Confidence here is an ordering of how well supported a number is. It is not a probability and it
has not been calibrated against anything.

### 8.12 Checks a program can run on the model's output

1. Segment minutes sum to `duration_min` (tolerance 0.01).
2. Segment loads sum to L; exercise loads sum to their block's load.
3. Every level is one of 0, 0.25, 0.5, 0.75, 1.0 and has an evidence level and, for A-C, a
   source id from the level table.
4. Every count modifier is in [0.5, 2.0] and equals 1.0 when no count was reported.
5. Recompute every class value, region value, fractional set, cycles value, share and
   confidence from the stated inputs; reject or overwrite on mismatch.
6. `region_value <= 2 x L`; structures of a class sum to the class value.
7. The ranking follows 8.10 exactly.
8. A level that differs from the level table for a known activity is an error; a level for an
   activity not in the table must carry level C or D and the name of the reference activity.
9. The text shown to the athlete passes `backend/app/safety/language.py`.

Checks 1-7 make the arithmetic verifiable. Check 8 is the only control on the part the model
actually decides, which is why the level table should grow and free classification should
shrink.

### 8.13 Wording for the app

Use: "estimated", "estimate of how much this session involved ...", "based on published averages
and expert estimates, not measured on you", "counted" vs "estimated" for counts, "how well
supported" for confidence. Show the three bands by default and the AU value on request. Do not
describe any value as high or low for the athlete's body, and do not attach any statement about
what the value may lead to.

---

## 9. Worked examples

Parser confidence is taken as 0.9 in all three.

### Example 1: "90 min on clay, side to side drills, then 3x8 squats at 60 kg, felt 7/10"

Inputs: duration 90, session RPE 7, body mass unknown. No counts. No set effort given.

Step 1. `L = 90 x 7 = 630 AU`.

Step 2. Squat block: 3 sets x 3 min = 9 min (defaulted). Tennis drills: 90 - 9 = 81 min.
`load_tennis = 81 x 7 = 567`; `load_squat = 9 x 7 = 63`; sum 630. One exercise in the block, so
it takes the block's 63 AU (hard sets: 3 x 1.0, effort unknown, input factor 0.8).

Step 3. Levels from the table: lateral drills with hitting (tennis table), back squat at full
depth.

Step 4. No counts: every modifier 1.0.

Step 5.

| Region | Class | Tennis 567 x I | Squat 63 x I | Class value | Region value |
|---|---|---|---|---|---|
| quadriceps | muscle | x 0.75 = 425.25 | x 1.0 = 63.00 | 488.25 | **488.25** |
| hip_glutes | muscle | 425.25 | x 0.75 = 47.25 | 472.50 | **472.50** |
| hip_adductors | muscle | 425.25 | x 0.5 = 31.50 | 456.75 | **456.75** |
| knee | tendon | x 0.75 = 425.25 | x 0.5 = 31.50 | 456.75 | **456.75** |
| knee | joint_bone | x 0.5 = 283.50 | x 0.5 = 31.50 | 315.00 | |
| calves | muscle | 425.25 | x 0.25 = 15.75 | 441.00 | **441.00** |
| achilles | tendon | x 0.75 = 425.25 | x 0.25 = 15.75 | 441.00 | **441.00** |
| lumbar | muscle | x 0.5 = 283.50 | x 0.5 = 31.50 | 315.00 | **315.00** |
| hamstrings | muscle | 283.50 | x 0.25 = 15.75 | 299.25 | **299.25** |
| trunk_obliques | muscle | 283.50 | 15.75 | 299.25 | **299.25** |
| shoulder, upper_arm, forearm_wrist | muscle | 283.50 | 0 | 283.50 | **283.50** |
| ankle_foot, foot | joint_bone | 283.50 | 0 | 283.50 | **283.50** |
| elbow | joint_bone | x 0.25 = 141.75 | 0 | 141.75 | **141.75** |

Ranking (8.10). Group 1 (at least 0.9 x 488.25 = 439.43): quadriceps, hip_glutes, hip_adductors,
knee, calves, achilles. Group 2 (top 315.00, at least 283.50): lumbar, hamstrings,
trunk_obliques, shoulder, upper_arm, forearm_wrist, ankle_foot, foot. Group 3: elbow. Bands
against 488.25: everything at or above 325.5 is "higher" (group 1); 162.75 to 325.5 "middle"
(group 2); elbow "lower".

Reading: the legs and the knee and Achilles tendons share first place and cannot be separated;
the squat block moved the quadriceps from 425 to 488 (13%), which is inside one group.

Side-values (8.7). Fractional sets: quadriceps 3 (level 1.0), hip_glutes 3 (0.75 counts as
direct), hip_adductors 1.5, lumbar 1.5. Volume load: 3 x 8 x 60 = 1,440 kg for the squat.
Patellar-tendon cycles for the squat: body mass unknown, so not computed. If the athlete's
profile gave 70 kg: `ext = (70 + 60) / 70 = 1.857`, `24 x 3.4 x 1.857 = 151.5 BW.cycles` per
side, peak 6.3 BW. No cut or step count was given for the drills, so no cycles value for them.

Surface: clay. The existing surface modifier (LOAD_MODEL section 7) would apply unchanged to the
joint_bone class of the lower-limb regions; it is not recomputed here.

Confidence, quadriceps: contributions 425.25 at level D (0.3) and 63 at level B (0.6).
`evidence = (425.25 x 0.3 + 63 x 0.6) / 488.25 = 165.375 / 488.25 = 0.339`. Input factor:
block minutes defaulted 0.8, set effort unknown 0.8, so 0.64.
`confidence = 0.9 x 0.339 x 0.64 = 0.195`. Each quadriceps muscle: 0.098.

### Example 2: "10 km easy run, 55 min, RPE 5", body mass 68 kg

Step 1. `L = 55 x 5 = 275 AU`. One segment, load 275.

Speed: 10,000 m / 3,300 s = 3.03 m/s, so the standard running row applies (below 7 m/s).

Step 5 (levels from the running table; no count modifier, because steps follow from minutes):

| Region | Class | 275 x I | Region value |
|---|---|---|---|
| calves | muscle | x 1.0 = 275.00 | **275.00** |
| quadriceps | muscle | x 0.75 = 206.25 | **206.25** |
| hip_glutes | muscle | 206.25 | **206.25** |
| achilles | tendon | x 0.75 = 206.25 | **206.25** |
| knee | tendon | x 0.75 = 206.25 (joint_bone x 0.5 = 137.50) | **206.25** |
| shin | joint_bone | x 0.75 = 206.25 (muscle x 0.25 = 68.75) | **206.25** |
| hamstrings | muscle | x 0.5 = 137.50 | **137.50** |
| hip_flexors | muscle | 137.50 | **137.50** |
| foot | tendon | x 0.5 = 137.50 | **137.50** |
| ankle_foot | joint_bone | 137.50 | **137.50** |
| hip_adductors, trunk_obliques, lumbar | muscle | x 0.25 = 68.75 | **68.75** |

Ranking: group 1 calves (275.00; the next value 206.25 is below 247.5); group 2 quadriceps,
hip_glutes, achilles, knee, shin; group 3 hamstrings, hip_flexors, foot, ankle_foot; group 4
hip_adductors, trunk_obliques, lumbar. Bands against 275: at or above 183.3 "higher" (groups 1
and 2), 91.7 to 183.3 "middle" (group 3), below "lower" (group 4).

Side-values. Steps per leg: `170 x 55 / 2 = 4,675` (467.5 per km; cadence defaulted).

- Achilles tendon: peak at 3.03 m/s by interpolation between 8.2 (2.68 m/s) and 8.7 (3.35 m/s):
  `8.2 + (3.03 - 2.68) / (3.35 - 2.68) x 0.5 = 8.46 BW`. `4,675 x 8.46 = 39,551 BW.cycles` per
  side. With the inverse-dynamics value of 5.2 BW the same run gives 24,310: the choice of
  source changes the number by 63%.
- Patellar tendon: `4,675 x 4.8 = 22,440 BW.cycles`, peak 4.8 BW.
- Patellofemoral joint: `4,675 x 5.4 = 25,245 BW.cycles`, peak 5.4 BW.

In the app these would read, for example, "about 4,700 steps per leg (estimated from 55 min at a
typical cadence); a published average for the Achilles tendon in running at this speed is about
8.5 body weights per step".

Confidence: calves, level B, no input penalties: `0.9 x 0.6 x 1.0 = 0.54`. Shin (level D for the
joint_bone cell): `0.9 x 0.3 = 0.27`. The cycles values would be level A (0.8) if steps were
counted by a watch; here cadence is assumed, so 0.8 x 0.8: `0.9 x 0.8 x 0.8 = 0.58`, and they
inherit the method disagreement shown above.

### Example 3: "Gym 45 min, RPE 6: bench 4x6 at 80 kg (max is 100), pull-ups 3x8 to failure, 2x12 easy curls"

Step 1. `L = 45 x 6 = 270 AU`. One resistance block with stated minutes (45), load 270.

Step 2, hard sets.

- Bench: `RTF = 30 x (100 / 80 - 1) = 7.5`; `RIR = 7.5 - 6 = 1.5`, which is 3 or less, so
  h = 1.0; `H = 4`.
- Pull-ups to failure: h = 1.0; `H = 3`.
- Curls, "easy": h = 0.5; `H = 1`.
- Total 8. `load_bench = 270 x 4/8 = 135.00`; `load_pullup = 270 x 3/8 = 101.25`;
  `load_curl = 270 x 1/8 = 33.75`; sum 270.

Step 3. Bench and pull-up from the table. Curl is not in the table: rule 2 gives upper_arm 1.0
(elbow flexion is the exercise), forearm_wrist 0.5, elbow 0.5 (brachioradialis sits in the
`elbow` region in the knowledge base), hand 0.25; evidence D.

Step 5 (muscle class only; no tendon or joint cells in the table for these lifts):

| Region | Bench 135 x I | Pull-up 101.25 x I | Curl 33.75 x I | Region value |
|---|---|---|---|---|
| upper_arm | x 1.0 = 135.00 | x 1.0 = 101.25 | x 1.0 = 33.75 | **270.00** |
| shoulder | x 0.75 = 101.25 | x 0.5 = 50.63 | 0 | **151.88** |
| chest | x 1.0 = 135.00 | 0 | 0 | **135.00** |
| upper_back | x 0.25 = 33.75 | x 1.0 = 101.25 | 0 | **135.00** |
| forearm_wrist | x 0.25 = 33.75 | x 0.5 = 50.63 | x 0.5 = 16.88 | **101.25** |
| hand | 0 | x 0.5 = 50.63 | x 0.25 = 8.44 | **59.06** |
| elbow | 0 | x 0.25 = 25.31 | x 0.5 = 16.88 | **42.19** |
| trunk_obliques | 0 | x 0.25 = 25.31 | 0 | **25.31** |

Ranking: group 1 upper_arm (270.00); group 2 shoulder (151.88; its threshold is
0.9 x 151.875 = 136.69, and chest and upper_back at 135.00 fall just below it); group 3 chest,
upper_back; group 4 forearm_wrist; group 5 hand; group 6 elbow; group 7 trunk_obliques. Bands against 270: upper_arm "higher"; shoulder, chest,
upper_back, forearm_wrist "middle" (90 to 180); the rest "lower".

The upper arm equals the whole session load because every exercise had an upper-arm prime mover.
That is the region rule working as intended, and it shows why the split in the next step matters
here: the bench used the triceps and the other two the elbow flexors.

Fractional sets (8.7): upper_arm 4 + 3 + 1 = 8; chest 4; upper_back 3 (bench at 0.25 counts 0);
shoulder 4 (bench, 0.75 counts as direct) + 1.5 (pull-up, 0.5) = 5.5; forearm_wrist 1.5 + 0.5 =
2.0. Split by muscle group inside the upper arm they are: triceps 4, elbow flexors 4. Volume
load: bench 4 x 6 x 80 = 1,920 kg; curls and pull-ups not computable without the load.

Step 6, upper-arm muscles. Base shares (KB 0.6.0): biceps long head 0.1606, biceps short head
0.1245, brachialis 0.1290, coracobrachialis 0.0355, triceps long 0.2241, lateral 0.2185, medial
0.1078. Bench: triceps heads e = 1.0, the others 0.25. Pull-up and curl: biceps heads and
brachialis 1.0, the others 0.25.

- Bench (135.00): weights are triceps 0.2241 + 0.2185 + 0.1078 = 0.5504 and the others
  0.25 x 0.4496 = 0.1124; sum 0.6628. Triceps long `135 x 0.2241 / 0.6628 = 45.64`, lateral
  44.50, medial 21.96; biceps long `135 x 0.04015 / 0.6628 = 8.18`, short 6.34, brachialis 6.57,
  coracobrachialis 1.81.
- Pull-up and curl (135.00 together): weights are flexors 0.1606 + 0.1245 + 0.1290 = 0.4141 and
  the others 0.25 x 0.5859 = 0.1465; sum 0.5606. Biceps long 38.68, short 29.98, brachialis
  31.07; triceps long 13.49, lateral 13.16, medial 6.49; coracobrachialis 2.14.

| Structure | Value (AU) |
|---|---|
| triceps, long head | 59.13 |
| triceps, lateral head | 57.66 |
| biceps, long head | 46.86 |
| brachialis | 37.64 |
| biceps, short head | 36.32 |
| triceps, medial head | 28.45 |
| coracobrachialis | 3.95 |
| sum | 270.01 (270.00 before rounding) |

Confidence, upper_arm: bench B (0.6) x 135, pull-up B (0.6) x 101.25, curl D (0.3) x 33.75:
`(81 + 60.75 + 10.125) / 270 = 0.5625`. No input penalties. `0.9 x 0.5625 = 0.506`; each
upper-arm muscle 0.253.

### A count modifier in one line

Tennis match, 3 sets, 120 min, RPE 8, "about 150 serves": `L = 960`. Expected serves
3 x 40 = 120; `c = 150 / 120 = 1.25`. If the match table gives shoulder tendon 0.75 with
`count_key: serves`, the shoulder tendon value is `960 x 0.75 x 1.25 = 900` instead of 720, and
the app also shows "150 serves (as reported)".

---

## 10. Weakest points

1. **The scale is coarse and the ranking shows it.** Four non-zero levels give many ties (six
   regions share first place in example 1). Finer levels would look more precise without being
   so.
2. **Most of the level table is expert-set (D).** Published data cover the knee and Achilles
   tendons, the patellofemoral joint, the leg muscles in running and the prime movers of about
   ten lifts. Every upper-limb, trunk and sport-specific level, including all of tennis, is an
   expert estimate. The rule set makes that visible; it does not fix it.
3. **Time-based regions and the splitting of session load.** `load_s x I` assumes local exertion
   scales with session RPE and minutes. dRPE studies show the relation changes with session type
   [6]; no study validates inferring it.
4. **A resistance block is small on a minutes scale.** Three hard sets of squats count for 63 AU
   beside 567 AU of drills. Whether that is right is unknown; `MIN_PER_SET = 3` is an invented
   constant that directly sets it.
5. **Maximum over classes** hides a region that is loaded in two ways at once; the sum
   (current engine) double-counts minutes. Neither is validated.
6. **Loading indices were measured at body weight, in healthy young adults, with judgment
   weights**, and the Achilles table was not read in full. The `ext` factor for added load is a
   guess.
7. **BW.cycles depends on which lab's method is used** (63% difference for the Achilles tendon
   in example 2) and is linear where tissue fatigue is not.
8. **The muscle split inside a region has no evidence behind it** (unchanged from LOAD_MODEL
   section 13).
9. **Confidence values are orderings, not calibrated probabilities.**
10. **No one has measured how well an AI model follows such rules from text**, or how far its
    region estimates agree with anything observable. Before the output is presented with any
    weight, Zamor should measure at least: (a) repeatability, the same description run several
    times; (b) agreement of the model's levels with the level table on held-out activities;
    (c) agreement of region ranks with the athlete's own differential ratings (legs / upper
    body), which cost two taps and are the only published per-area measure that can be collected
    in an app [6][7][8].
11. **Sources not read in full**: Baxter 2021, Pelland 2026, McLaren 2017, Weston 2015, Edwards
    2018, Kalkhoven 2021 and all tennis and throwing kinetics papers were seen as abstracts or
    search summaries. Tennis serve torques, Edwards' exponents and Pelland's direct/indirect
    assignment per exercise should be read before any of them is relied on.

---

## References

Access labels: FT full text read; FT partial (first ~100,000 characters, or tables as images
not read); AB abstract only; SS search summary or secondary source only.

1. Foster C, Florhaug JA, Franklin J, et al. A new approach to monitoring exercise training.
   J Strength Cond Res. 2001;15(1):109-115. AB (via earlier briefs).
2. Baxter JR, Corrigan P, Hullfish TJ, O'Rourke P, Silbernagel KG. Exercise progression to
   incrementally load the Achilles tendon. Med Sci Sports Exerc. 2021;53(1):124-130.
   doi:10.1249/MSS.0000000000002459. AB (Europe PMC record); index weights, tiers and
   walking/running values from secondary summaries
   (https://www.physiotutors.com/research/incrementally-load-the-achilles-tendon and a newspaper
   report). Not open access.
3. Scattone Silva R, Song K, Hullfish TJ, Sprague A, Silbernagel KG, Baxter JR. Patellar tendon
   load progression during rehabilitation exercises: implications for the treatment of patellar
   tendon injuries. Med Sci Sports Exerc. 2024;56(3):545-552.
   https://pmc.ncbi.nlm.nih.gov/articles/PMC10925836/ . FT. (Author list and pages from memory
   of the record; check.)
4. Song K, Scattone Silva R, Hullfish TJ, Silbernagel KG, Baxter JR. Patellofemoral joint loading
   progression across 35 weightbearing rehabilitation exercises and activities of daily living.
   Am J Sports Med. 2023. doi:10.1177/03635465231175160.
   https://pmc.ncbi.nlm.nih.gov/articles/PMC10315869/ . FT (index values for 29 exercises are in
   a figure; computed here from the table).
5. Haddad M, Stylianides G, Djaoui L, Dellal A, Chamari K. Session-RPE method for training load
   monitoring: validity, ecological usefulness, and influencing factors. Front Neurosci.
   2017;11:612. doi:10.3389/fnins.2017.00612. FT partial.
6. McLaren SJ, Smith A, Spears IR, Weston M. A detailed quantification of differential ratings of
   perceived exertion during team-sport training. J Sci Med Sport. 2017;20(3):290-295.
   https://research.tees.ac.uk/en/publications/a-detailed-quantification-of-differential-ratings-of-perceived-ex-3/ .
   AB/SS.
7. Weston M, Siegler J, Bahnert A, McBrien J, Lovell R. The application of differential ratings
   of perceived exertion to Australian Football League matches. J Sci Med Sport.
   2015;18(6):704-708.
   https://research.tees.ac.uk/en/publications/the-application-of-differential-ratings-of-perceived-exertion-to--3/ .
   AB/SS (differential ratings explained 76% of the variance in match RPE; within-player
   correlations with GPS measures r = 0.06-0.37).
8. Barrett S, McLaren S, Spears I, Ward P, Weston M. The influence of playing position and
   contextual factors on soccer players' match differential ratings of perceived exertion: a
   preliminary investigation. Sports (Basel). 2018;6(1):13. doi:10.3390/sports6010013.
   https://pmc.ncbi.nlm.nih.gov/articles/PMC5969182 . FT.
9. Herrmann SD, Willis EA, Ainsworth BE, et al. 2024 Adult Compendium of Physical Activities: a
   third update of the energy costs of human activities. J Sport Health Sci. 2024;13(1):6-12.
   doi:10.1016/j.jshs.2023.10.010. https://pmc.ncbi.nlm.nih.gov/articles/PMC10818145/ . FT.
   Tables: https://pacompendium.com/ (sports, running and conditioning pages read). The 2011
   edition (Ainsworth BE et al., Med Sci Sports Exerc 2011;43(8):1575-1581) was not opened; the
   2024 edition supersedes it.
10. Reiter AJ, et al. Achilles tendon loading during running estimated via shear wave
    tensiometry. Med Sci Sports Exerc. 2024. https://pmc.ncbi.nlm.nih.gov/articles/PMC11096059 .
    FT. (Exact title and author list to be confirmed from the record.)
11. Dorn TW, Schache AG, Pandy MG. Muscular strategy shift in human running: dependence of
    running speed on hip and ankle muscle performance. J Exp Biol. 2012;215(11):1944-1956.
    doi:10.1242/jeb.064527. FT partial (per-muscle table is an image; a correction notice
    exists and was not read).
12. Hamner SR, Seth A, Delp SL. Muscle contributions to propulsion and support during running.
    J Biomech. 2010;43(14):2709-2716. doi:10.1016/j.jbiomech.2010.06.025.
    https://pmc.ncbi.nlm.nih.gov/articles/PMC2973845 . FT.
13. McLaren SJ, Macpherson TW, Coutts AJ, Hurst C, Spears IR, Weston M. The relationships between
    internal and external measures of training load and intensity in team sports: a
    meta-analysis. Sports Med. 2018;48(3):641-658. doi:10.1007/s40279-017-0830-z. AB/SS.
14. Pelland JC, Remmert JF, Robinson ZP, Hinson SR, Zourdos MC. The resistance training dose
    response: meta-regressions exploring the effects of weekly volume and frequency on muscle
    hypertrophy and strength gains. Sports Med. 2026;56(2):481-505.
    doi:10.1007/s40279-025-02344-w (preprint: SportRxiv 2024,
    https://sportrxiv.org/index.php/server/preprint/view/460). AB (Europe PMC record). The
    preprint and the journal page could not be opened. A companion preprint on per-session
    volume (https://sportrxiv.org/index.php/server/preprint/view/537) was seen as SS only.
15. Schoenfeld BJ, Ogborn D, Krieger JW. Dose-response relationship between weekly resistance
    training volume and increases in muscle mass: a systematic review and meta-analysis.
    J Sports Sci. 2017;35(11):1073-1082. doi:10.1080/02640414.2016.1210197. AB/SS.
16. Martin-Fuentes I, Oliva-Lozano JM, Muyor JM. Electromyographic activity in deadlift exercise
    and its variants. A systematic review. PLoS One. 2020;15(2):e0229507.
    doi:10.1371/journal.pone.0229507. FT partial. Individual studies (Andersen 2018, Escamilla
    2002, Iversen 2017, Bourne 2017) are quoted as tabulated in the review.
17. Neto WK, Soares EG, Vieira TL, et al. Gluteus maximus activation during common strength and
    hypertrophy exercises: a systematic review. J Sports Sci Med. 2020;19(1):195-203.
    https://pmc.ncbi.nlm.nih.gov/articles/PMC7039033 . FT.
18. Stastny P, Golas A, Blazek D, et al. A systematic review of surface electromyography analyses
    of the bench press movement task. PLoS One. 2017;12(2):e0171632.
    doi:10.1371/journal.pone.0171632. FT. Individual studies (Calatayud 2015, 2016; Snyder and
    Fry 2012) are quoted as tabulated in the review.
19. Zourdos MC, Klemp A, Dolan C, et al. Novel resistance training-specific rating of perceived
    exertion scale measuring repetitions in reserve. J Strength Cond Res. 2016;30(1):267-275.
    AB/SS.
20. Robinson ZP, Pelland JC, Remmert JF, et al. Exploring the dose-response relationship between
    estimated resistance training proximity to failure, strength gain, and muscle hypertrophy: a
    series of meta-regressions. Sports Med. 2024;54(9). doi:10.1007/s40279-024-02069-2. AB/SS.
21. Youdas JW, Amundson CL, Cicero KS, et al. Surface electromyographic activation patterns and
    elbow joint motion during a pull-up, chin-up, or Perfect-Pullup rotational exercise.
    J Strength Cond Res. 2010;24(12):3404-3414. https://pubmed.ncbi.nlm.nih.gov/21068680/ .
    AB/SS.
22. Escamilla RF. Knee biomechanics of the dynamic squat exercise. Med Sci Sports Exerc.
    2001;33(1):127-141. doi:10.1097/00005768-200101000-00020. AB.
23. Vigotsky AD, Halperin I, Lehman GJ, Trajano GS, Vieira TM. Interpreting signal amplitudes in
    surface electromyography studies in sport and rehabilitation sciences. Front Physiol.
    2018;8:985. doi:10.3389/fphys.2017.00985. FT partial.
24. Matijevich ES, Branscombe LM, Scott LR, Zelik KE. Ground reaction force metrics are not
    strongly correlated with tibial bone load when running across speeds and slopes:
    implications for science, sport and wearable tech. PLoS One. 2019;14(1):e0210000.
    doi:10.1371/journal.pone.0210000. FT partial.
25. Edwards WB. Modeling overuse injuries in sport as a mechanical fatigue phenomenon. Exerc
    Sport Sci Rev. 2018;46(4):224-231. doi:10.1249/JES.0000000000000163. AB/SS.
26. Kalkhoven JT, Watsford ML, Coutts AJ, Edwards WB, Impellizzeri FM. Training load and injury:
    causal pathways and future directions. Sports Med. 2021;51(6):1137-1150.
    doi:10.1007/s40279-020-01413-6. AB (also cited in the first brief).
27. Fernandez J, Mendez-Villanueva A, Pluim BM. Intensity of tennis match play. Br J Sports Med.
    2006;40(5):387-391. SS.
28. Pluim BM, Jansen MGT, Williamson S, et al. Physical demands of tennis across the different
    court surfaces, performance levels and sexes: a systematic review with meta-analysis. Sports
    Med. 2023;53:807-836. doi:10.1007/s40279-022-01807-8. SS.
29. Elliott B, Fleisig G, Nicholls R, Escamilla R. Technique effects on upper limb loading in the
    tennis serve. J Sci Med Sport. 2003;6(1):76-87. doi:10.1016/S1440-2440(03)80011-7. SS.
30. Martin C, Bideau B, Ropars M, Delamarche P, Kulpa R. Upper limb joint kinetic analysis during
    tennis serve: assessment of competitive level on efficiency and injury risks. Scand J Med Sci
    Sports. 2014;24(4):700-707. doi:10.1111/sms.12043. AB/SS.
31. Escamilla RF, Andrews JR. Shoulder muscle recruitment patterns and related biomechanics
    during upper extremity sports. Sports Med. 2009;39(7):569-590. SS (a review snippet; also
    cited in LOAD_MODEL section 12.3).
32. Fleisig GS, Andrews JR, Dillman CJ, Escamilla RF. Kinetics of baseball pitching with
    implications about injury mechanisms. Am J Sports Med. 1995;23(2):233-239.
    doi:10.1177/036354659502300218. AB/SS.
33. Lima RF, Palao JM, Clemente FM. Jump performance during official matches in elite volleyball
    players: a pilot study. J Hum Kinet. 2019;67:259-269.
    https://pmc.ncbi.nlm.nih.gov/articles/PMC6714353 . FT. (Title from memory of the record;
    the paper's own totals are inconsistent: 1,599 vs 1,496 jumps.) Skazalski C, Whiteley R,
    Bahr R. High jump demands in professional volleyball. Scand J Med Sci Sports. 2018.
    doi:10.1111/sms.13255: SS only.
34. Search summary of volleyball landing studies (spike 3.6-3.7 BW, block 2.8 BW); individual
    papers not identified. SS.
35. Systematic review of basketball demands citing 42 and 56 jumps per game,
    https://pmc.ncbi.nlm.nih.gov/articles/PMC8117963 (not opened). SS.
36. Harper DJ, Carling C, Kiely J. High-intensity acceleration and deceleration demands in elite
    team sports competitive match play: a systematic review and meta-analysis of observational
    studies. Sports Med. 2019;49:1923-1947. doi:10.1007/s40279-019-01170-1. AB/SS.
37. Secondary sources on swimming shoulder revolutions, for example
    https://pmc.ncbi.nlm.nih.gov/articles/PMC4000476 (not opened). SS.
38. Golf lumbar loading: review at https://pmc.ncbi.nlm.nih.gov/articles/PMC4335481 and
    https://pubmed.ncbi.nlm.nih.gov/22900401/ (neither opened). SS.
39. Hevy, "How many sets" guide and feature page,
    https://www.hevyapp.com/features/sets-per-muscle-group-per-week/ . SS.
40. Fitbod help centre, "Muscle Recovery",
    https://help.fitbod.me/hc/en-us/articles/360006269014-Muscle-Recovery , and
    https://fitbod.me/blog/muscle-recovery/ . SS.
41. Fregly BJ, Besier TF, Lloyd DG, et al. Grand challenge competition to predict in vivo knee
    loads. J Orthop Res. 2012;30(4):503-513. https://pubmed.ncbi.nlm.nih.gov/22161745/ ; and
    later OpenSim validations (https://pmc.ncbi.nlm.nih.gov/articles/PMC4067494 ,
    doi:10.1007/s10439-025-03713-2). SS.
42. Uhlrich SD, Falisse A, Kidzinski L, et al. OpenCap: human movement dynamics from smartphone
    videos. PLoS Comput Biol. 2023;19(10):e1011462. doi:10.1371/journal.pcbi.1011462. SS.

Not found or not retrievable in this session: the full Baxter 2021 table; Pelland's full text
and per-exercise direct/indirect assignments; tennis serve joint torques in N.m; per-muscle peak
forces in running (Dorn's table); Edwards' fatigue exponents; any dRPE study in tennis; any
study of an AI model estimating training load or per-region load from text.
