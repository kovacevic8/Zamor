"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { logout } from "@/lib/api/endpoints";

/** Logs out (`POST /auth/logout`) and goes to /login; `loggingOut` is true while the call runs. */
export function useLogout(): { loggingOut: boolean; logOut: () => Promise<void> } {
  const router = useRouter();
  const [loggingOut, setLoggingOut] = useState(false);

  async function logOut() {
    setLoggingOut(true);
    try {
      await logout();
    } catch {
      // The cookie may already be gone; either way the athlete asked to leave.
    }
    router.replace("/login");
    router.refresh();
  }

  return { loggingOut, logOut };
}
