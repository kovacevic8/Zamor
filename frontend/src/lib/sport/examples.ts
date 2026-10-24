/**
 * Example log lines for the Today prompt (Phase 7, docs/ROADMAP.md Phase 7 item 4): the
 * composer's placeholder and the "try describing it differently" line show examples from the
 * athlete's own sports, main sport first. Plain descriptions of training only (docs/SAFETY_AND_LANGUAGE.md):
 * durations, counts, effort words; never a body part, a number of load, or anything about pain.
 */
import type { AthleteOut, Sport } from "@/lib/api/types";

/** Two or three lines per sport; the first is the one shown as the placeholder. */
export const SPORT_EXAMPLES: Record<Sport, readonly [string, string, ...string[]]> = {
  tennis: [
    "90 min on clay, side to side drills, then 3x8 squats at 60 kg",
    "Won 6-4 7-5, about 80 serves, felt hard",
    "60 min tennis, felt hard",
  ],
  running: [
    "45 min easy run, then 6x200 m strides",
    "10 km tempo run, felt hard",
    "Long run, 90 min, easy",
  ],
  strength: [
    "Squats 4x5 at 80 kg, bench 3x8, then core work",
    "Deadlifts 5x3 heavy, pull-ups 3x8, 50 min",
    "Full body strength, 60 min, moderate",
  ],
  soccer: [
    "90 min match, played the full game, felt hard",
    "Training: 30 min passing drills, 20 min small-sided games, sprints",
    "Shooting practice 45 min, then 3x8 lunges",
  ],
  basketball: [
    "Two hours of practice, lots of jumping and shooting",
    "Game, about 30 minutes on court, felt hard",
    "Free throws and defensive slides, 60 min, easy",
  ],
  swimming: [
    "3,000 m freestyle, mostly aerobic, 60 min",
    "Sprint set 10x50 m, then 1 km easy pull",
    "Butterfly technique 45 min, moderate",
  ],
  baseball: [
    "Pitched 4 innings, about 60 pitches, then batting practice",
    "Fielding drills 45 min and 100 swings",
    "Game, played the whole thing, felt moderate",
  ],
  softball: [
    "Pitched 3 innings, about 50 pitches, then light catch",
    "Batting practice 100 swings and infield drills, 60 min",
    "Game, played the whole thing, felt moderate",
  ],
  golf: [
    "18 holes walking, then 40 balls on the range",
    "Range session, 120 balls, mostly driver",
    "9 holes, easy, then putting for 30 min",
  ],
  volleyball: [
    "Two hours of practice, lots of jumping and serving",
    "Match, 4 sets, felt hard",
    "Serve and block drills 60 min, then 3x10 squat jumps",
  ],
  track_field: [
    "Sprint session 6x60 m, then plyos",
    "Throws practice, 40 throws, then lifting",
    "Hurdles technique 60 min, moderate",
  ],
  cycling: [
    "2 h endurance ride, mostly easy",
    "Intervals 5x5 min hard on the trainer, 60 min total",
    "Hill repeats, 90 min, felt hard",
  ],
  other: [
    "60 min training session, felt hard",
    "45 min skills practice, then 3x8 squats at 60 kg",
    "Easy 30 min session",
  ],
};

/** Shown when the profile is not known yet (or outside the signed-in shell). */
export const FALLBACK_SPORTS: readonly Sport[] = ["strength"];

/** The athlete's sports, main sport first; `FALLBACK_SPORTS` without a profile. */
export function athleteSports(athlete: Pick<AthleteOut, "primary_sport" | "secondary_sports"> | null | undefined): readonly Sport[] {
  if (!athlete) return FALLBACK_SPORTS;
  return [athlete.primary_sport, ...athlete.secondary_sports.filter((sport) => sport !== athlete.primary_sport)];
}

/**
 * Example lines for the given sports, round robin so every sport shows: the first line of the
 * main sport, then the first line of each other sport, then the second lines, and so on; at
 * most `limit` lines, never a repeat.
 */
export function logExamples(sports: readonly Sport[], limit = 3): string[] {
  const list = sports.length > 0 ? sports : FALLBACK_SPORTS;
  const lines: string[] = [];
  const longest = Math.max(...list.map((sport) => SPORT_EXAMPLES[sport].length));
  for (let index = 0; index < longest; index += 1) {
    for (const sport of list) {
      const line = SPORT_EXAMPLES[sport][index];
      if (line !== undefined && !lines.includes(line)) lines.push(line);
    }
  }
  return lines.slice(0, limit);
}

/** The composer placeholder: "e.g. <first example>" and, when there is one, "or: <second>". */
export function logPlaceholder(sports: readonly Sport[]): string {
  const [first, second] = logExamples(sports, 2);
  if (!first) return "";
  return second ? `e.g. ${first}\nor: ${second}` : `e.g. ${first}`;
}

/** The short example in the "couldn't read that" message: the main sport's shortest line. */
export function shortExample(sports: readonly Sport[]): string {
  const sport = sports[0] ?? FALLBACK_SPORTS[0] ?? "other";
  const lines = SPORT_EXAMPLES[sport];
  return [...lines].sort((a, b) => a.length - b.length)[0] ?? lines[0];
}

/**
 * "We couldn't read that. Try describing it differently, for example: “60 min tennis, felt
 * hard”. Your text is still here." with an example from the athlete's main sport.
 */
export function parseFailureMessage(sports: readonly Sport[]): string {
  return `We couldn't read that. Try describing it differently, for example: “${shortExample(sports)}”. Your text is still here.`;
}
