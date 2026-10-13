"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Button, ErrorMessage, Spinner } from "@/components/ui";
import { PAGE_TITLE_CLASS } from "@/components/ui/PageTitle";
import { getLegalDocument } from "@/lib/api/endpoints";
import type { LegalDocument, LegalKind } from "@/lib/api/types";
import { LEGAL_COPY } from "@/lib/legal/copy";
import { inlineText, parseMarkdown } from "@/lib/legal/markdown";
import { Markdown } from "./Markdown";

type State = { kind: "loading" } | { kind: "error" } | { kind: "ready"; document: LegalDocument };

/**
 * `/privacy` and `/terms`: the owner-written document from `GET /legal/{kind}`, rendered by the
 * allowlisted Markdown renderer (never as HTML). Public: works signed in or out, and a failed
 * request never redirects to log in.
 */
export function LegalScreen({ kind }: { kind: LegalKind }) {
  const [state, setState] = useState<State>({ kind: "loading" });

  const load = useCallback(() => {
    let active = true;
    getLegalDocument(kind).then(
      (document) => {
        if (active) setState({ kind: "ready", document });
      },
      () => {
        if (active) setState({ kind: "error" });
      },
    );
    return () => {
      active = false;
    };
  }, [kind]);

  useEffect(() => load(), [load]);

  const blocks = useMemo(
    () => (state.kind === "ready" ? parseMarkdown(state.document.content_markdown) : []),
    [state],
  );

  if (state.kind === "loading") {
    return (
      <>
        <h1 className={PAGE_TITLE_CLASS}>{LEGAL_COPY.titles[kind]}</h1>
        <Spinner label={LEGAL_COPY.loading} className="mt-6" />
      </>
    );
  }
  if (state.kind === "error") {
    return (
      <>
        <h1 className={PAGE_TITLE_CLASS}>{LEGAL_COPY.titles[kind]}</h1>
        <ErrorMessage className="mt-4">{LEGAL_COPY.loadFailed}</ErrorMessage>
        <Button
          variant="secondary"
          className="mt-4"
          onClick={() => {
            setState({ kind: "loading" });
            load();
          }}
        >
          {LEGAL_COPY.retry}
        </Button>
      </>
    );
  }

  // A leading "# Title" becomes the page's h1; otherwise the fixed title is used.
  const [first, ...rest] = blocks;
  const ownTitle = first?.kind === "heading" && first.level === 1 ? inlineText(first.children) : null;
  const body = ownTitle ? rest : blocks;

  return (
    <article aria-labelledby="legal-title">
      {state.document.is_template ? (
        <p
          role="note"
          data-testid="legal-draft-notice"
          className="mb-4 rounded-lg border border-border bg-accent-soft px-4 py-3 text-sm font-semibold text-foreground"
        >
          {LEGAL_COPY.draftNotice}
        </p>
      ) : null}
      <h1 id="legal-title" className={PAGE_TITLE_CLASS}>
        {ownTitle ?? LEGAL_COPY.titles[kind]}
      </h1>
      <p className="mt-1 text-xs text-muted">
        {LEGAL_COPY.version} {state.document.version}
      </p>
      {/* Without its own "# Title" the document's "#" sections nest under the fixed h1 as h2. */}
      <Markdown blocks={body} headingOffset={ownTitle ? 0 : 1} />
      <p className="mt-8">
        <Link href="/" className="inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline">
          {LEGAL_COPY.home}
        </Link>
      </p>
    </article>
  );
}
