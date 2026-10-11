import type { ReactNode } from "react";

/**
 * Renders a fixed redirect text from the API verbatim, with the helpline numbers it names made
 * tappable (Phase 6 safety review): "text 988" gets an SMS link on "text" and a call link on
 * "988", any other "988" a call link, and "116 123" (Samaritans) a call link. Nothing is added
 * to or removed from the text; only exact matches are linked. Each link's accessible name
 * contains its visible text (WCAG 2.5.3) and says what it does. Links keep the text colour (the
 * calm card's tint is too light for the primary blue) and are marked by a thick underline.
 */
const HELPLINE = /(\btext 988\b|\b988\b|\b116 123\b)/;

const LINK_CLASS =
  "rounded-sm py-2 font-bold text-current underline decoration-2 underline-offset-4 hover:decoration-4 focus-visible:outline-2 focus-visible:outline-offset-2";

function helplineLinks(match: string, key: number): ReactNode {
  if (match === "text 988") {
    return (
      <span key={key}>
        <a href="sms:988" aria-label="Text 988" className={LINK_CLASS} data-testid="helpline-link">
          text
        </a>{" "}
        <a href="tel:988" aria-label="Call 988" className={LINK_CLASS} data-testid="helpline-link">
          988
        </a>
      </span>
    );
  }
  if (match === "988") {
    return (
      <a key={key} href="tel:988" aria-label="Call 988" className={LINK_CLASS} data-testid="helpline-link">
        988
      </a>
    );
  }
  return (
    <a key={key} href="tel:116123" aria-label="Call Samaritans on 116 123" className={LINK_CLASS} data-testid="helpline-link">
      116 123
    </a>
  );
}

/** The text split around helpline numbers; plain strings stay plain. */
export function linkifyHelplines(text: string): ReactNode[] {
  return text.split(HELPLINE).map((part, index) => (index % 2 === 1 ? helplineLinks(part, index) : part));
}

export function HelplineText({ text }: { text: string }) {
  return <p>{linkifyHelplines(text)}</p>;
}
