/**
 * The app's background (design/zamor-handoff `.glow`): two soft gradients fixed behind every
 * screen, a peach light from the top right and a faint mint one from the left, on the near-black
 * canvas. Still, so there is nothing to turn off under reduced motion. Decorative only
 * (`aria-hidden`).
 */
export function AppAmbient() {
  return <div aria-hidden="true" className="app-glow" data-testid="app-ambient" />;
}
