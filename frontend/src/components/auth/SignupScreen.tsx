"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { getLegalVersions, signup } from "@/lib/api/endpoints";
import type { LegalVersions } from "@/lib/api/types";
import { LEGAL_UNAVAILABLE_ERROR } from "@/lib/auth/copy";
import { landingPath } from "@/lib/home/landing";
import { SignupForm } from "./SignupForm";
import { toSubmitError } from "./submitError";
import type { SignupValues, SubmitError } from "./validation";

/**
 * Owns the `POST /auth/signup` request; the cookie is set by the response, so on success the
 * athlete is logged in. The legal versions the athlete agrees to are the ones current when the
 * form opened (`GET /legal`); if the documents changed before submit (`422
 * legal_not_accepted`), the new versions are fetched and the box must be ticked again.
 */
export function SignupScreen() {
  const router = useRouter();
  const [submitError, setSubmitError] = useState<SubmitError | undefined>(undefined);
  const legalRef = useRef<LegalVersions | null>(null);

  useEffect(() => {
    let cancelled = false;
    getLegalVersions()
      .then((versions) => {
        if (!cancelled) legalRef.current = versions;
      })
      .catch(() => {
        // Fetched again on submit.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function currentVersions(): Promise<LegalVersions | null> {
    if (legalRef.current) return legalRef.current;
    try {
      legalRef.current = await getLegalVersions();
    } catch {
      return null;
    }
    return legalRef.current;
  }

  async function handleSubmit(values: SignupValues): Promise<void> {
    setSubmitError(undefined);
    const legal = await currentVersions();
    if (!legal) {
      setSubmitError({ code: "legal_unavailable", message: LEGAL_UNAVAILABLE_ERROR });
      return;
    }
    let destination: string;
    try {
      const response = await signup({
        ...values,
        accepted_terms_version: legal.terms_version,
        accepted_privacy_version: legal.privacy_version,
      });
      destination = landingPath(response.user.primary_use);
    } catch (error) {
      const next = toSubmitError(error);
      if (next.code === "legal_not_accepted") {
        // The documents changed: forget the old versions and read the new ones for the next try.
        legalRef.current = null;
        void currentVersions();
      }
      setSubmitError(next);
      return;
    }
    router.replace(destination);
    router.refresh();
  }

  return <SignupForm onSubmit={handleSubmit} submitError={submitError} />;
}
