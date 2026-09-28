# Safety, language and privacy rules

AthleteOS is a training-information product, not a medical device. These rules apply to UI copy,
prompts, AI outputs, marketing text in the repo, and example data.

## Never
- Diagnose ("you have tendinitis"), predict injury ("high injury risk"), or promise prevention.
- Give medication or treatment advice.
- Use alarm framing ("danger zone", red "risk" meters).
- Show load as exact physiology. Always "Estimated ... (AU)".

## Always
- Describe load relative to the athlete's own history ("about 40% above your 4-week average").
- Use "estimated", "associated with", "coincided with", "worth reviewing".
- Show confidence and source; show assumptions; cite the sessions an AI answer relies on.
- For pain that is severe (>= 7/10) or persists (3+ consecutive days, same region), suggest talking
  to a qualified professional, without naming a condition.
- Run AI-generated user-facing text through `app/safety/language.py`; on violation, show
  `SAFE_FALLBACK` plus the underlying data.

## Privacy
- Default private. Sharing is per data category, per grantee, revocable (Phase 5).
- Wellness, soreness/pain, journal and menstrual-cycle data are never included in coach views
  without an explicit grant for that category.
- No sharing with sponsors or across organizations. No selling data.
- Export and deletion must remain possible for every table that stores athlete data (Phase 6).
- Logs contain ids, never athlete text or health-adjacent values.

## Minors (13–17)
- Under-13 signup blocked until a verified guardian-consent flow exists.
- No adult access to a minor's data without a guardian grant; no private coach–minor messaging.
- No weight-loss, calorie-restriction or body-composition targets for minors.

This is product policy, not legal advice. Before launch, have counsel review COPPA, GDPR/UK GDPR,
FERPA/NCAA contexts, HIPAA applicability when clinicians use the product, and FDA
general-wellness positioning.
