// Adds the jest-dom matchers (toBeInTheDocument, toHaveAccessibleName, ...) to vitest's expect.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => {
  cleanup();
});
