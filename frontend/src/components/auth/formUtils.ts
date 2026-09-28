/** Reads named string fields out of a form. Missing fields become "". */
export function readFields<Field extends string>(
  form: HTMLFormElement,
  fields: readonly Field[],
): Record<Field, string> {
  const data = new FormData(form);
  const out = {} as Record<Field, string>;
  for (const field of fields) {
    const value = data.get(field);
    out[field] = typeof value === "string" ? value : "";
  }
  return out;
}

/** Moves focus to the first field that has an error so screen readers announce it. */
export function focusFirstInvalid(
  form: HTMLFormElement,
  errors: Partial<Record<string, string>>,
  order: readonly string[],
): void {
  const first = order.find((field) => errors[field]);
  if (!first) return;
  const element = form.querySelector<HTMLElement>(`[name="${first}"]`);
  element?.focus();
}
