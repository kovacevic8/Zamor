# Athlete load monitoring: evidence brief for Zamor

Compiled 2026-12-01 from web research. Numbers are quoted only where they were read in a source this session; the access level of each source is given in the citation list ("full text", "abstract", "search summary"). Anything else is marked **unverified**. Recommendations marked *(judgment)* are my inference from the evidence, not a published guideline.

> **Corrections (2026-12-02).** A follow-up source check corrected five statements in this brief (the AIS wording, wellness z-score reliability, citation 37, check-in frequency, the AAP figures). See `evidence-followup-verification.md`, section "Corrections to the first brief", before quoting from this file.

## 1. Summary table

| Metric or feature | Evidence | Zamor | Reason |
|---|---|---|---|
| Session-RPE load (CR-10 x minutes, AU) | Strong | Keep | Valid against heart-rate load across many sports; it is what tennis federations and pro teams use when they have no sensors [1][9][12]. |
| RPE collected 10-30 min after, later entry allowed | Moderate | Keep with changes | Timing matters less than once thought, but ratings can drift lower with delay; timestamp the rating [5][6][9]. |
| Mixing RPE scales, or comparing AU between athletes | None | Remove | Scales give different absolute numbers; AU is only meaningful within one athlete [4]. |
| Differential RPE (breath vs legs) | Contested | Do not add by default | Largest elite study found players split the two ratings in only 22% of sessions [7]. |
| Acute:chronic ratio, any "sweet spot" or zone | Contested; failed its one RCT | Remove | Ratio is statistically flawed, thresholds are unsupported, and an RCT found no benefit [13][15][16][19]. |
| Acute and chronic load shown as two separate trend lines | Moderate (as description) | Keep with changes | Describes "recent vs usual" without a ratio or a risk claim [15][17]. |
| Week vs last week, week vs previous 4-week mean | Moderate (as description) | Keep | Honest context; compute the 4-week mean excluding the current week [14][31]. |
| "10% rule" or any % change threshold | Weak | Remove any threshold | RCT of a 10% programme showed no effect; the often-cited 10%/15% figures were unpublished observations [20][21][22]. |
| Monotony | Weak | Remove from default view | Rests on one 25-athlete observational study; unstable arithmetic [1][23]. |
| Strain | Weak | Remove | Monotony multiplied by load; inherits both problems [1][23]. |
| Daily wellness items (fatigue, sleep quality, soreness, stress, mood) | Moderate | Keep with changes | Widely used and responsive to load, but single items lack established measurement properties; show items separately [24][25]. |
| Summed wellness score ("Hooper index") | Weak | Remove | Summing reduces sensitivity and was not proposed by the original authors [24][25]. |
| Wellness shown against the athlete's own baseline | Moderate (practice), weak (validation) | Keep with changes | Recommended by practitioners; reliability of wellness z-scores is not established [28][29]. |
| Regional load split across 21 body regions | None (no validated method) | Keep with changes | Tissue-specific load cannot be measured in the field, let alone by self-report; must be labelled as an estimate [34][35]. |
| Tennis: serve count, sets, match minutes, surface, session type | Moderate | Add | Serve volume and match exposure are the tennis-specific external loads with published reference values [10][30][32]. |
| Running distance and duration alongside sRPE | Moderate | Add | Distance alone misrepresents load; distance plus sRPE is the recommended pairing [38]. |
| Pitch counts with Pitch Smart reference table | Moderate (guideline) | Add | The only published count-based guideline among the listed sports [39]. |
| Lifting: sets x reps x load, set RPE/RIR | Moderate | Add | sRPE-minutes is weakest for strength work; volume load is the natural external measure [1][40][41]. |
| Self-reported jump counts (volleyball, basketball) | Weak | Do not add yet | Published counts come from accelerometers or video, not recall [42]. |
| Soreness log by body area | Moderate | Keep | Soreness is the most-studied single item; keep it visually separate from the regional load estimate [25]. |
| Injury or illness prediction, "risk" language | None | Never | Load measures "cannot tell us whether the variations are increasing or decreasing the injury risk" [13]. |

## 2. Session-RPE load

**Evidence.** A 2017 review found 36 studies testing validity or reliability of the CR-10 session-RPE method and concluded it is valid and reliable across sports, sexes, ages and levels [1]. Correlations with heart-rate load in that review's tables include tennis r = 0.74 overall (0.99 official matches, 0.57 simulated matches), swimming 0.55-0.94, basketball 0.70-0.85. A team-sport meta-analysis (295 athletes, 10,418 sessions) found sRPE load correlated with total distance at r = 0.79 [2].

**Failure modes.** Validity drops for intermittent, plyometric and speed sessions (taekwondo r = 0.31-0.32, some non-significant) and for resistance sessions (r = 0.25-0.52 against heart-rate load in female soccer) [1]. RPE of the last part of a session can colour the whole rating [5]. Reliability ICCs in the review ranged 0.55 to 0.95 [1]. Very short and very long sessions: no specific source found (unverified).

**Scale.** Foster's method uses the modified CR-10. The 6-20 scale tracks it closely (r = .90) but "producing different absolute numbers" [4]. Use CR-10 only and never convert.

**Timing.** The 30-minute convention is not essential: cyclists' ratings were stable from 5 minutes to 24 hours [6]; boxers showed no difference at 10 vs 30 minutes [5]. Against that, a tennis paper notes that ratings of 5 or more may be reported lower when taken more than 30 minutes after the session, while accepting entries up to 24 hours [9].

**Differential RPE.** Supportive studies exist in team-sport training, but in two elite football teams over a season players rated breathlessness and leg exertion differently in 22% of sessions (range 0-64%) and the authors found "no evidence supporting the utility" [7].

**Implies for Zamor.**
1. Load = CR-10 rating x minutes, per session; store rating, minutes and time of rating separately.
2. Prompt 10-30 minutes after; accept up to 24 hours; flag later entries as "recalled".
3. Tag session type (match, on-court, conditioning, strength). Sum AU across types for the weekly total but always show the breakdown, because AU from strength work is the least trustworthy part.
4. Never compare AU between athletes.

## 3. Acute:chronic workload ratio

**State of the debate.** Gabbett (2016) proposed a 0.8-1.3 "sweet spot" and a ≥1.5 "danger zone", with a caveat that applying this to individual-sport athletes "should be performed with caution" [14]. The critiques since then are substantial:

- The acute week is part of the chronic average, which manufactures a correlation of about 0.5 between them [17].
- The ratio does not do what a ratio is supposed to do ("even when uncoupled, the ratio does not normalize"), the U-shaped curve was not in the original data, and simulated data with no true effect still produced ACWR-injury associations [13].
- EWMA has an initial-value problem and suits tapering sports poorly [18].
- The only cluster-randomised trial (34 youth football teams, 10 months) found no reduction in health problems: relative risk 1.01 (95% CI 0.91 to 1.12) [19].
- The Australian Institute of Sport is reported as advising that the ratio "not be used as an indicator of injury risk" [13] (primary AIS document not opened: unverified).

A 2021 editorial still calls the literature "controversial" and says simple monitoring "should not be abandoned" [16]; a 2025 meta-analysis reports an association but urges caution (abstract only) [16a]. EWMA was more sensitive than rolling averages in some data [16], but that is a comparison of two versions of a contested metric.

**Week-to-week change.** A randomised trial of a graded 10%-rule programme in 532 novice runners found injury incidence of 20.8% vs 20.3% for the standard programme [20]. In a cohort of runners, weekly distance increases above 30% gave a hazard ratio of 1.59 (95% CI 0.96 to 2.66), not significant [21]. Gabbett's 10% and 15% figures came from unpublished observations in rugby league [14]. In adolescent tennis players, each accumulated week above 1.3 times the previous four-week mean of self-reported hours was associated with shoulder complaints (hazard rate ratio 1.26, 95% CI 1.13-1.40); this is observational, the 1.3 cutoff was chosen from clinical experience, and the authors' practical message was weekly consistency [31].

**Implies for Zamor.**
1. Remove the ratio, the number, and any coloured band.
2. Show two lines: recent load (7-day EWMA) and usual load (28-day EWMA), with EWMA_today = load_today x λ + (1 - λ) x EWMA_yesterday and λ = 2/(N+1) [15]. Do not show the 28-day line until 28 days of logging exist.
3. Show "this week vs last week" and "this week vs your previous four-week average" as plain percentages, with the four-week mean excluding the current week.
4. Wording: "Your load this week was 18% above your recent average." Never "spike", "danger", "safe" or "risk".

## 4. Monotony and strain

**What they are.** Monotony = mean daily load over the week divided by the standard deviation of daily load. Strain = weekly load x monotony [1].

**Evidence.** The source is Foster's 1998 observational study of 25 athletes relating illness to individual thresholds [23] (abstract-level only). The 2017 review cites it and one further association and presents no new validation [1]. I found no systematic review supporting either index (search returned none).

**Arithmetic problem** *(judgment)*. The standard deviation is taken over seven values; a very even week sends monotony towards infinity, and the result depends heavily on whether unlogged days are counted as zero.

**Implies for Zamor.** Drop both from the main view. If day-to-day variety is worth showing, show the seven daily bars and the count of rest days, which carry the same information without a derived index.

## 5. What professionals monitor, and what self-report can cover

The 2017 consensus separates external load (what was done) from internal load (how the athlete responded) and recommends both [3]. A survey of high-performance staff found 91% ran a monitoring system, with self-report questionnaires the most common fatigue tool and neuromuscular tests such as jumps second [26]. High-level football clubs rated the real effectiveness of their monitoring lower than its expected effectiveness [27]. A systematic review of 56 studies found subjective measures more sensitive and consistent than objective ones; HRV had only limited, conflicting evidence [24].

In professional tennis development, Tennis Australia collected sRPE for every session through an app because external load systems were not available [9].

| Feasible by self-report | Needs a sensor or test |
|---|---|
| sRPE, duration, session type, match minutes, sets, surface, counts the athlete can track (serves in a basket, pitches, distance, lifts), wellness items, soreness | GPS and accelerometer load, HRV, jump tests, stroke counts in open play, jump counts |

## 6. Tennis

- **Match demands.** Points last about 5-10 s with 10-20 s rest; effective playing time is 20-30% of match time on clay and 10-15% on fast courts; players make about 4 direction changes per point and 300-500 high-intensity efforts in a best-of-three match [11]. A meta-analysis gives about 9.6 m per point for international men and 8.2 m for women (abstract only; surface breakdown unverified) [33].
- **Serve volume.** At the US Open and Orange Bowl, professionals served 43 ± 8 times per set and juniors 39 ± 8, about three first serves per second serve. The authors propose about 40 serves per set as a "unit dose" and about 120 serves and 210 groundstrokes for a three-set match (groundstrokes are an assumption, not a count) [30].
- **Typical loads.** Future top-250 players aged 16-18 averaged, per day in training blocks, 806 ± 251 AU (men) and 779 ± 207 AU (women), and in tournaments 675 ± 160 and 757 ± 202 AU; total daily duration was about 163 minutes in training [9]. Tennis Australia's guidance for elite 15-18 year olds is 16-20 hours of tennis and 6-8 hours off court per week, described by the authors as derived mainly from coaching experience [9]. Published weekly AU norms for tour-level adults: not found.
- **Training vs matches.** Training sessions in juniors did not reproduce tournament demands [32] (search summary). Coaches underestimated athletes' session RPE [8] (search summary).
- **Guidance on counting serves.** No consensus statement or official serve-count limit for tennis was found. The interval programme in [30] is the nearest thing and its authors call it preliminary.

**Implies for Zamor.** Add to a tennis session: type (match singles, match doubles, on-court, serve practice), minutes, sets played, surface, and an optional serve count. When no count is given for a match, offer an estimate of sets x 40 and label it as an estimate [30]. Show weekly serves and weekly match minutes as their own trends.

## 7. Other sports: external load worth capturing

- **Running.** Distance alone is an incomplete load measure; pair distance and duration with sRPE [38] (abstract). Pace zones: no source read.
- **Baseball.** Pitch Smart daily maximums are 50 (ages 7-8), 75 (9-10), 85 (11-12), 95 (13-16) and 105 (17-18), with rest days scaled to pitches thrown; a study of tournament play found most teams out of compliance [39] (table read in a secondary peer-reviewed source; mlb.com refused the fetch). Softball guidance: not searched, unverified.
- **Strength.** Capture sets, reps and load; volume load = sets x reps x load *(standard definition, no source read)*. The reps-in-reserve scale maps RPE 10 to 0 reps left and 9 to 1 left; accuracy worsens further from failure and in longer sets [40][41] (search summaries).
- **Swimming.** sRPE correlated with heart-rate load at r = 0.55-0.94 and with distance at r = 0.37-0.81; capture metres swum [1][43].
- **Soccer.** sRPE load tracks total distance closely (r = 0.79), so sRPE and minutes are a reasonable stand-in without GPS [2].
- **Volleyball and basketball.** Elite male volleyball players averaged 269 jumps per week, counted by accelerometer with video backup [42]. No validation of recalled jump counts was found.
- **Golf.** Not searched.

## 8. Wellness self-report

**Evidence.** Subjective measures responded to load more consistently than objective ones, but the strongest evidence is for multi-item instruments; summing subscales into a total "typically reduced sensitivity" [24]. For single items, a review of 21 studies found associations with load "from no association to a very large association", that none reported the required measure of random variability, and that the summing method and the name "Hooper Index" did not come from the original authors [25]. The original Hooper work was 14 swimmers [25a] (search summary).

**Burden and honesty.** In one institute, measures took about two minutes a day; athletes who thought nobody read their entries gave "dummy responses", and half admitted withholding the truth at times [28]. Self-directed athletes without coach support had compliance of 28 ± 40% (individual) and 8 ± 18% (team), against 84 ± 21% for supported team athletes [28a] (search summary). Zamor's users are mostly self-directed, so this is the central design risk.

**Implies for Zamor.**
1. Five items at most, each on a fixed anchored scale, each trended separately. No total.
2. Present each item against the athlete's own rolling baseline (for example a 28-day mean and spread) and say "lower than your usual", not "low". Individual z-scores are common practice [29] but their reliability for wellness items has not been examined (search summary), so do not attach alerts to them.
3. Under a minute to complete; allow skipping; consider every other day rather than daily [28].
4. Not supported: readiness scores, recovery percentages, any statement that a wellness pattern signals overtraining, illness or injury.

## 9. Body-region load

**Evidence.** No validated method was found for apportioning session load to body regions from self-report. A biomechanics review states that metrics for tissue- or structure-specific loads "that are viable to be measured in the field are still lacking" and that such quantification is "primarily restricted" to the laboratory [34]. A causal-pathways review found a notable absence of validation between current load measures and tissue-level mechanical loads [35] (abstract).

**Implies for Zamor.**
1. Name it for what it is: "Estimated emphasis by body area. Based on coach and physio estimates for each activity, not measured."
2. Show relative share in coarse bands (for example three levels), not AU to the nearest unit per region.
3. Do not compute trends, ratios or week-on-week comparisons per region, and do not place it next to soreness in a way that implies cause.
4. Where a real count exists (serves, pitches, running distance), show the count instead; it is closer to the tissue than a weighted share of sRPE.
5. Publish the weight table and its authorship in the app.

## 10. Making it useful rather than noisy

- **Start from the question.** Practitioner guidance is to choose tools from "what do I want to achieve", and a 2026 review asks that metric selection be "minimal, adequate, and accurate" [29][36]. No source gave a maximum number of metrics.
- **Individual baselines.** Compare the athlete with themselves; published guidance suggests standard deviations, z-scores and smallest worthwhile change together [29]. Specific window lengths and thresholds: unverified.
- **Missing data.** Only 34% of 108 load studies reported whether data were missing, and ignoring gaps distorts every derived metric [37]. For an app *(judgment)*: distinguish "rest day" from "not logged", never treat an unlogged day as zero, and grey out weekly totals and trend lines when coverage is incomplete.
- **Feedback.** Athletes keep logging when the output is useful to them [28a].

**Suggested default view** *(judgment)*: weekly load with breakdown by session type, comparison with last week and the previous four-week mean, the two trend lines, sport-specific counts, and wellness items against own baseline. Everything else behind a tap or removed.

## 11. Youth athletes

The IOC youth consensus attributes overuse injury to "disproportionate training and repetitive homogenous loads" with insufficient rest, recommends diversification and regular recovery, and refers to "safe load thresholds" without giving numbers; it also flags weight and body composition as an area of risk for disordered eating [44]. The American Academy of Pediatrics is reported as recommending one rest day a week and two to three months a year away from any one sport [45] (news coverage only: unverified). The one randomised test of ratio-based load management was in youth players and showed no benefit [19]. Adolescents may under-report pain [31].

No published guidance was found on what a monitoring app should or should not display to minors. *(Judgment)*: for under-18s, no weight or body-composition fields, no comparison with other athletes, no risk or threshold language, rest days shown as a positive, and Pitch Smart shown as a cited reference where relevant.

## 12. What I could not find or verify

1. Full text of the IOC 2016 load consensus (Soligard et al.): publisher returned 403. Its exact wording on ratio thresholds and weekly increments is unverified; [18] states that it recommends the ratio with thresholds.
2. Full text of Impellizzeri et al. 2020 (IJSPP), Lolli et al. 2019, Williams et al. 2017, Foster 1998, Foster 2001, Hooper 1995, Christen 2016, Akenhead and Nassis 2016, Thornton 2019, Jeffries 2020, Kalkhoven 2021: abstracts or search summaries only.
3. The Australian Institute of Sport statement on the ratio: seen only as quoted in [13].
4. MLB Pitch Smart primary page (HTTP 406); figures taken from [39]. A 2021 supplement to the guidelines exists and was not read.
5. Published weekly sRPE norms for adult tour-level tennis players; any official serve-count guideline for tennis.
6. Surface-by-surface match duration from a systematic source.
7. Validation of self-reported jump counts; softball pitching guidance; golf; running pace-zone evidence; lifting tonnage evidence.
8. Evidence on very short or very long sessions as a specific sRPE failure mode.
9. A practitioner-agreed limit on the number of metrics; specific baseline windows or z-score thresholds for wellness items.
10. Any consensus guidance on app wording or display for minors.
11. Authors of the 2026 Sports Medicine review [36]: page required sign-in.
12. Journal names for [9] and [32] are not confirmed (repository copies and truncated search results).

## Citations

Access key: FT = full text read; AB = abstract or repository record; SS = search-result summary only.

1. Haddad M, Stylianides G, Djaoui L, Dellal A, Chamari K. 2017. Session-RPE method for training load monitoring: validity, ecological usefulness, and influencing factors. Front Neurosci 11:612. https://pmc.ncbi.nlm.nih.gov/articles/PMC5673663 (FT)
2. McLaren SJ, Macpherson TW, Coutts AJ, Hurst C, Spears IR, Weston M. 2018. The relationships between internal and external measures of training load and intensity in team sports: a meta-analysis. Sports Med 48(3):641-658. https://opus.lib.uts.edu.au/handle/10453/123669 (AB)
3. Bourdon PC et al. 2017. Monitoring athlete training loads: consensus statement. Int J Sports Physiol Perform 12(Suppl 2):S2161-S2170. https://pubmed.ncbi.nlm.nih.gov/28463642/ (AB)
4. Arney BE et al. 2019. Comparison of RPE (rating of perceived exertion) scales for session RPE. Int J Sports Physiol Perform 14(7). https://research.vu.nl/en/publications/comparison-of-rpe-rating-of-perceived-exertion-scales-for-session/ (AB)
5. Uchida MC et al. 2014. Does the timing of measurement alter session-RPE in boxers? J Sports Sci Med 13:59-65. https://pmc.ncbi.nlm.nih.gov/articles/PMC3918568 ; and Fanchini M et al. 2015. Effect of training-session intensity distribution on session RPE in soccer players. Int J Sports Physiol Perform. (both SS)
6. Christen J, Foster C, Porcari JP, Mikat RP. 2016. Temporal robustness of the session rating of perceived exertion. Int J Sports Physiol Perform 11(8):1088-1093. (SS; no stable URL retrieved)
7. Houtmeyers KC et al. Differential ratings of perceived exertion in elite football (two teams, one season). Record: https://lirias.kuleuven.be/retrieve/659250 ; supportive work by McLaren SJ, Smith A, Spears IR, Weston M: https://research.tees.ac.uk/en/publications/a-detailed-quantification-of-differential-ratings-of-perceived-ex-3/ (SS; year and journal not confirmed)
8. Murphy AP, Duffield R, Kellett A, Reid M. 2014. Comparison of athlete-coach perceptions of internal and external load markers for elite junior tennis training. Int J Sports Physiol Perform. https://opus.cloud1.lib.uts.edu.au/bitstream/10453/34277/3/Murphy.%20et%20al.%202014%20IJSPP%20coach%20v%20athlete.pdf (SS)
9. Perri T, Duffield R, Murphy A, Mabon T, Reid M. 2023. Periodisation in professional tennis: a macro to micro analysis of load management strategies within a cluttered calendar. (Journal not confirmed.) https://opus.lib.uts.edu.au/handle/10453/159653 (FT, accepted manuscript)
10. Murphy AP, Duffield R, Kellett A, Gescheit D, Reid M. 2015. The effect of predeparture training loads on posttour physical capacities in high-performance junior tennis players. Int J Sports Physiol Perform. https://opus.lib.uts.edu.au/bitstream/10453/138286/1/Murphy%20et%20al%202015%20IJSPP.pdf (FT, accepted manuscript; RPE collected 30 min after all sessions)
11. Fernandez J, Mendez-Villanueva A, Pluim BM. 2006. Intensity of tennis match play. Br J Sports Med 40(5):387-391. https://pmc.ncbi.nlm.nih.gov/articles/PMC2653872/ (FT)
12. Gomes RV et al. 2013. Monitoring training loads, stress, immune-endocrine responses and performance in tennis players. Biol Sport 30(3):173-180. https://pmc.ncbi.nlm.nih.gov/articles/PMC3944572 (FT)
13. Impellizzeri FM, McCall A, Ward P, Bornn L, Coutts AJ. 2020. Training load and its role in injury prevention, part 2: conceptual and methodologic pitfalls. J Athl Train 55(9):893-901. https://pmc.ncbi.nlm.nih.gov/articles/PMC7534938 (FT, first 100k characters)
14. Gabbett TJ. 2016. The training-injury prevention paradox: should athletes be training smarter and harder? Br J Sports Med 50(5):273-280. https://pmc.ncbi.nlm.nih.gov/articles/PMC4789704/ (FT)
15. Impellizzeri FM, Tenan MS, Kempton T, Novak A, Coutts AJ. 2020. Acute:chronic workload ratio: conceptual issues and fundamental pitfalls. Int J Sports Physiol Perform 15(6):907-913. https://opus.lib.uts.edu.au/handle/10453/141898 (AB); EWMA proposal: Williams S, West S, Cross MJ, Stokes KA. 2017. Better way to determine the acute:chronic workload ratio? Br J Sports Med 51(3):209-210. https://pubmed.ncbi.nlm.nih.gov/27650255/ (SS; the λ = 2/(N+1) form was read in a search summary of a citing review)
16. Zouhal H, Boullosa D, Ramirez-Campillo R, Ali A, Granacher U. 2021. Editorial: Acute:chronic workload ratio: is there scientific evidence? Front Physiol 12:669687. https://pmc.ncbi.nlm.nih.gov/articles/PMC8138569/ (FT)
16a. Acute to chronic workload ratio (ACWR) for predicting sports injury risk: a systematic review and meta-analysis. 2025. https://pubmed.ncbi.nlm.nih.gov/41029871/ (SS; authors not retrieved)
17. Lolli L et al. 2019. Mathematical coupling causes spurious correlation within the conventional acute-to-chronic workload ratio calculations. Br J Sports Med 53(15):921-922. https://bjsm.bmj.com/content/53/15/921 (SS)
18. Wang C, Vargas JT, Stokes T, Steele R, Shrier I. 2020. Analyzing activity and injury: lessons learned from the acute:chronic workload ratio. Sports Med 50(7):1243-1254. Preprint: https://arxiv.org/abs/1907.05326 (AB)
19. Dalen-Lorentsen T, Bjørneboe J, Clarsen B, Vagle M, Fagerland MW, Andersen TE. 2021. Does load management using the acute:chronic workload ratio prevent health problems? A cluster randomised trial of 482 elite youth footballers of both sexes. Br J Sports Med 55(2):108-114. https://nih.brage.unit.no/nih-xmlui/handle/11250/2720692 (SS; participant count and page range in the title line not confirmed)
20. Buist I et al. 2008. No effect of a graded training program on the number of running-related injuries in novice runners. Am J Sports Med 36(1):33-39. https://research.rug.nl/en/publications/no-effect-of-a-graded-training-program-on-the-number-of-running-r/ (AB)
21. Nielsen RØ et al. 2014. Excessive progression in weekly running distance and risk of running-related injuries. J Orthop Sports Phys Ther. https://vbn.aau.dk/da/publications/excessive-progression-in-weekly-running-distance-and-risk-of-runn (AB)
22. See [14] for the source of the 10% and 15% figures.
23. Foster C. 1998. Monitoring training in athletes with reference to overtraining syndrome. Med Sci Sports Exerc 30:1164-1168. https://www.sponet.de/sponet/Record/4001707 (SS). Original sRPE method: Foster C et al. 2001. A new approach to monitoring exercise training. J Strength Cond Res 15(1):109-115 (not opened; bibliographic details not checked against a primary source this session).
24. Saw AE, Main LC, Gastin PB. 2016. Monitoring the athlete training response: subjective self-reported measures trump commonly used objective measures: a systematic review. Br J Sports Med 50(5):281-291. https://pmc.ncbi.nlm.nih.gov/articles/PMC4789708 (FT, first 100k characters)
25. Duignan C, Doherty C, Caulfield B, Blake C. 2020. Single-item self-report measures of team-sport athlete wellbeing and their relationship with training load: a systematic review. J Athl Train 55(9):944-953. https://pmc.ncbi.nlm.nih.gov/articles/PMC7534939 (FT; author list beyond first author not confirmed)
25a. Hooper SL et al. 1995. Markers for monitoring overtraining and recovery. Med Sci Sports Exerc 27:106-112. https://pubmed.ncbi.nlm.nih.gov/7898325/ (SS)
26. Taylor K et al. 2012. Fatigue monitoring in high performance sport: a survey of current trends. J Aust Strength Cond 20(1):12-23. https://www.sponet.de/sponet/Record/4024682?lng=en (SS)
27. Akenhead R, Nassis GP. 2016. Training load and player monitoring in high-level football: current practice and perceptions. Int J Sports Physiol Perform 11(5):587-593. https://pubmed.ncbi.nlm.nih.gov/26456711/ (SS)
28. Saw AE, Main LC, Gastin PB. 2015. Monitoring athletes through self-report: factors influencing implementation. J Sports Sci Med 14(1):137-146. https://pmc.ncbi.nlm.nih.gov/articles/PMC4306765 (FT)
28a. Saw AE, Main LC, Gastin PB. 2015. Impact of sport context and support on the use of a self-report measure for athlete monitoring. J Sports Sci Med 14(4):732-739. https://www.jssm.org/jssm-14-732.xml-abst (SS)
29. Gabbett TJ et al. 2017. The athlete monitoring cycle: a practical guide to interpreting and applying training monitoring data. Br J Sports Med 51(20):1451-1452. https://www.pubmed.gov/28646100/ (SS); Thornton HR, Delaney JA, Duthie GM, Dascombe BJ. 2019. Developing athlete monitoring systems in team sports: data analysis and visualization. Int J Sports Physiol Perform 14(6):698-705. https://vuir.vu.edu.au/38606/ (AB); wellness z-score reliability remark from: Measurement characteristics of athlete monitoring tools in professional Australian football, https://opus.lib.uts.edu.au/bitstream/10453/142301/2/ (SS; authors not retrieved)
30. Myers NL, Sciascia AD, Kibler WB, Uhl TL. 2016. Volume-based interval training program for elite tennis players. Sports Health 8(6):536-540. https://pmc.ncbi.nlm.nih.gov/articles/PMC5089352 (FT)
31. Johansson F, Cools A, Gabbett T, Fernandez-Fernandez J, Skillgate E. 2021. Association between spikes in external training load and shoulder injuries in competitive adolescent tennis players: the SMASH cohort study. Sports Health 14(1):103-110. https://pmc.ncbi.nlm.nih.gov/articles/PMC8655479/ (FT)
32. Fleming JA, Field A, Lui S, Naughton RJ, Harper LD. 2022. The demands of training and match-play on elite and highly trained junior tennis players: a systematic review. (Journal not confirmed.) https://e-space.mmu.ac.uk/630650 (SS)
33. Pluim BM et al. 2023. Physical demands of tennis across the different court surfaces, performance levels and sexes: a systematic review with meta-analysis. Sports Med 53:807-836. https://repository.up.ac.za/handle/2263/89432 (AB)
34. Verheul J, Nedergaard NJ, Vanrenterghem J, Robinson MA. 2020. Measuring biomechanical loads in team sports: from lab to field. Sci Med Football. doi:10.1080/24733938.2019.1709654. https://researchonline.ljmu.ac.uk/11996/ (FT, preprint)
35. Kalkhoven JT, Watsford ML, Coutts AJ, Edwards WB, Impellizzeri FM. 2021. Training load and injury: causal pathways and future directions. Sports Med 51:1137-1150. https://link.springer.com/article/10.1007/s40279-020-01413-6 (AB)
36. Narrative review on individualised athlete monitoring. 2026. Sports Med. https://link.springer.com/article/10.1007/s40279-026-02417-4 (SS; authors and title not retrieved)
37. Systematic review and simulation of missing training-load data (34% of 108 studies reported missingness). https://pmc.ncbi.nlm.nih.gov/articles/PMC8057705 (SS; attribution of this URL to that finding not confirmed); Benson LC, Stilling C, Owoeye OBA, Emery CA. 2021. J Sports Sci Med 20:188. https://jssm.org/20-2-188.p_d_f (SS)
38. Paquette MR, Napier C, Willy RW, Stellingwerff T. 2020. Moving beyond weekly "distance": optimizing quantification of training load in runners. J Orthop Sports Phys Ther 50(10):564-569. https://pubmed.ncbi.nlm.nih.gov/32741325/ (AB)
39. Greiner JJ, Trotter CA, Walczak BE, Hetzel SJ, Baer GS. 2021. Pitching behaviors in youth baseball: comparison with the Pitch Smart guidelines. Orthop J Sports Med 9(11). https://pmc.ncbi.nlm.nih.gov/articles/PMC8581780 (FT); primary guideline: https://www.mlb.com/pitch-smart/pitching-guidelines (not retrievable)
40. Helms ER, Cronin J, Storey A, Zourdos MC. 2016. Application of the repetitions in reserve-based rating of perceived exertion scale for resistance training. Strength Cond J. https://openrepository.aut.ac.nz/items/92cefeac-7c32-44f1-bfbc-f48f4a5dd8cf/full (SS)
41. Lea JWD et al. 2022. Validity of RPE during resistance exercise: meta-analysis. Sports Med Open. https://link.springer.com/article/10.1186/s40798-021-00386-8 (SS; title paraphrased)
42. Rabello LM, Zwerver J, Stewart RE, van den Akker-Scheek I, Brink MS. 2019. Patellar tendon structure responds to load over a 7-week preseason in elite male volleyball players. Scand J Med Sci Sports 29(7):992-999. https://pmc.ncbi.nlm.nih.gov/articles/PMC6850050 (FT)
43. Wallace LK, Slattery KM, Coutts AJ. 2009. The ecological validity and application of the session-RPE method for quantifying training loads in swimming. J Strength Cond Res 23(1):33-38. https://opus.lib.uts.edu.au/handle/10453/9495 (AB)
44. Bergeron MF et al. 2015. International Olympic Committee consensus statement on youth athletic development. Br J Sports Med 49(13):843-851. https://bjsm.bmj.com/content/49/13/843.full (FT via Australian Sports Commission copy)
45. American Academy of Pediatrics. 2024. Overuse injuries, overtraining, and burnout in young athletes (clinical report). Pediatrics. https://pubmed.ncbi.nlm.nih.gov/38247370/ (SS)
46. Soligard T et al. 2016. How much is too much? (Part 1) International Olympic Committee consensus statement on load in sport and risk of injury. Br J Sports Med 50(17):1030-1041. https://pubmed.ncbi.nlm.nih.gov/27535989/ (AB only; see section 12)
