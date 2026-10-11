/**
 * Whether the signed-in athlete is under 18 today, from the date of birth (the API recomputes
 * this on every request in the athlete's timezone; the UI uses the device's date, which can be
 * a day off around a birthday: the API is the authority, the UI only picks copy and options).
 */
import type { AthleteOut } from "@/lib/api/types";

export function ageOn(dateOfBirth: string, today: string): number | null {
  const birth = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateOfBirth);
  const now = /^(\d{4})-(\d{2})-(\d{2})$/.exec(today);
  if (!birth || !now) return null;
  const [, by, bm, bd] = birth.map(Number) as [number, number, number, number];
  const [, ny, nm, nd] = now.map(Number) as [number, number, number, number];
  const hadBirthday = nm > bm || (nm === bm && nd >= bd);
  return ny - by - (hadBirthday ? 0 : 1);
}

export function isMinorOn(athlete: Pick<AthleteOut, "date_of_birth" | "is_minor">, today: string | null): boolean {
  if (today === null) return athlete.is_minor;
  const age = ageOn(athlete.date_of_birth, today);
  return age === null ? athlete.is_minor : age < 18;
}
