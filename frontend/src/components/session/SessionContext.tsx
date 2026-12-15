import type { SessionDetail } from "@/lib/api/types";
import {
  SESSION_CONTEXT_LABEL,
  describeAverageHeartRate,
  describeSincePrevious,
  heatTag,
} from "@/lib/session/context";
import { weatherOf } from "@/lib/tennis/weather";

type SessionContextProps = {
  session: Pick<
    SessionDetail,
    "temperature_band" | "humidity_band" | "indoor" | "hours_since_previous_session" | "avg_hr_pct_of_max"
  >;
};

/**
 * The lines beside a saved session's effort and load (the medical-biomechanics review, 4.1 and
 * 4.6): the conditions as one tag ("Hot · humid · outdoors"), "18 h after your previous
 * session", and the average heart rate as a share of the entered maximum. ("Rated 30 hours
 * after" sits beside the rating itself, in the Session block.) Each is a description of what
 * was logged: no level, no zone, no multiplier. Renders nothing when the session carries none.
 */
export function SessionContext({ session }: SessionContextProps) {
  const lines = [
    { key: "heat", text: heatTag(weatherOf(session)) },
    { key: "since-previous", text: describeSincePrevious(session.hours_since_previous_session) },
    { key: "average-heart-rate", text: describeAverageHeartRate(session.avg_hr_pct_of_max) },
  ].filter((line): line is { key: string; text: string } => line.text !== null);
  if (lines.length === 0) return null;
  return (
    <ul aria-label={SESSION_CONTEXT_LABEL} className="flex flex-col gap-1 text-sm" data-testid="session-context">
      {lines.map((line) => (
        <li key={line.key} data-testid={`session-context-${line.key}`}>
          {line.text}
        </li>
      ))}
    </ul>
  );
}
