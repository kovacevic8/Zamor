// Adds the jest-dom matchers (toBeInTheDocument, toHaveAccessibleName, ...) to vitest's expect.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, expect } from "vitest";
// axe-core accessibility matcher (`toHaveNoViolations`); types in src/types/vitest-axe.d.ts.
import * as axeMatchers from "vitest-axe/matchers";

expect.extend(axeMatchers);

afterEach(() => {
  cleanup();
});
