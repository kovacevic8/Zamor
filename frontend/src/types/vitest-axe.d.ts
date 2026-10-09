/**
 * `vitest-axe` ships types for the pre-1.0 `Vi` global namespace only; this registers its
 * `toHaveNoViolations` matcher with Vitest 5's `expect` (see vitest.setup.ts).
 */
import type { AxeMatchers } from "vitest-axe/matchers";

declare module "vitest" {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any, @typescript-eslint/no-empty-object-type, @typescript-eslint/no-unused-vars
  interface Assertion<T = any> extends AxeMatchers {}
  // eslint-disable-next-line @typescript-eslint/no-empty-object-type
  interface AsymmetricMatchersContaining extends AxeMatchers {}
}
