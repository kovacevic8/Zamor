# Evidence follow-up: verification and methods

Compiled 2026-12-02 as a follow-up to `athlete-load-monitoring-evidence.md` ("the first brief"). Scope: verification of open items and methods questions only. Sport-specific external load, travel, sleep, menstrual cycle and calendars are covered elsewhere.

Figures and quotes appear only where I read them this session. Access tags: **FT** = full text read (publisher, PMC or repository manuscript); **AB** = abstract or record only; **SS** = search-result summary only; "FT, partial" = only the first 100,000 characters were read. *(Judgment)* and *(my arithmetic)* mark my own inferences.

## Status table

| # | Item | Status | Changes a recommendation in the first brief? |
|---|---|---|---|
| 1 | IOC 2016 load consensus, parts 1 and 2 | Verified from full text (part 1 accepted manuscript, part 2 PMC) | No. Confirms the IOC endorsed both the ratio band and a <10% weekly rule; no update or correction found |
| 2 | AIS position on the ratio | Verified from full text (primary AIS communication) | No, but the quoted wording must change (see Corrections) |
| 3a | Impellizzeri 2020 IJSPP | Abstract only (closed access) | No |
| 3b | Lolli 2019 | Still unverified at full text (search summary) | No |
| 3c | Williams 2017 EWMA formula | Verified from full text (accepted manuscript) | No. Formula confirmed |
| 3d | Wang 2020 | Verified from full text (arXiv preprint) | Yes: the 28-day line needs a longer warm-up than 28 days |
| 3e | Dalen-Lorentsen 2021 RCT | Verified from abstract | No |
| 3f | 2025 meta-analysis (PMID 41029871) | Verified from full text | No |
| 3g | New 2023-2026 work | Full text (partial) and abstracts | No. Reinforces removal of the ratio |
| 4 | Foster 1998, Foster 2001, Hooper 1995 | Foster 2001 full text; Foster 1998 and Hooper abstracts; Hooper anchors still unverified | No |
| 5 | EWMA initial value, missing days, separate lines | Full text for initial value and missing days; nothing found on separate lines | Yes: warm-up and missing-day handling |
| 6 | Missing data: the "34% of 108" paper; Benson 2021 | Abstract (Bache-Mathiesen); full text (Benson) | Yes: citation corrected; one sentence was overstated |
| 7 | Wellness reliability, frequency, z-scores | Full text for one reliability study; rest partial | Yes: z-score noise is now quantified; one claim reversed |
| 8 | CR-10 anchors, session length, recall delay | Anchors and recall full text; session length not found | Yes: recall window can be stated more precisely |
| 9 | Minors, athlete-facing feedback, AAP 2024 | AAP report itself not opened; tracker review full text (partial) | No. AAP numbers remain unverified |
| 10 | Incomplete citations | Fixed from Crossref and PubMed records | No |

## 1. IOC 2016 consensus

**Part 1, injury** [1]. The statement adopts Gabbett's model, saying injury likelihood "is low (less than 10%) when the acute:chronic load ratio is within the range of 0.8 to 1.3" and that above 1.5 "the likelihood of injury more than doubles". Its prescription guideline reads: athletes "should limit weekly increases of their training load to less than 10%, or maintain an acute:chronic load ratio within a range of 0.8 to 1.3, to stay in positive adaptation and thus reduce the risk of injuries."

Its monitoring guidelines are the part worth keeping:
- "Load should always be monitored individually."
- "Subjective load measures are particularly useful, and coaches and support staff may employ them with confidence."
- Monitoring "should be done frequently (e.g., daily or weekly measures self-administered by the athlete)... with consideration given to minimising the burden on athletes."
- Research priority: a randomised trial of "confining the acute:chronic load ratio between 0.8 to 1.3". That trial was later run and was null [9].

**Part 2, illness** [2]. Repeats the increment rule and shows where it came from: "Changes in training load should be in small increments, with data (from the injury literature) indicating that weekly increments should be <10%".

**Updates.** PubMed lists one comment on both parts (Brito 2017) and no erratum [3]. I found no revised IOC load statement. A 2021 paper asks that "injury frameworks, recommendations, and consensus be updated" [8].

**Implies for Zamor.** The IOC text is the origin of both numbers the first brief removes. If a coach cites the IOC: the 2016 statement did recommend them, the trial it called for found no benefit, and the AIS has since withdrawn support. Keep its monitoring principles.

## 2. Australian Institute of Sport

The primary document is an undated AIS communication to national sporting organisations, "Recent Developments in Athlete Workload and Health Monitoring", at the URL that Impellizzeri et al. link to [4]. Exact wording:

- "new published evidence demonstrates the limitations of using ACWR for the purposes of determining injury risk and as such the AIS is now discouraging the use of the ACWR metric in line with current recommendations."
- "this is a recommendation regarding the discontinuation of the ACWR metric NOT about the value of monitoring load, which remains supported."
- "it is only the specific ACWR metric and related outputs related to injury risk that will not be supported moving forward."

The phrase "not be used as an indicator of injury risk" does not appear in the AIS text; it is Impellizzeri et al.'s paraphrase. The current AIS position statement on loading and unloading phases does not mention the ratio in the page text I searched [5].

**Implies for Zamor.** A national institute is removing the ratio from its own dashboards while telling athletes their logged data still matters. Zamor needs the same move and message.

## 3. ACWR critiques, the RCT, and newer work

- **Williams 2017** [6]. Formula confirmed exactly as in the first brief: EWMA_today = Load_today × λ + (1 − λ) × EWMA_yesterday, with λ = 2/(N + 1), and N "typically 7 and 28 days". The letter says nothing about starting values or missing days and claims only that the method "warrants consideration".
- **Wang 2020** [7]. Confirms the decay constants (0.25 acute, 0.068 chronic) and describes the initial-value problem: with the chronic constant "the contribution of the initial load is 1.9 times the contribution of the load on day 28". Seeding with the first recorded load or with zero both distort early values; in their worked example the two converge "after around 50 days".
- **Impellizzeri 2020 IJSPP** [10]. Abstract only. Its conclusion: "There is no evidence supporting the use of ACWR in training-load-management systems or for training recommendations aimed at reducing injury risk."
- **Impellizzeri 2021 Sports Med** [8] (new, FT). Dividing acute load by a fixed or randomly generated "chronic" load produced similar injury associations to the real ratio. The authors "suggest ACWR be dismissed as a framework and model".
- **Lolli 2019** [11]. Still not opened (three hosts refused). Search summaries give r = 0.52 (95% CI 0.47 to 0.56) coupled and r = 0.01 uncoupled in simulated data. Treat as unverified.
- **Dalen-Lorentsen 2021** [9]. Abstract confirms: 34 elite youth teams (16 female, 18 male), 18 intervention and 16 control, 10-month season, 482 players (title), between-group difference in health-problem prevalence 1.8 percentage points (−4.1 to 7.7; p = 0.55), relative risk 1.01 (0.91 to 1.12). A figure of 45% of intervention coaches following the plan every week appeared in a search summary only.
- **Qin, Li, Chen 2025** [12] (FT). 22 "single-arm" cohort studies; pooled effect 0.72 (0.60 to 0.82). The 0.8-1.3 band estimate was 56% with a 95% CI of 0.14 to 0.94. These are pooled injury proportions, not comparative risks. The authors' caveats: unexplained heterogeneity ("I² >75% in some analyses"), English-only inclusion, and a call for "longitudinal or intervention studies to test causality". It cannot support a threshold.
- **Ding et al. 2026** [13] (new; FT, partial). Multilevel meta-analysis, 16 studies, 797 athletes: Hedges' g = 0.35 (0.16 to 0.54), I² = 95.8%. Rolling average and EWMA did not differ. For time-loss injuries g = 0.01. Conclusion: the ratio "should not be used as a stand-alone injury prediction tool or interpreted through universal thresholds".
- **Cloosterman et al. 2024** [14] (new, AB). In 430 runners and 22,839 sessions, a week-to-week rule (≥30%) flagged 33.4% of sessions, coupled ratio 16.2%, uncoupled 25.8%, EWMA 18.9%; 43.0% of the week-to-week flags were not flagged by the ratio methods.

**Implies for Zamor.** Nothing from 2023-2026 rehabilitates the ratio or a threshold. Per [14], "this week vs last week" and the 7-day vs 28-day trend will often disagree; present both as descriptions and flag neither.

## 4. Foster 1998, Foster 2001, Hooper 1995

- **Foster 1998** [15] (AB). Med Sci Sports Exerc 30(7):1164-1168. N = 25. Abstract definitions: load as a "rolling 6 wk average", "monotony (daily mean/standard deviation)", "strain (load x monotony)".
- **Foster 2001** [16] (FT). J Strength Cond Res 15(1):109-115; eight authors. Session score = duration × session RPE. The athlete "is shown the scale approximately 30 minutes following the conclusion of the training bout and asked 'How was your workout?'". The delay was chosen so that segments "toward the end of the exercise bout would not dominate". The worked diary (Table 5) sums several sessions in a day and gives weekly load 3400, monotony 1.26, strain 4284, so strain = weekly load × monotony, as the first brief had it.
- **Hooper 1995** [17] (AB). Med Sci Sports Exerc 27(1):106-112; 14 elite swimmers; daily logs of "subjective ratings of well-being". A secondary source describes the original study as using a 7-point scale of 4 items (fatigue, stress, sleep quality, muscle soreness) with high = worse. The verbal anchors were not found in any source I could open.

**Implies for Zamor.** Use Foster's question verbatim. Do not present Hooper anchor wording as original.

## 5. EWMA practicalities

- **Initial value.** Published options are seeding with the first recorded load or an arbitrary value; both over-weight the seed [7]. *(My arithmetic)*: with λ = 2/29 the seed still carries about 13.5% of the 28-day line after 28 days, 5% after 42, 2.8% after 50.
- **Missing days.** Moussa et al. state that EWMA and the ratio "become very sensitive to missing data and need a period of initialisation", and in their simulation could not be built at 30% missing days. Their alternative index (REDI) is computed over observed days only and tracked EWMA closely on complete data [18].
- **Separate lines instead of a ratio.** I found no source that explicitly recommends this display. Support is indirect: the AIS keeps load monitoring while dropping the ratio [4]; the IOC asks for monitoring of "both acute and chronic loads" [1].

**Implies for Zamor.**
1. Change the first brief's "Do not show the 28-day line until 28 days of logging exist" to about six to seven weeks, or show it earlier with a visible "still settling" state *(judgment, from [7] and the arithmetic above)*.
2. Do not feed an unlogged day into the recursion as zero. Either skip it and renormalise the weights over logged days, or break the line *(judgment, consistent with [18])*. A confirmed rest day is a true zero.
3. The two-line display remains a judgment call.

## 6. Missing data

- The "34% of 108" finding is **Bache-Mathiesen, Andersen, Clarsen, Fagerland 2022** [19] (AB): "Only 37 (34%) of 108 studies reported whether training load had any missing observations." Simulations on 39 Norwegian Premier League players found "Multiple Imputation using Predicted Mean Matching was the best method".
- **Benson et al. 2021** [20] (FT) is the paper at the URL the first brief cited. It contains no "34%" or "108". It prefers multiple imputation for season-level analysis and accepts a single context-matched method as "the most practical approach" for practitioners.

**Implies for Zamor.** Both papers address research analysis, not athlete displays, so the first brief's display rules remain *(judgment)*. Never impute silently; any filled value needs source `ai_estimated` and lower confidence.

## 7. Wellness items

- **Reliability.** One study now reports it. Ryan et al. 2020 [21] (FT, accepted manuscript): 42 professional Australian footballers, 1-5 items for soreness, sleep quality, fatigue, stress, motivation, expressed as individual z-scores; retest 30 minutes later in 14 players. Typical error in z units and ICC: stress 0.07 and 0.45; soreness 0.29 and 0.77; motivation 0.60 and 0.72; fatigue 0.65 and 0.30; sleep quality 0.71 and 0.64. Signal-to-noise for sleep quality, motivation and fatigue was 1.3 to 1.4; only stress and soreness exceeded 2.0 at any time point. The authors call this "acceptable"; the retest sample is small, from one club.
- **Systematic review.** Duignan et al. [22] (FT, partial): no included study reported the required variability measure; studies using wellness z-scores found mostly trivial relationships with load.
- **Thresholds.** Rebelo et al. 2026 [23] (FT) recommend athlete-specific baselines with bands at ±1 SD (sensitive) to ±2 SD (conservative) and say the final judgement must rest on context. It gives no baseline window length for wellness items. Its full text does not mention the acute:chronic ratio.
- **Window length.** No study found; four weeks appears only as a vendor default (SS).
- **Frequency and compliance.** No study comparing daily with less frequent check-ins was found. Saw et al. [24] (FT via fetch): 393 enrolled, 131 completed the final survey, 70 used the tool; compliance 84 ± 21% (supported team), 28 ± 40% (self-directed individual), 8 ± 18% (self-directed team); athlete-facing output "should not be overlooked". A weekly-questionnaire cohort reported a 40% mean response rate over 39 weeks (SS) [25].

**Implies for Zamor.**
1. Keep "no alerts". A fatigue or sleep-quality shift below roughly 0.7 of the athlete's own SD is inside retest noise in the only study that measured it. Any "different from your usual" marker should use a band no narrower than ±1 SD.
2. A 28-day baseline window is a convention, not a finding.
3. Daily versus every other day is untested; weekly is within the IOC's wording [1]. Choose on burden.

## 8. RPE specifics

- **Anchors.** The modified CR-10 as reproduced from Foster 2001 [26]: 0 Rest; 1 Very, Very Easy; 2 Easy; 3 Moderate; 4 Somewhat Hard; 5 Hard; 6 (blank); 7 Very Hard; 8 (blank); 9 (blank); 10 Maximal.
- **Recall delay.** In 38 adolescent athletes, 24-hour recall agreed with the 30-minute rating (typical error of estimate 8.3%, bias −1.1%), while 72-hour recall had "a large typical error of estimate (TEE; 35.3% [29.6 – 43.9])" and was judged "not a suitable method" [27] (FT). In adult soccer players using the CR100 scale, ratings 48 hours later showed "no systematic response shift and trivial recall bias", acceptable "especially after matches" [28] (FT). An unpublished master's thesis in 15 collegiate swimmers reported similar ratings up to 14 days [29] (FT, not peer reviewed). A weekly-recall study reported a typical error of 28.5% (SS) [30].
- **Very short or very long sessions.** No study found. Foster 2001 validated against 30- to 90-minute cycling bouts and basketball practice only [16].

**Implies for Zamor.** Replace the single 24-hour cutoff with tiers *(judgment from [27][28])*: up to 24 hours, normal; 24-48 hours, marked "recalled"; 72 hours or more, marked low confidence, since one entry can be off by about a third. This maps onto the existing confidence field. Recalled duration is part of the error in [27], so prefer a timer or calendar value for minutes.

## 9. Minors and athlete-facing feedback

- **AAP 2024 clinical report** [31]. The report page returned 403; only the abstract was read. The AAP's own news release lists five recommendations (pre-participation exam; "Encourage athletic autonomy and intrinsic motivation, measure success on participation and effort"; avoid "overtraining and overscheduling"; modify causes when signs of burnout appear; keep workouts fun) and none of them is a rest-day or months-off figure [32]. The "one rest day a week, two to three months off" numbers remain news-coverage only.
- **Tracking and disordered eating.** A 2025 systematic review of 27 studies found "reasonably consistent evidence of an association between disordered eating and fitness and diet tracker use" in cross-sectional work, "not replicated in experimental research", and concludes "it is currently not possible to conclude if they increase disordered eating, or the direction of this relationship". One athlete sample (72 Division I athletes) showed no association; adolescent evidence is very thin [33] (FT, partial).
- **Feedback.** Lack of feedback is a main reason athletes stop logging (SS) [34]; athlete-facing output should be simple with depth available [24].
- **Guidance on display to minors.** None found from any recognised body.

**Implies for Zamor.** The first brief's rules for under-18s stand. The features the review flags for study (notifications, gamification, social comparison, weight-and-shape motives) are untested but reasonable to keep away from minors. Do not cite AAP rest-day numbers until the report is read.

## 10. Citation fixes for the first brief

| First-brief ref | Corrected citation |
|---|---|
| [6] | Christen J, Foster C, Porcari JP, Mikat RP. 2016. Int J Sports Physiol Perform 11(8):1088-1093. doi:10.1123/ijspp.2015-0438 |
| [7] | Houtmeyers KC, Robberechts P, Jaspers A, McLaren SJ, Brink MS, Vanrenterghem J, Davis JJ, Helsen WF. 2022. Differential ratings of perceived exertion: relationships with external intensity and load in elite men's football. Int J Sports Physiol Perform 17(9):1415-1424. doi:10.1123/ijspp.2021-0550. Supportive: McLaren SJ, Smith A, Spears IR, Weston M. 2017. J Sci Med Sport 20(3):290-295 |
| [9] | Int J Sports Sci Coach 18(3):772-780; online 4 April 2022. doi:10.1177/17479541221091087 |
| [16a] | Qin W, Li R, Chen L. 2025. BMC Sports Sci Med Rehabil 17(1):285. doi:10.1186/s13102-025-01332-x. PMC12487117 |
| [19] | Confirmed as cited. doi:10.1136/bjsports-2020-103003 |
| [25] | Author list confirmed |
| [29], third item | Ryan S, Pacecca E, Tebble J, Hocking J, Kempton T, Coutts AJ. 2020. Measurement characteristics of athlete monitoring tools in professional Australian football. Int J Sports Physiol Perform 15(4):457-463. doi:10.1123/ijspp.2019-0060 |
| [32] | Int J Sports Sci Coach 18(4):1365-1376; online 25 May 2022. doi:10.1177/17479541221102556 |
| [36] | Rebelo A, Bishop C, Thorpe RT, Turner AN, Gabbett TJ. 2026. Monitoring training effects in athletes: a multidimensional framework for decision-making. Sports Med 56(7):1603-1624. doi:10.1007/s40279-026-02417-4. PMC13388359 |
| [37] | Split in two: Bache-Mathiesen et al. 2022 (the 34% finding) and Benson et al. 2021 (the PMC8057705 URL). See [19][20] below |
| [41] | Lea JWD, O'Driscoll JM, Hulbert S, Scales J, Wiles JD. 2022. Convergent validity of ratings of perceived exertion during resistance exercise in healthy participants: a systematic review and meta-analysis. Sports Med Open 8(1). doi:10.1186/s40798-021-00386-8 |

Print years for [9] and [32] were not checked beyond the Crossref record (volume 18).

## Corrections to the first brief

1. **Section 3:** "The Australian Institute of Sport is reported as advising that the ratio 'not be used as an indicator of injury risk' [13]". The quoted words are Impellizzeri et al.'s. The AIS's own wording is that it "is now discouraging the use of the ACWR metric", with load monitoring explicitly "supported" [4].
2. **Section 8, item 2:** "their reliability for wellness items has not been examined (search summary)". Reversed. That sentence came from the introduction of the paper that then examined it [21]. The conclusion (no alerts) holds, now with numbers.
3. **Section 10:** "Only 34% of 108 load studies reported whether data were missing, and ignoring gaps distorts every derived metric [37]". The first half is correct but belongs to [19], not the cited URL. The second half is not a finding I could confirm in either paper; the nearest verified statement is that EWMA and the ratio are "very sensitive to missing data" [18].
4. **Section 3, item 2:** "Do not show the 28-day line until 28 days of logging exist." Too short; see item 5.
5. **Section 2:** "accept up to 24 hours; flag later entries as 'recalled'". Refine to the tiers in item 8.
6. **Section 8, item 3:** "consider every other day rather than daily [28]". I found no study testing frequency; treat as judgment, not as supported by [28].
7. **Section 11:** the AAP sentence stays unverified, and the AAP's own summary does not contain those numbers [32].
8. **Section 12, item 1:** resolved. The IOC statement does recommend the ratio band and the <10% rule [1][2].
9. **Summary table, "10% rule" row:** add that the IOC endorsed <10% in both parts, citing "the injury literature" [2]; the removal recommendation is unchanged.

## Still open

1. Full text of Impellizzeri 2020 (IJSPP), Lolli 2019, Dalen-Lorentsen 2021 (compliance figures), Bache-Mathiesen 2022, Foster 1998, Hooper 1995, Neupert 2019, Phibbs 2017.
2. Hooper's original item wording and scale anchors.
3. The AAP 2024 report text, including whether it gives rest-day, months-off or hours-per-week figures.
4. Any study of sRPE validity for very short or very long sessions.
5. Any study comparing daily with less frequent wellness check-ins, or testing baseline window length.
6. Any published guidance on showing monitoring data to minors, or a trial of athlete-facing feedback designs.
7. Any source explicitly recommending acute and chronic load as separate lines.
8. The date of the AIS communication (the page is undated).

## Citations

1. Soligard T, Schwellnus M, Alonso JM, et al. 2016. How much is too much? (Part 1) International Olympic Committee consensus statement on load in sport and risk of injury. Br J Sports Med 50(17):1030-1041. Accepted manuscript: https://repository.up.ac.za/handle/2263/57024 (FT)
2. Schwellnus M, Soligard T, Alonso JM, et al. 2016. How much is too much? (Part 2) International Olympic Committee consensus statement on load in sport and risk of illness. Br J Sports Med 50(17):1043-1052. https://pmc.ncbi.nlm.nih.gov/articles/PMC5013087 (FT)
3. Brito J. 2017. On adhering to Olympic guidelines on load in sport and risk of injury. Br J Sports Med 51(13):1046. https://pubmed.ncbi.nlm.nih.gov/28254743/ (AB; record only)
4. Australian Institute of Sport. Undated. Recent Developments in Athlete Workload and Health Monitoring (communication to NSO and NIN personnel). https://subscribe.ausport.gov.au/t/r-2CAD3E99D6C6144D2540EF23F30FEDED (FT)
5. Australian Institute of Sport. Training load in relation to loading and unloading phases of training (position statement). https://www.ausport.gov.au/ais/position_statements/training-load-in-relation-to-loading-and-unloading-phases-of-training (FT, page text; linked PDF not opened)
6. Williams S, West S, Cross MJ, Stokes KA. 2017. Better way to determine the acute:chronic workload ratio? Br J Sports Med 51(3):209-210. Accepted manuscript: https://purehost.bath.ac.uk/ws/files/147466466/BJSM_correspondence_alternative_to_rolling_averages_r1.pdf (FT; figure caption not readable)
7. Wang C, Vargas JT, Stokes T, Steele R, Shrier I. 2020. Analyzing activity and injury: lessons learned from the acute:chronic workload ratio. Sports Med 50(7):1243-1254. Preprint: https://arxiv.org/abs/1907.05326 (FT, preprint)
8. Impellizzeri FM, Woodcock S, Coutts AJ, Fanchini M, McCall A, Vigotsky AD. 2021. What role do chronic workloads play in the acute to chronic workload ratio? Time to dismiss ACWR and its underlying theory. Sports Med 51:581-592. doi:10.1007/s40279-020-01378-6. https://iris.univr.it/retrieve/e34cfb98-e922-4c2f-aab5-18583ab7e31b/Impellizzeri_What%20Role%20Do%20Chronic%20Workloads%20Play_SportMed_2021.pdf (FT)
9. Dalen-Lorentsen T, Bjørneboe J, Clarsen B, Vagle M, Fagerland MW, Andersen TE. 2021. Does load management using the acute:chronic workload ratio prevent health problems? A cluster randomised trial of 482 elite youth footballers of both sexes. Br J Sports Med 55(2):108-114. https://pubmed.ncbi.nlm.nih.gov/33036995/ (AB)
10. Impellizzeri FM, Tenan MS, Kempton T, Novak A, Coutts AJ. 2020. Acute:chronic workload ratio: conceptual issues and fundamental pitfalls. Int J Sports Physiol Perform 15(6):907-913. https://pubmed.ncbi.nlm.nih.gov/32502973/ (AB)
11. Lolli L, Batterham AM, Hawkins R, Kelly DM, Strudwick AJ, Thorpe R, Gregson W, Atkinson G. 2019. Mathematical coupling causes spurious correlation within the conventional acute-to-chronic workload ratio calculations. Br J Sports Med 53(15):921-922. https://research.tees.ac.uk/en/publications/mathematical-coupling-causes-spurious-correlation-within-the-conv-3/ (SS; repository record read, PDF refused)
12. Qin W, Li R, Chen L. 2025. Acute to chronic workload ratio (ACWR) for predicting sports injury risk: a systematic review and meta-analysis. BMC Sports Sci Med Rehabil 17(1):285. https://pmc.ncbi.nlm.nih.gov/articles/PMC12487117 (FT)
13. Ding L, Weldon A, Xu J, Malone S, Sampaio J, Zhang Z, et al. 2026. Acute:chronic workload ratio and load management for team sports: a multilevel meta-analysis. Front Public Health 14:1896651. https://pmc.ncbi.nlm.nih.gov/articles/PMC13520966 (FT, partial)
14. Cloosterman KLA, Vos RJ, van Oeveren B, Visser E, Bierma-Zeinstra SMA, van Middelkoop M. 2024. Comparison of weekly training load and acute:chronic workload ratio methods to estimate change in training load in running. J Athl Train 59(10):1028-1034. https://pubmed.ncbi.nlm.nih.gov/38291782/ (AB)
15. Foster C. 1998. Monitoring training in athletes with reference to overtraining syndrome. Med Sci Sports Exerc 30(7):1164-1168. https://pubmed.ncbi.nlm.nih.gov/9662690/ (AB)
16. Foster C, Florhaug JA, Franklin J, Gottschall L, Hrovatin LA, Parker S, Doleshal P, Dodge C. 2001. A new approach to monitoring exercise training. J Strength Cond Res 15(1):109-115. Record: https://pubmed.ncbi.nlm.nih.gov/11708692/ ; text read from a third-party copy at https://paulogentil.com/pdf/A%20New%20Approach%20to%20Monitoring%20Exercise%20Training.pdf (FT; Figure 1 is an image and was not readable)
17. Hooper SL, Mackinnon LT, Howard A, Gordon RD, Bachmann AW. 1995. Markers for monitoring overtraining and recovery. Med Sci Sports Exerc 27(1):106-112. https://pubmed.ncbi.nlm.nih.gov/7898325/ (AB; scale description from [22] and a search summary)
18. Moussa I, Leroy A, Sauliere G, Schipman J, Toussaint JF, Sedeaud A. 2019. Robust Exponential Decreasing Index (REDI): adaptive and robust method for computing cumulated workload. BMJ Open Sport Exerc Med 5(1):e000573. https://pmc.ncbi.nlm.nih.gov/articles/PMC6863659 (FT)
19. Bache-Mathiesen LK, Andersen TE, Clarsen B, Fagerland MW. 2022. Handling and reporting missing data in training load and injury risk research. Sci Med Footb 6(4):452-464. https://pubmed.ncbi.nlm.nih.gov/36412175/ (AB)
20. Benson LC, Stilling C, Owoeye OBA, Emery CA. 2021. Evaluating methods for imputing missing data from longitudinal monitoring of athlete workload. J Sports Sci Med 20(2):188-196. https://pmc.ncbi.nlm.nih.gov/articles/PMC8057705 (FT)
21. Ryan S, Pacecca E, Tebble J, Hocking J, Kempton T, Coutts AJ. 2020. Measurement characteristics of athlete monitoring tools in professional Australian football. Int J Sports Physiol Perform 15(4):457-463. Accepted manuscript: http://hdl.handle.net/10453/142301 (FT)
22. Duignan C, Doherty C, Caulfield B, Blake C. 2020. Single-item self-report measures of team-sport athlete wellbeing and their relationship with training load: a systematic review. J Athl Train 55(9):944-953. https://pmc.ncbi.nlm.nih.gov/articles/PMC7534939 (FT, partial)
23. Rebelo A, Bishop C, Thorpe RT, Turner AN, Gabbett TJ. 2026. Monitoring training effects in athletes: a multidimensional framework for decision-making. Sports Med 56(7):1603-1624. https://pmc.ncbi.nlm.nih.gov/articles/PMC13388359 (FT)
24. Saw AE, Main LC, Gastin PB. 2015. Impact of sport context and support on the use of a self-report measure for athlete monitoring. J Sports Sci Med 14(4):732-739. https://jssm.org/jssm-14-732.xml-Fulltext (FT via fetch)
25. Ruffault A, et al. 2023. Weekly questionnaire response and programme compliance in athletics. Dtsch Z Sportmed (German Journal of Sports Medicine). https://www.germanjournalsportsmedicine.com/archive/archive-2023/issue-1/which-athletes-fail-faster-to-send-weekly-questionnaires-or-to-comply-with-an-injury-risk-reduction-program (SS; title and author list not confirmed)
26. Haddad M, Stylianides G, Djaoui L, Dellal A, Chamari K. 2017. Session-RPE method for training load monitoring: validity, ecological usefulness, and influencing factors. Front Neurosci 11:612. https://pmc.ncbi.nlm.nih.gov/articles/PMC5673663 (FT; Table 1 reproduces Foster's scale)
27. Scantlebury S, Till K, Sawczuk T, Phibbs P, Jones B. 2018. Validity of retrospective session rating of perceived exertion to quantify training load in youth athletes. J Strength Cond Res 32(7):1975-1980. Accepted manuscript: https://eprints.leedsbeckett.ac.uk/id/eprint/3865/ (FT)
28. Fanchini M, Ferraresi I, Petruolo A, Azzalin A, Ghielmetti R, Schena F, Impellizzeri FM. 2016 (online). Is a retrospective RPE appropriate in soccer? Response shift and recall bias. Sci Med Footb. doi:10.1080/02640414.2016.1231411. https://iris.univr.it/bitstream/11562/1143958/1/ (FT; volume and pages not on the copy read)
29. Orton B. 2019. Temporal robustness of session RPE. Master's thesis, University of Wisconsin-La Crosse. https://minds.wisc.edu/items/63079c6e-9b27-4a64-863c-607bf4a31d3f (FT, abstract and results; not peer reviewed)
30. Phibbs PJ, et al. 2017. Validity of daily and weekly self-reported training load measures in adolescent athletes. J Strength Cond Res 31(4). https://e-space.mmu.ac.uk/625786 (SS)
31. Brenner JS, Watson A; Council on Sports Medicine and Fitness. 2024. Overuse injuries, overtraining, and burnout in young athletes. Pediatrics 153(2):e2023065129. https://pubmed.ncbi.nlm.nih.gov/38247370/ (AB; report page returned 403)
32. American Academy of Pediatrics. 2024. News release: American Academy of Pediatrics highlights causes of injury, overtraining and burnout in youth sports. https://www.aap.org/en/news-room/news-releases/aap/2024/american-academy-of-pediatrics-highlights-causes-of-injury-overtraining-and-burnout-in-youth-sports/ (FT via fetch)
33. Moody S, Ross L, Opitz MC, Hemmings A, İnce B, Bryson C, et al. 2025. Associations between the use of fitness and diet tracking technology and disordered eating behaviour: a systematic review. Eur Eat Disord Rev 33(6):1288-1313. https://pmc.ncbi.nlm.nih.gov/articles/PMC12547374/ (FT, partial)
34. Neupert EC, Cotterill ST, Jobson SA. 2019. Training-monitoring engagement: an evidence-based approach in elite sport. Int J Sports Physiol Perform. https://researchportal.port.ac.uk/en/publications/training-monitoring-engagement-an-evidence-based-approach-in-elit/ (SS)
