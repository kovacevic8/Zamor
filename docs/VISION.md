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
  before Phase 13.
- **Movement screening is guided, not free-form**, on-device, angles only, normative ranges plus
  personal baselines, values signed off by a physio or sport scientist before release.

## Open questions for the product owner
- What does the virtual world look like to you: avatars in a 3D space, a map of athletes and clubs,
  a game-like progression system, or something else?
- Which sports get tennis-level depth after tennis? (Default order: running, soccer, basketball,
  baseball/softball, swimming, golf, volleyball.)
- Advisory board: who are the first sport scientist and physio to sign off on the values?
