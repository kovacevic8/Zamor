import { InfoDisclosure } from "@/components/ui";
import { APP_NAME } from "@/lib/brand";

export const ABOUT_ESTIMATES_LABEL = "About these estimates";

/**
 * The rule-set versions behind a screen's estimates, one tap away instead of a footer line on
 * the primary screens. The versions line keeps its exact wording ("Knowledge base version ... ·
 * Engine version ...").
 */
export function AboutEstimates({ kbVersion, engineVersion, className }: { kbVersion: string; engineVersion: string; className?: string }) {
  return (
    <InfoDisclosure summary={ABOUT_ESTIMATES_LABEL} className={className} data-testid="about-estimates">
      <p>
        Every number here is estimated from what you logged, using {APP_NAME}&rsquo;s activity knowledge base
        and load engine. The versions say which rules were used.
      </p>
      <p data-testid="about-estimates-versions">
        Knowledge base version {kbVersion} · Engine version {engineVersion}
      </p>
    </InfoDisclosure>
  );
}
