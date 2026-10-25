# Zamor — product vision

*Recorded 2026-10-24 from the product owner's direction. This is the long-range picture that
`docs/ROADMAP.md` Phases 7–13 build toward. `docs/PRODUCT_SPEC.md` remains the spec for what is
built today; where the two differ, this document describes where we are going and the roadmap
says when.*

## One line

Zamor is the health world for athletes: one place where an athlete of any sport logs training in
plain language, sees how it loads their body, screens their movement, fuels, recovers, trains
their mind, competes, and grows a digital twin that reflects all of it, with coaches, physios and
parents brought in on the athlete's terms.

## Principles (unchanged from the spec, extended)

1. Natural language first; structure without friction.
2. Track effects, not just activities. Every number is explainable and carries a confidence and a
   source.
3. Evidence over false precision. Every value traces to a source or is labelled an estimate.
4. No medical or diagnostic claims, ever. "Estimated", "associated with", "worth reviewing".
5. Athlete owns the data. Private by default. Minors are users: nothing about a minor is visible to
   an adult without a guardian-controlled permission.
6. Consistency and recovery are rewarded. Volume never is.
7. Human override always. Coaches, physios and parents are invited by the athlete, never the
   reverse.
8. One cross-sport architecture; sport-specific depth is content and configuration, not forks.
9. Mobile first, offline first. The court has no signal.

## The world, by area

### Body and movement
- **Load and practice tracking for every sport** on one load model (Phase 7).
- **Movement screening**: guided recordings of standardised movements (overhead squat, shoulder
  rotation, hip hinge, trunk rotation, ankle dorsiflexion, hamstring reach), analysed on the phone
  with open-source pose estimation (MediaPipe Pose; Apple Vision as an alternative on iOS). Only
  joint angles leave the device, never video. Compared against published normative ranges and the
  athlete's own baseline. Output stays in safety language (Phase 9).
- **Strength and power testing** in the same camera flow: jump height, single-leg balance, agility
  timers.
- **Mobility and strength routines**, reviewed by a physio, offered as options next to a screen
  result ("worth working on"); never framed as treatment or tied to a named condition. Re-test
  every 4–6 weeks.
- **Technique capture per sport**: serve, pitch, swing, shot, through the same pose pipeline, for
  symmetry and sequencing feedback. Associations only.
- **Growth context for juniors**: maturation context shown alongside load as context, never as a
  tolerance or risk estimate; guardian-controlled.
- **Injury and rehab log**: the athlete or their physio records a return-to-play plan; the app
  shows logged load against that plan and never adjusts or recommends load.

### Recovery and mind
- **Sleep** as a first-class feature from wearables, with consistency and its relation to load.
- **Breathing and down-regulation** for pre-match nerves and post-match wind-down.
- **Meditation and mental skills**: guided sessions, visualisation, routines, pre-competition plans.
- **Mood and motivation** tracking; sustained low-mood patterns surfaced to the athlete as "worth
  talking to someone about", with crisis resources. Whether and how a guardian is informed for a
  minor is an open safeguarding decision for the product owner and counsel, recorded before
  Phase 12 starts; never automatic.
- **Menstrual cycle tracking** for female athletes with load and recovery context.

### Fuel
- **Nutrition** logged in natural language through the same parser, with a food database.
- **Hydration and heat**, especially outdoors and in tournaments.
- **Fuelling information around training**: general, non-individualised, reviewed by a sports
  dietitian; before, during, after the session just logged.
- **Supplement and medication log**, informational only (links to the WADA prohibited list); no
  dosing or interaction statements.
- **Grocery lists and simple recipes** for athletes and the parents feeding them.
- Hard rule: no body-shape scoring anywhere; eating-disorder safeguards, strongest for minors.

### Performance
- **Goals and seasons**: periodisation, taper into competition, off-season plans, checked against
  real load.
- **Competition calendar and results** across sports; rankings integrations where public APIs exist.
- **Video library** of the athlete's own clips tagged to sessions and matches.
- **Skill progressions and drill libraries** per sport.

### People
- **Teams and clubs** as first-class objects: rosters, shared schedules, team load dashboards,
  attendance.
- **Parent view** designed for parents: schedule, wellbeing signals, nothing invasive.
- **Find a coach, physio or training partner**, with vetting.
- **Activity feed, kudos, challenges and streaks** (the Strava layer) for every sport. Private by
  default; no live location; nothing about a minor visible to a stranger; guardian controls.

### The world
- **The digital twin is the centre.** The athlete's avatar reflects real data: regions glow with
  load, limitations show as what to work on, maturity grows with each log.
- **Progression and unlocks** tied to healthy behaviour (sleep consistency, recovery days, a
  completed screen), never to training more.
- **Clubs and arenas** as shared spaces where teams see each other's progress.

### Platform and trust
- **Native iOS and Android apps** (Capacitor wrapping the existing Next.js app; decision recorded
  below), with HealthKit and Health Connect, camera, offline sync, push.
- **Watch apps** for one-tap session start and RPE entry.
- **Wearables**: Apple Health, Health Connect, WHOOP, Garmin, Oura, Polar, Coros, Fitbit, Strava
  import.
- **Accessibility and languages**: screen readers, large text, Spanish and French first.
- **Safety by design**: the safety-language checker extended to nutrition, mental health and
  body-image content; crisis resources when mood data warrants.
- **Clinical and scientific advisory board**; every number traceable; validation published.
- **Data ownership**: export, deletion, opt-in anonymised research sharing. **Open API** for clubs
  and federations.

## Decisions recorded 2026-10-24

- **Launch the full product**, not a tennis-only beta. Tennis remains the first deep sport and the
  production deploy of the current build proceeds in parallel so the owner can use it.
- **Mobile stack: Capacitor** wrapping the existing Next.js frontend, with native plugins for
  camera, HealthKit, Health Connect and pose estimation. Easy to revisit before Phase 8 starts;
  React Native would mean rebuilding ~30 screens.
- **Virtual world = digital-twin-centred.** The owner has not yet described the world in detail; the
  default is the twin as hub with progression and club spaces, no 3D game environment. Revisit
  before Phase 14. The VITAL AI brief (merged below) now defines the world: virtual routes and
  World Challenges, an avatar body tied to measurements, the Recovery Garden and the Mirror.
- **Movement screening is guided, not free-form**, on-device, angles only, normative ranges plus
  personal baselines, values signed off by a physio or sport scientist before release.

## Open questions for the product owner
- What does the virtual world look like to you: avatars in a 3D space, a map of athletes and clubs,
  a game-like progression system, or something else?
- Which sports get tennis-level depth after tennis? (Default order: running, soccer, basketball,
  baseball/softball, swimming, golf, volleyball.)
- Advisory board: who are the first sport scientist and physio to sign off on the values?

## Additions from the VITAL AI concept brief (merged 2026-10-24)

The owner's "VITAL AI — Your intelligent body, sports and health universe" brief (11 pages,
October 2026) covers the same world with more detail in several areas. Everything below is now
part of the Zamor vision; where the two documents disagree, the open question is listed at the end.

### Gym coach (live workout and video review)
- **Live workout mode**: exercise recognition for supported moves, rep counting, approximate joint
  angles and depth, rep tempo, rest timer, entered resistance, set log. Training weight always comes
  from the user or compatible equipment, never from body pose.
- **Video review mode**: skeleton overlay, segmented repetitions, angle and speed charts, rep-to-rep
  and session-to-session comparison, short descriptions of visible differences.
- Pipeline: camera frames → pose landmarks → geometric kinematics → exercise-specific segmentation →
  measurements and plain-language feedback. Contextualise technique; no universal myths ("knees
  must never pass toes"); never precise individual injury predictions.

### Movement scan, in full
- **Four modes**: Quick Scan (3–5 min, repeatable checks), Full Body Scan (15–25 min baseline of
  major joints, balance, functional movements), Athlete Scan (sport-specific functional tests),
  Rehabilitation Scan (clinician-configured restricted movements and progress records).
- **Flow**: select test → position camera → check visibility → demo + 3 trials → estimate + QA →
  save + compare. Poor-quality trials are rejected, limitations recorded, valid results linked to the
  body map.
- **Inventory**: neck bending/rotation; shoulder flexion/abduction/rotation; elbow and wrist; spine
  forward/side bending; hip flexion/extension/abduction/rotation; knee flexion/extension;
  weight-bearing ankle dorsiflexion; bodyweight/overhead/single-leg squat, single-leg stance,
  sit-and-reach, jumps and landings.
- **Honest limits**: the camera can estimate active range of motion, 2D projected angles, visible
  alignment, tempo, rep counts, balance proxies and side-to-side differences under controlled
  conditions. It cannot measure passive tissue flexibility, muscle force or barbell weight, and
  cannot guarantee lab-grade 3D measurement from one camera. Rotation and small joints need special
  views or separate validation.
- **Mobility timeline**: current vs previous angles, side comparisons, synchronized video with pose
  overlays. Compare only compatible protocols, and only flag changes that exceed the known
  measurement uncertainty.
- **Validation plan**: a documented protocol per test (camera geometry, joints, repetitions,
  accepted and invalid conditions, permitted interpretation); benchmark against goniometer, IMU or
  motion capture, reporting mean absolute error, bias, repeatability and confidence; test across
  phones, angles, clothing, body types, lighting, occlusions and accessibility needs; reject
  unreliable estimates rather than invent precision; claim reliability only for validated tests.

### Nutrition (photo-first, truthful)
- **Photo-to-nutrition flow**: meal photo → identify foods → confirm portions → nutrient lookup →
  review estimate → save/plan. Also voice, barcode, manual ingredients and restaurant/cafeteria
  meals.
- Nutrients: calories, protein, carbohydrate, fat, fibre, selected vitamins and minerals, from a
  trusted source (USDA FoodData Central) and verified labels; record whether each amount was
  measured or guessed.
- Practical planning: recipes, meal ideas, grocery lists, pantry tracking, budgets, meal prep;
  dietary restrictions and allergies; optional registered-dietitian collaboration.
- "Truthfulness over precision theater": photo-only estimates are approximate; users may hide
  calorie totals; complex medical or high-performance nutrition needs a qualified professional.

### Health record, medical vault and Passport
- **Health history**: medical documents, blood-test and lab values, appointments, medications,
  vaccinations, sleep, recovery, hydration, symptoms, illness and daily habits, with provenance
  (date, source, clinician restrictions, verified vs AI-extracted) and per-record sharing scope.
- **Injury map**: private injury locations with date/side, treatment history and a symptom journal;
  rehab exercise plans, restrictions and milestones from the clinician; never a tissue diagnosis or a
  numeric injury probability; stop painful or contraindicated assessments.
- **Passport**: a time-limited, content-limited report the user creates for a new physician, physio
  or coach, with selected assessments, sporting history, records or rehab milestones. Private medical
  data is never public by default.
- **Regulatory tiers**: wellness tracking (sleep, nutrition, activity, estimated movement metrics with
  disclaimers) → record storage (medical files and labs with interoperability and privacy) → medical
  decision support (diagnosis, treatment, clinical rehab decisions: stronger evidence, specialist
  input and regulatory review before anything ships). Non-advertising use of health data, data
  minimisation, encryption, export and deletion.

### Load model additions
- Three complementary categories: external work (distance, pace, power, jumps, resistance, volume,
  sport-specific exposure), internal response (heart rate, RPE, fatigue), recovery context (sleep,
  soreness, symptoms, illness, rest, prior training, planned schedule).
- Gym volume load (sets × reps × resistance) for trends, labelled as not a universal stress measure.
- Point out large volume changes, repeated demanding sessions and missing recovery context, then ask
  for clarification rather than asserting a cause. Never use any single workload ratio as a
  stand-alone injury-risk forecast.

### The world, defined
- **Avatar / virtual body**: an immersive body view connected to measurements and history, a
  visualisation rather than a diagnostic twin; neutral display colours, never "healthy/unhealthy".
- **World Challenges**: virtual routes and destinations, inclusive route-based challenges, shared
  wellness events, community goals.
- **Recovery Garden**: a rest-focused experience that recognises recovery and healthy habits as
  achievements.
- **Mirror**: phone, tablet or mirror display with live pose overlay, movement feedback, rep count
  and voice instructions.
- **Community**: friends and followers, optional activity feed with private/public controls, clubs,
  group training, training-partner and event discovery; coaches publish session templates and
  athletes add their own private RPE and recovery notes. An activity can be shared without exposing
  medical records or injury details. Every social feature opt-in.

### Experience design rules
- Celebrate consistency, not perfection: no shame for missed sessions, imperfect meals or rest.
- Explain, don't frighten: communicate context, uncertainty and what changed over time.
- Include different abilities: adapt routines to real physical constraints, pain, disability and
  non-tracking preferences.
- Make choice normal: users opt in to metrics, reminders, sharing and the level of AI feedback.
- Calm, professional AI voice: supportive coach tone, never impersonating a clinician or a friend.
- Visibility, confidence, missing data and unsupported motions are part of the UI, never hidden
  errors.

### Record contracts (every saved record)
- Movement test: protocol and version, joint and side, units and estimated value, camera view and
  device, model version, timestamps, valid trials, quality and uncertainty, source, comparability.
- Sports session: sport and activity, duration, segments, exercise sets/reps/resistance, effort,
  source (voice, wearable, manual), verified vs inferred fields, original description.
- Nutrition entry: confirmed food identity, portion and cooking details, database and label source,
  nutrients, units, estimation method, user edits, uncertainty.
- Medical/rehab: provenance and date of source, clinician restrictions, verified vs AI-extracted,
  permissions, retention and sharing scope.

### Open questions raised by the merge (product owner)
- **Name**: VITAL AI or Zamor? The code, legal texts and landing page say Zamor.
- **Mobile stack**: the brief proposes React Native + TypeScript with native Swift/Kotlin modules
  for camera and performance (plus Three.js / React Three Fiber for the 3D viewer); the decision
  above says Capacitor. React Native is the better fit if the camera and 3D body are the centre of
  the product; Capacitor is faster to a first store release. Decide before Phase 8.
- **Build order**: the brief validates the movement scan first ("Prototype: phone placement, guided
  squat, knee flexion and shoulder elevation"), then logging, daily health, community, medical vault,
  world. Zamor's roadmap now runs multi-sport → mobile → scan; proposed: keep that order but start
  the scan prototype as a spike during Phase 8.
