"use client";

import { useEffect, useState } from "react";
import { ACCOUNT_DELETED_MESSAGE, ACCOUNT_DELETED_PARAM, ACCOUNT_DELETED_VALUE } from "@/lib/account/copy";

/**
 * The neutral line the landing page shows after the delete flow sent the athlete to
 * `/?account=deleted`. Read on the client after mount, so the landing page stays static.
 */
export function AccountDeletedNotice({
  className = "mx-auto w-full max-w-lg px-4 pt-4",
  cardClassName = "rounded-card border border-border bg-surface px-4 py-3 text-base font-semibold",
}: {
  /** The wrapper's placement classes (the landing hero passes its own). */
  className?: string;
  /** The line's surface classes; it must stay solid and readable wherever it is placed. */
  cardClassName?: string;
} = {}) {
  const [show, setShow] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reads the URL once after hydration
    setShow(params.get(ACCOUNT_DELETED_PARAM) === ACCOUNT_DELETED_VALUE);
  }, []);

  return (
    <div role="status" aria-live="polite" className={show ? className : "sr-only"}>
      {show ? (
        <p className={cardClassName} data-testid="account-deleted-notice">
          {ACCOUNT_DELETED_MESSAGE}
        </p>
      ) : null}
    </div>
  );
}
