/** Joins class names, dropping falsy values. Small enough that a dependency is not worth it. */
export function cn(...classes: Array<string | false | null | undefined>): string {
  return classes.filter(Boolean).join(" ");
}
