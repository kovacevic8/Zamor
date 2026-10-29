import Image from "next/image";
import Link from "next/link";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { ComingBlock, ComingTag } from "./Coming";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";

/** The mono section number above a heading: "02 / How it works". */
export function SectionLabel({ children, className }: { children: string; className?: string }) {
  return <p className={cn("site-label text-muted", className)}>{children}</p>;
}

/** A large light heading with one emphasised word: `start` <em>`accent`</em> `end`. */
export function DisplayHeading({
  id,
  start,
  accent,
  end,
  className,
  size = "text-[40px] sm:text-5xl lg:text-[60px]",
}: {
  id: string;
  start: string;
  accent?: string;
  end?: string;
  className?: string;
  /** The font-size classes (`cn` does not merge conflicting utilities, so they are one prop). */
  size?: string;
}) {
  return (
    <h2 id={id} className={cn("site-display", size, className)}>
      {start}
      {accent ? (
        <>
          {" "}
          <em className="site-em">{accent}</em>
        </>
      ) : null}
      {end ? ` ${end}` : null}
    </h2>
  );
}

/** Max width and side gutters shared by every section (16px at 375, 56px from `lg`). */
export function Wrap({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("mx-auto w-full max-w-[1320px] px-4 sm:px-8 lg:px-14", className)}>{children}</div>;
}

/** "01 / The idea": the one-paragraph description, its second half muted. */
export function IdeaSection() {
  const { idea } = LANDING_COPY;
  return (
    <section aria-label={idea.label} className="py-24 lg:py-36">
      <Wrap className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-[72px]">
        <SectionLabel className="site-reveal lg:mt-3">{idea.label}</SectionLabel>
        <p className="site-reveal text-[28px] leading-[1.2] font-normal tracking-[-0.03em] sm:text-4xl lg:text-[44px] lg:leading-[1.18]">
          {idea.lead} <span className="text-muted">{idea.leadMuted}</span>
        </p>
      </Wrap>
    </section>
  );
}

/** "09 / Every sport": the full-bleed photo band with the sports list (Phase 7). */
export function SportsBand() {
  const { sports, strip } = LANDING_COPY;
  return (
    <section aria-labelledby="sports-heading" className="site-dark relative isolate overflow-hidden bg-[#26332B] text-white">
      <Image src="/img/vital/forest-light.jpg" alt="" fill sizes="100vw" className="-z-20 object-cover" />
      <div
        aria-hidden="true"
        className="absolute inset-0 -z-10 bg-[linear-gradient(180deg,rgba(10,17,14,0.62),rgba(10,17,14,0.78))]"
      />
      <Wrap className="flex min-h-[560px] flex-col items-center justify-center gap-7 py-24 text-center lg:min-h-[680px]">
        <SectionLabel className="site-reveal">{sports.label}</SectionLabel>
        <DisplayHeading
          id="sports-heading"
          start={sports.titleStart}
          accent={sports.titleAccent}
          className="site-reveal max-w-[820px]"
          size="text-5xl sm:text-6xl lg:text-[76px]"
        />
        <p className="site-reveal max-w-[480px] text-[17px] leading-[1.55] text-white/90">{sports.body}</p>
        <ul aria-label={sports.listLabel} className="site-reveal flex max-w-[760px] flex-wrap justify-center gap-2">
          {strip.map((sport) => (
            <li
              key={sport}
              className="site-glass-dark site-mono rounded-full px-4 py-2.5 text-xs tracking-[0.08em] text-white uppercase"
            >
              {sport}
            </li>
          ))}
        </ul>
      </Wrap>
    </section>
  );
}

/** A row of the roles list: the role in the heavier weight and what they do, muted. */
function RoleRow({ role, note, marker }: { role: string; note: string; marker: string }) {
  return (
    <li className="grid gap-1 border-b border-border px-1 py-4 sm:grid-cols-[200px_minmax(0,1fr)] sm:items-baseline sm:gap-6 sm:px-2">
      <p className="inline-flex items-center gap-2.5 text-lg font-medium tracking-[-0.01em]">
        <span className={marker} aria-hidden="true" />
        {role}
      </p>
      <p className="text-[15px] leading-[1.5] text-muted">{note}</p>
    </li>
  );
}

/**
 * "02 / The team": who is on the athlete's team. The roles that exist today, then the roles and
 * teams still being built in one block labelled "Coming in early access". Live rows have a solid
 * dot, coming rows a dashed one, and the label says it in words (never shape or colour alone).
 */
export function TeamSection() {
  const { team } = LANDING_COPY;
  return (
    <section id={LANDING_ANCHORS.team} aria-labelledby="team-heading" className="pb-24 lg:pb-36">
      <Wrap className="grid gap-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-[72px]">
        <div className="site-reveal flex flex-col gap-5 lg:sticky lg:top-10 lg:self-start">
          <SectionLabel>{team.label}</SectionLabel>
          <DisplayHeading id="team-heading" start={team.titleStart} accent={team.titleAccent} />
          <p className="max-w-[440px] text-base leading-[1.6] text-muted">{team.body}</p>
        </div>
        <div className="flex flex-col gap-10">
          <div className="site-reveal">
            <h3 id="team-live" className="site-label mb-3 text-[11px] text-muted">
              {team.liveLabel}
            </h3>
            <ul aria-labelledby="team-live" className="border-t border-border">
              {team.live.map((row) => (
                <RoleRow key={row.role} role={row.role} note={row.note} marker="h-2 w-2 rounded-full bg-[#0F1F1A]" />
              ))}
            </ul>
          </div>
          <ComingBlock className="site-reveal flex flex-col gap-4">
            <ComingTag className="self-start" />
            <p className="text-[15px] leading-[1.5] text-muted">{team.comingNote}</p>
            <ul aria-label={LANDING_COPY.comingLabel} className="border-t border-border">
              {team.coming.map((row) => (
                <RoleRow
                  key={row.role}
                  role={row.role}
                  note={row.note}
                  marker="h-2 w-2 rounded-full border-2 border-dashed border-[#4F5D57]"
                />
              ))}
            </ul>
            <div className="site-card flex flex-col gap-2 p-5 sm:p-6">
              <h3 className="text-xl leading-snug font-medium">{team.teams.title}</h3>
              <p className="text-[15px] leading-[1.5] text-muted">{team.teams.body}</p>
            </div>
          </ComingBlock>
        </div>
      </Wrap>
    </section>
  );
}

/**
 * "07 / The athlete's memory" (Phase 7c, all coming): the section is one `ComingBlock` with its
 * label under the heading; the photo tile carries a labelled example of the timeline's entries
 * (kinds and who added them, no numbers).
 */
export function MemorySection() {
  const { memory } = LANDING_COPY;
  return (
    <section id={LANDING_ANCHORS.memory} aria-labelledby="memory-heading" className="py-24 lg:py-36">
      <Wrap>
        <ComingBlock className="grid items-stretch gap-10 lg:grid-cols-2 lg:gap-[72px]">
          <div className="flex flex-col justify-center gap-8">
            <div className="site-reveal flex flex-col gap-5">
              <SectionLabel>{memory.label}</SectionLabel>
              <DisplayHeading id="memory-heading" start={memory.titleStart} accent={memory.titleAccent} />
              <ComingTag className="self-start" />
              <p className="max-w-[480px] text-base leading-[1.6] text-muted">{memory.body}</p>
            </div>
            <ul className="site-reveal grid gap-4 sm:grid-cols-2">
              {memory.items.map((item) => (
                <li key={item.title} className="site-card flex flex-col gap-2 p-5">
                  <h3 className="text-lg leading-snug font-medium">{item.title}</h3>
                  <p className="text-[15px] leading-[1.5] text-muted">{item.body}</p>
                </li>
              ))}
            </ul>
          </div>
          <div className="site-zoom site-reveal relative min-h-[420px] overflow-hidden rounded-[28px] bg-[#3A3A33] lg:min-h-[600px]">
            <Image
              src="/img/vital/window-calm.jpg"
              alt=""
              fill
              sizes="(min-width: 1024px) 50vw, 100vw"
              className="object-cover object-[50%_50%]"
            />
            <div className="site-glass-light absolute inset-x-3 bottom-3 rounded-[20px] p-5 sm:inset-x-5 sm:bottom-5 sm:p-[22px]">
              <p className="site-label mb-3 text-[11px] text-muted">{memory.example.label}</p>
              <ol className="flex flex-col">
                {memory.example.entries.map((entry) => (
                  <li
                    key={entry.kind}
                    className="flex items-baseline justify-between gap-3 border-b border-[#0F1F1A]/10 py-2.5 last:border-b-0"
                  >
                    <span className="text-[15px] font-medium">{entry.kind}</span>
                    <span className="text-right text-[13px] text-muted">{entry.detail}</span>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </ComingBlock>
      </Wrap>
    </section>
  );
}

/**
 * "03 / Accounts for everyone": anyone who supports an athlete signs up with the same account.
 * What coaches, physios and parents can do today, then what is coming in one labelled block,
 * and a link to /signup.
 */
export function AccountsSection() {
  const { accounts } = LANDING_COPY;
  return (
    <section id={LANDING_ANCHORS.accounts} aria-labelledby="accounts-heading" className="bg-[#EAE5DC] py-24 lg:py-32">
      <Wrap className="flex flex-col gap-10 lg:gap-14">
        <div className="site-reveal flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <div className="flex max-w-[680px] flex-col gap-5">
            <SectionLabel>{accounts.label}</SectionLabel>
            <DisplayHeading id="accounts-heading" start={accounts.titleStart} accent={accounts.titleAccent} />
            <p className="max-w-[560px] text-base leading-[1.6] text-muted" data-testid="accounts-body">
              {accounts.body}
            </p>
          </div>
          <Link
            href="/signup"
            className="site-btn inline-flex min-h-[52px] items-center justify-center gap-3 self-start rounded-full bg-[#0F1F1A] px-6 text-[15px] font-medium text-[#F4F1EC] hover:bg-[#143C33] lg:self-end"
          >
            {accounts.cta}
            <span className="site-arrow" aria-hidden="true">
              →
            </span>
          </Link>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {accounts.groups.map((group) => (
            <article key={group.title} className="site-card site-reveal flex flex-col gap-3 p-6">
              <h3 className="text-xl leading-snug font-medium">{group.title}</h3>
              <ul className="flex flex-col gap-2">
                {group.items.map((item) => (
                  <li key={item} className="flex gap-2.5 text-[15px] leading-[1.5] text-muted">
                    <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#0F1F1A]" aria-hidden="true" />
                    {item}
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </div>
        <ComingBlock className="site-reveal flex flex-col gap-4 rounded-[28px] border border-dashed border-[#4F5D57] p-6">
          <ComingTag className="self-start" />
          <ul className="grid gap-2 md:grid-cols-3 md:gap-6">
            {accounts.coming.map((item) => (
              <li key={item} className="flex gap-2.5 text-[15px] leading-[1.5]">
                <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full border border-current" aria-hidden="true" />
                {item}
              </li>
            ))}
          </ul>
        </ComingBlock>
      </Wrap>
    </section>
  );
}

/**
 * "05 / The AI": what it does today, what is coming (one labelled block), and its principles.
 * No accuracy claims, no prediction, no medical role.
 */
export function AiSection() {
  const { ai } = LANDING_COPY;
  return (
    <section id={LANDING_ANCHORS.ai} aria-labelledby="ai-heading" className="site-dark bg-[#0A110E] py-24 text-white lg:py-32">
      <Wrap className="grid gap-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-[72px]">
        <div className="site-reveal flex flex-col gap-5 lg:sticky lg:top-10 lg:self-start">
          <SectionLabel>{ai.label}</SectionLabel>
          <DisplayHeading id="ai-heading" start={ai.titleStart} accent={ai.titleAccent} />
          <p className="max-w-[440px] text-base leading-[1.6] text-white/80">{ai.body}</p>
          <div className="mt-2 rounded-[20px] border border-white/15 p-5">
            <h3 id="ai-principles" className="site-label mb-3 text-[11px] text-white/80">
              {ai.principlesLabel}
            </h3>
            <ul aria-labelledby="ai-principles" className="flex flex-col gap-2" data-testid="ai-principles">
              {ai.principles.map((principle) => (
                <li key={principle} className="flex gap-2.5 text-[15px] leading-[1.5] text-white">
                  <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#8FE3B9]" aria-hidden="true" />
                  {principle}
                </li>
              ))}
            </ul>
          </div>
        </div>
        <div className="flex flex-col gap-8">
          <ul className="border-t border-white/15">
            {ai.live.map((item) => (
              <li
                key={item.title}
                className="site-reveal grid gap-1 border-b border-white/15 px-1 py-6 sm:grid-cols-[220px_minmax(0,1fr)] sm:items-baseline sm:gap-6 sm:px-2"
              >
                <h3 className="text-xl leading-snug font-medium">{item.title}</h3>
                <p className="text-[15px] leading-[1.55] text-white/80">{item.body}</p>
              </li>
            ))}
          </ul>
          <ComingBlock className="site-reveal flex flex-col gap-4">
            <ComingTag tone="dark" className="self-start" />
            <ul className="border-t border-white/15">
              {ai.coming.map((item) => (
                <li
                  key={item.title}
                  className="grid gap-1 border-b border-white/15 px-1 py-6 sm:grid-cols-[220px_minmax(0,1fr)] sm:items-baseline sm:gap-6 sm:px-2"
                >
                  <h3 className="text-xl leading-snug font-medium">{item.title}</h3>
                  <p className="text-[15px] leading-[1.55] text-white/80">{item.body}</p>
                </li>
              ))}
            </ul>
          </ComingBlock>
        </div>
      </Wrap>
    </section>
  );
}

/** "04 / How it works": the photo with the athlete's example log in a glass panel, and the steps. */
export function HowItWorks() {
  const { how } = LANDING_COPY;
  return (
    <section id={LANDING_ANCHORS.howItWorks} aria-labelledby="how-heading" className="pb-24 lg:pb-36">
      <Wrap className="grid items-stretch gap-10 lg:grid-cols-2 lg:gap-[72px]">
        <div className="site-zoom site-reveal relative min-h-[460px] overflow-hidden rounded-[28px] bg-[#C9532E] lg:min-h-[680px]">
          <Image
            src="/img/vital/tennis-clay-court.jpg"
            alt=""
            fill
            sizes="(min-width: 1024px) 50vw, 100vw"
            className="object-cover object-[70%_60%]"
          />
          <div className="site-glass-light absolute inset-x-3 bottom-3 rounded-[20px] p-5 sm:inset-x-5 sm:bottom-5 sm:p-[22px]">
            <p className="site-label mb-3 text-[11px] text-muted">{how.card.label}</p>
            <dl className="grid grid-cols-3 gap-3 sm:gap-4">
              {how.card.fields.map((field) => (
                <div key={field.name}>
                  <dt className="site-mono text-[11px] text-muted">{field.name}</dt>
                  <dd className="mt-1 text-lg leading-none font-medium tracking-[-0.02em] sm:text-[22px]">
                    {field.value}
                  </dd>
                </div>
              ))}
            </dl>
            <p className="mt-4 border-t border-[#0F1F1A]/10 pt-3 text-xs text-muted">
              {how.card.note}
            </p>
          </div>
        </div>

        <div className="flex flex-col justify-between gap-10 lg:py-4">
          <div className="site-reveal flex flex-col gap-5">
            <SectionLabel>{how.label}</SectionLabel>
            <DisplayHeading id="how-heading" start={how.titleStart} accent={how.titleAccent} />
          </div>
          <ol className="border-t border-border">
            {how.steps.map((step) => {
              const className =
                "site-reveal grid grid-cols-[44px_minmax(0,1fr)] gap-4 border-b border-border px-1 py-6 transition-colors hover:bg-[#143C33]/[0.04] sm:grid-cols-[56px_minmax(0,1fr)] sm:px-2";
              const content = (
                <>
                  <span className="site-mono pt-1 text-[13px] text-muted" aria-hidden="true">
                    {step.number}
                  </span>
                  <div>
                    <h3 className="mb-1.5 text-xl leading-tight font-medium tracking-[-0.01em]">{step.title}</h3>
                    <p className="text-[15px] leading-[1.55] text-muted">{step.body}</p>
                    {step.coming ? <ComingTag className="mt-3" /> : null}
                  </div>
                </>
              );
              return step.coming ? (
                <ComingBlock as="li" key={step.number} className={className}>
                  {content}
                </ComingBlock>
              ) : (
                <li key={step.number} className={className}>
                  {content}
                </li>
              );
            })}
          </ol>
        </div>
      </Wrap>
    </section>
  );
}
