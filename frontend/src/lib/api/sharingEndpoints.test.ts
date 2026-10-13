import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  acceptGuardianLink,
  approveGuardianGrant,
  cancelGuardianLink,
  cancelGuardianSideLink,
  createGrant,
  createGuardianInvite,
  acceptInvitation,
  declineInvitation,
  getAccessLog,
  getSharedMatches,
  getSharedSessions,
  getSharedSoreness,
  getSharedWeeklyLoad,
  getSharedWellness,
  getSharingSummary,
  listGrants,
  listGuardianLinks,
  listGuardianMinors,
  listInvitations,
  listSharedAthletes,
  patchGrant,
  redeemGuardianCode,
  revokeGrant,
  revokeGuardianGrant,
} from "./endpoints";

/** docs/API.md "Sharing (Phase 5)", "Guardian links", "Shared reads", "Access log": paths, methods, bodies. */
describe("sharing endpoints", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    fetchMock.mockReset();
    fetchMock.mockImplementation(() => Promise.resolve(new Response("{}", { status: 200, headers: { "Content-Type": "application/json" } })));
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function lastCall(): { url: string; method: string | undefined; body: unknown } {
    const [url, init] = fetchMock.mock.calls.at(-1)!;
    return { url: String(url), method: init?.method, body: typeof init?.body === "string" ? JSON.parse(init.body) : undefined };
  }

  it.each([
    ["listGrants", () => listGrants(), "/api/v1/sharing/grants", undefined],
    ["getSharingSummary", () => getSharingSummary(), "/api/v1/sharing/summary", undefined],
    ["getAccessLog", () => getAccessLog(50, 50), "/api/v1/sharing/access-log?limit=50&offset=50", undefined],
    ["revokeGrant", () => revokeGrant("g/1"), "/api/v1/sharing/grants/g%2F1/revoke", "POST"],
    ["listInvitations", () => listInvitations(), "/api/v1/sharing/invitations", undefined],
    ["declineInvitation", () => declineInvitation("g1"), "/api/v1/sharing/invitations/g1/decline", "POST"],
    ["createGuardianInvite", () => createGuardianInvite(), "/api/v1/sharing/guardian-invites", "POST"],
    ["listGuardianLinks", () => listGuardianLinks(), "/api/v1/sharing/guardian-links", undefined],
    ["acceptGuardianLink", () => acceptGuardianLink("l1"), "/api/v1/sharing/guardian-links/l1/accept", "POST"],
    ["cancelGuardianLink", () => cancelGuardianLink("l1"), "/api/v1/sharing/guardian-links/l1/cancel", "POST"],
    ["listGuardianMinors", () => listGuardianMinors(), "/api/v1/guardian/minors", undefined],
    ["approveGuardianGrant", () => approveGuardianGrant("g1", { categories: ["load"], digest: false, ends_at: "2027-01-09T23:59:00Z" }), "/api/v1/guardian/grants/g1/approve", "POST"],
    ["revokeGuardianGrant", () => revokeGuardianGrant("g1"), "/api/v1/guardian/grants/g1/revoke", "POST"],
    ["cancelGuardianSideLink", () => cancelGuardianSideLink("l1"), "/api/v1/guardian/links/l1/cancel", "POST"],
    ["listSharedAthletes", () => listSharedAthletes(), "/api/v1/shared/athletes", undefined],
    ["getSharedSessions", () => getSharedSessions("a1"), "/api/v1/shared/athletes/a1/sessions?limit=20&offset=0", undefined],
    ["getSharedWeeklyLoad", () => getSharedWeeklyLoad("a1", "2026-10-05"), "/api/v1/shared/athletes/a1/load/weekly?start=2026-10-05", undefined],
    ["getSharedWellness", () => getSharedWellness("a1", "2026-09-27", "2026-10-10"), "/api/v1/shared/athletes/a1/wellness?start=2026-09-27&end=2026-10-10", undefined],
    ["getSharedSoreness", () => getSharedSoreness("a1", "2026-09-27", "2026-10-10"), "/api/v1/shared/athletes/a1/soreness?start=2026-09-27&end=2026-10-10", undefined],
    ["getSharedMatches", () => getSharedMatches("a1"), "/api/v1/shared/athletes/a1/matches?limit=20&offset=0", undefined],
  ])("%s calls %s", async (_name, call, url, method) => {
    await call();
    expect(lastCall().url).toBe(url);
    expect(lastCall().method).toBe(method);
  });

  it("acceptInvitation posts what the invitation showed", async () => {
    const body = { role: "coach" as const, categories: ["training" as const, "load" as const], digest: false, ends_at: "2027-03-01T12:00:00Z" };
    await acceptInvitation("g/1", body);
    expect(lastCall()).toEqual({ url: "/api/v1/sharing/invitations/g%2F1/accept", method: "POST", body });
  });

  it("createGrant posts the GrantCreate body and patchGrant sends only the given keys", async () => {
    const body = {
      grantee_email: "kim@example.com",
      role: "coach" as const,
      categories: ["load" as const],
      purpose: "Autumn block",
      ends_at: "2027-01-09T23:59:00.000Z",
      digest: false,
    };
    await createGrant(body);
    expect(lastCall()).toEqual({ url: "/api/v1/sharing/grants", method: "POST", body });
    await patchGrant("g1", {});
    expect(lastCall()).toEqual({ url: "/api/v1/sharing/grants/g1", method: "PATCH", body: {} });
  });

  it("approveGuardianGrant posts what the guardian saw (categories, digest, ends_at)", async () => {
    const body = { categories: ["training" as const, "load" as const], digest: true, ends_at: "2027-01-09T23:59:00Z" };
    await approveGuardianGrant("g1", body);
    expect(lastCall()).toEqual({ url: "/api/v1/guardian/grants/g1/approve", method: "POST", body });
  });

  it("redeemGuardianCode posts the code as typed (the API ignores case, spaces and dashes)", async () => {
    await redeemGuardianCode("k7qm 3txh-pwa9");
    expect(lastCall()).toEqual({ url: "/api/v1/guardian/redeem", method: "POST", body: { code: "k7qm 3txh-pwa9" } });
  });
});
