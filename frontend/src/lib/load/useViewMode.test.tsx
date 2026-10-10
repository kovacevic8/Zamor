import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { readViewMode, useViewMode, writeViewMode } from "./useViewMode";

describe("useViewMode", () => {
  afterEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  it("starts simple, remembers the choice per screen in localStorage", () => {
    const { result } = renderHook(() => useViewMode("today"));
    expect(result.current[0]).toBe("simple");
    act(() => result.current[1]("detailed"));
    expect(result.current[0]).toBe("detailed");
    expect(window.localStorage.getItem("zamor.view.today")).toBe("detailed");

    // Another screen is independent.
    const body = renderHook(() => useViewMode("body"));
    expect(body.result.current[0]).toBe("simple");

    // The same screen picks the remembered value up after mount.
    const again = renderHook(() => useViewMode("today"));
    expect(again.result.current[0]).toBe("detailed");
  });

  it("ignores unknown stored values and survives a throwing storage", () => {
    window.localStorage.setItem("zamor.view.trends", "weird");
    expect(readViewMode("trends")).toBe("simple");

    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(readViewMode("trends")).toBe("simple");
    expect(() => writeViewMode("trends", "detailed")).not.toThrow();
    const { result } = renderHook(() => useViewMode("trends"));
    act(() => result.current[1]("detailed"));
    expect(result.current[0]).toBe("detailed");
  });
});
