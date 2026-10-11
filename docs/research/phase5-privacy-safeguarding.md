# Phase 5 research: privacy, safeguarding and consent (2026-10-11)

Product research gathered by an AI research agent from the sources listed below. **Not legal
advice.** Items marked COUNSEL must be confirmed by a lawyer before launch; items marked UNVERIFIED
were not confirmed against a primary source.

## Findings that drive the Phase 5 defaults
1. **Nothing shared by default; grants are per category, per grantee, purpose-bound, time-bound and
   revocable; no team-wide or "all data" grant; health-adjacent categories (wellness, soreness/pain,
   journal, cycle) each need their own opt-in.** UK Children's Code standards 7 (high-privacy
   defaults), 8 (separate choices per element), 9 (no disclosure without a compelling reason);
   GDPR Art. 9 (health data = special category, explicit consent for specified purposes);
   California AADC high-privacy-defaults provision (no longer enjoined after NetChoice v. Bonta,
   9th Cir., 12 Mar 2026). COUNSEL: lawful basis per jurisdiction.
2. **Minors (13-17): the athlete is the only one who creates grants; coach/S&C/physio access to a
   minor's health-adjacent categories needs guardian co-approval; the guardian can veto (revoke or
   block) grants to adults but cannot create grants for the minor; a guardian link does not by
   itself expose wellness/pain/journal/cycle to the guardian (minor opts in per category).** ICO
   standard 11 (balance parental and child privacy; 16-17s), CNIL Rec. 2 and 5 (children exercise
   routine rights; proportional parental controls). COUNSEL: guardians' statutory access rights in
   some US states / EU countries (France: parents exercise rights in principle).
3. **Digital age of consent (GDPR Art. 8): default 16, member states 13-16; "reasonable efforts" to
   verify parental consent.** Implement as a per-country configuration table defaulting to 16 when
   the country is unknown. Country values from a secondary source (UNVERIFIED): 13 BE DK EE FI LV PT
   SE UK; 14 AT BG CY IT LT ES; 15 CZ FR GR SI; 16 DE HU IE LU NL PL RO SK. COUNSEL confirms.
4. **Guardian verification, risk-tiered:** baseline = minor invites guardian by email, guardian
   confirms from their own account, delayed second confirmation to the guardian (FTC "email plus"
   pattern), minor sees and accepts the link; stronger tier where guardian consent is the legal
   basis = club-verified link or card micro-transaction. Avoid ID/face checks (CNIL Rec. 7).
   COUNSEL: whether approving coach access is a third-party disclosure that needs a stronger method.
5. **No private 1:1 adult-minor messaging.** U.S. Center for SafeSport MAAPP (2025): electronic
   communication with minors must be open and transparent, copying a parent/guardian or another
   adult, including "direct messaging via sports apps"; quiet hours 5am-10pm local. NSPCC CPSU (Feb
   2025): never private 1:1 messages from staff to a young person; no encrypted 1:1 platforms.
   Implication: Phase 5 ships no messaging; coach comments on a minor's data are visible to the
   linked guardian (and the minor).
6. **Audit:** log every read of shared data (who, category, when, via which grant) and every grant
   change; append-only; athlete-visible "who viewed what" history; a visible "shared / monitored"
   indicator (ICO std 11; CAADC monitoring signal; CNIL Rec. 5; FTC Health Breach Notification
   Rule treats unauthorised sharing as a breach).
7. **Expiry and re-confirmation:** grants have an end date (max 12 months); at 18 guardian rights end
   and the athlete reviews every grant; re-confirm when crossing the country's Art. 8 age.
8. **Profiling off by default for minors** (ICO std 12): coach-facing flags/AI summaries about a minor
   are off unless enabled per grant.
9. **Coach vs clinician separation:** grantee roles are distinct; a physio grant implies no coach
   visibility. HIPAA generally does not apply to a consumer app the athlete controls unless a
   covered entity contracts it (COUNSEL before any clinic contract); FERPA likely governs if a
   university becomes the customer (COUNSEL). NCAA commentary: opting out must carry no
   consequences; a coach must never be able to require a grant.
10. **Cycle data (later phase):** most sensitive category; never shown to coaches of minors at all.
    Washington My Health My Data Act and CCPA §1798.120(c) (no selling/sharing of under-16 data
    without opt-in) inform a "never sell, never share without opt-in" stance.

## Sources opened
U.S. Center for SafeSport electronic communication guidance (2025 MAAPP); NFHS (5 Nov 2025); NSPCC
CPSU online safety (14 Feb 2025); ICO Children's Code standards 7, 8, 9, 11, 12; GDPR Art. 8 and 9
(gdpr-info.eu); CNIL Recommendations 2, 5, 7; Cooley on NetChoice v. Bonta (30 Mar 2026); Pearl
Cohen on Texas SB 2420 (Fifth Circuit stay); Wiley on Utah ASAA amendments (HB 498); CCPA §1798.120
(FindLaw); Washington AG on MHMDA; FTC Mobile Health Apps tool; FTC HBNR guidance; FTC COPPA FAQ;
ED/HHS FERPA-HIPAA joint guidance listing; NCAA Performance Technologies page; The Regulatory Review
(Aug 2025). Not opened: HHS health-apps page, California leginfo, SAHM position papers, EDPB consent
guidelines 05/2020, the amended COPPA Rule text.
