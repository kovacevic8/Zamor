import Link from "next/link";
import type { ReactNode } from "react";
import { SCIENCE_ANCHORS, scienceHref } from "@/components/science/copy";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";
import { FaqList } from "./FaqList";
import { Img, Phone, Tag, Words, Zeta } from "./parts";
import { SimpleDetailedTabs } from "./SimpleDetailedTabs";
import type { ImageKey } from "./images";

/*
 * The landing page's sections, one component each, in the order and with the class names of the
 * design handoff (design/zamor-handoff/landing.html; styles in src/app/landing.css). The numbers
 * are the handoff's; 4 (the big list), 10 (the principle quote) and 11 (the views statement) were
 * dropped on 2026-12-03 for a shorter page. Sections 12 (tabs) and 18 (form) hold client components.
 */

const WIDE = "(min-width: 720px) 66vw, 100vw";
const FULL = "100vw";

/** 1. Hero: the small line and the two-tone H1. `notice` is the account-deleted line. */
export function Hero({ notice }: { notice?: ReactNode }) {
  const { hero } = LANDING_COPY;
  return (
    <section className="hero" aria-labelledby="hero-heading">
      {notice ? <div className="note">{notice}</div> : null}
      <p className="s14 mut lbl rv">{hero.eyebrow}</p>
      <h1 id="hero-heading" className="h40 rv">
        <span>
          {hero.titleStart} {hero.titleAccent}
        </span>{" "}
        <span className="t2">{hero.titleMuted}</span>
      </h1>
    </section>
  );
}

/** 2. Hero media: one large picture with the app's Today screen standing in it. */
export function HeroMedia() {
  const { hero } = LANDING_COPY;
  return (
    <section className="sec flush" style={{ paddingBottom: 0 }}>
      <figure className="rv">
        <div className="pic media">
          <Img name="01-hero" alt={hero.mediaAlt} className="kb" sizes={FULL} priority />
          <div className="sweep" />
          <div className="ctr">
            <Phone screen="simple" alt={hero.shotAlt} className="fl" />
          </div>
          <div className="tr">
            <Tag>{hero.exampleData}</Tag>
          </div>
        </div>
        <figcaption className="s14 mut" style={{ marginTop: 14 }} data-testid="hero-sports">
          {hero.sports}
        </figcaption>
      </figure>
    </section>
  );
}

/** One drawn mark per sport, in the order of `LANDING_COPY.strip`. */
const SPORT_MARKS: readonly ReactNode[] = [
  <><circle cx="12" cy="12" r="9" /><path d="M5.5 5.8c3.2 3.4 3.2 9 0 12.4M18.5 5.8c-3.2 3.4-3.2 9 0 12.4" /></>,
  <path key="m1" d="M5 19l5-14M11 19l5-14M17 19l3-8" />,
  <path key="m2" d="M3 12h18M6.5 7v10M17.5 7v10M3.5 9.5v5M20.5 9.5v5" />,
  <><circle cx="12" cy="12" r="9" /><path d="M12 8l3.8 2.8-1.4 4.4H9.6l-1.4-4.4z" /></>,
  <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3v18M5.6 5.6c3 3.2 3 9.6 0 12.8M18.4 5.6c-3 3.2-3 9.6 0 12.8" /></>,
  <path key="m3" d="M3 9c2-2 4-2 6 0s4 2 6 0 4-2 6 0M3 15c2-2 4-2 6 0s4 2 6 0 4-2 6 0" />,
  <><circle cx="12" cy="12" r="9" /><path d="M7 4.6c2 4.6 2 10.2 0 14.8M17 4.6c-2 4.6-2 10.2 0 14.8" /></>,
  <><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="4" /></>,
  <path key="m4" d="M9 21V3l9 4-9 4M5 21h8" />,
  <><circle cx="12" cy="12" r="9" /><path d="M12 3c0 5 3 8 8.5 9M12 12c-4 1-6.5 3.5-7 6.6M12 12c1.5 4 0 7-3 8.5" /></>,
  <><circle cx="12" cy="13.5" r="7.5" /><path d="M12 13.5V9.5M10 3h4M12 3v3" /></>,
  <><path d="M4 18a8 8 0 0 1 16 0" /><circle cx="12" cy="6" r="2" /></>,
];

/** 3. The sports wall (where the reference shows client logos): one line, then the sports the region estimates cover. */
export function SportsWall() {
  const { sports, strip } = LANDING_COPY;
  return (
    <section className="sec">
      <p className="mut rv" style={{ maxWidth: 560, margin: "0 auto", textAlign: "center" }}>
        {sports.body}
      </p>
      <ul className="wall rv" aria-label={sports.listLabel}>
        {strip.map((sport, index) => (
          <li key={sport} className="mk">
            <svg className="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
              {SPORT_MARKS[index % SPORT_MARKS.length]}
            </svg>
            {sport}
          </li>
        ))}
      </ul>
    </section>
  );
}

const ROUNDS = ["20-round-1", "20-round-2", "20-round-3", "20-round-4"] as const;

/** 5. The centred statement on black. */
export function Statement() {
  const { idea } = LANDING_COPY;
  return (
    <section className="sec blk">
      <div className="stm">
        <div className="faces rv" aria-hidden="true">
          {ROUNDS.map((name) => (
            <Img key={name} name={name} sizes="40px" />
          ))}
        </div>
        <p className="lite wr">
          <Words lead={idea.lead} muted={idea.leadMuted} />
        </p>
        <div className="rv">
          <Link className="pill lt" href={scienceHref()}>
            {idea.cta}
          </Link>
        </div>
      </div>
    </section>
  );
}

/** The step pictures: 03, 05 and 06 are illustrations (`scripts/make-site-pictures.py`), each with its text alternative. */
const STEP_PICTURES: readonly { image: ImageKey; alt: "describe" | "review" | "estimate" | "compare" }[] = [
  { image: "03-how-describe", alt: "describe" },
  { image: "04-how-review", alt: "review" },
  { image: "05-how-estimate", alt: "estimate" },
  { image: "06-how-compare", alt: "compare" },
];

/** 6. How it works: the heading stays put while the four steps scroll past. */
export function HowItWorks() {
  const { how, idea } = LANDING_COPY;
  return (
    <section className="sec blk flush" id={LANDING_ANCHORS.howItWorks}>
      <div className="rule g12">
        <h2 className="h24 c5 stick rv">
          {how.titleStart} <span className="t2">{`${how.titleAccent} ${how.titleEnd}`}</span>
        </h2>
        <div className="c7 rows">
          {how.steps.map((step, index) => {
            const picture = STEP_PICTURES[index]!;
            return (
              <div key={step.number} className="row rv">
                <div className="pic">
                  <Img name={picture.image} alt={idea.alts[picture.alt]} sizes="(min-width: 720px) 290px, 100vw" />
                </div>
                <div className="tx">
                  <span className="step">{step.number}</span>
                  <h3 className="t18">{step.title}</h3>
                  <p className="mut">{step.body}</p>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}

/** 7. The formula, one line, one example figure, the link to the method, and the court with the example card. */
export function Formula() {
  const { card, formula } = LANDING_COPY.how;
  return (
    <section className="sec blk flush">
      <div className="rule g12" style={{ alignItems: "end" }}>
        <div className="c4 col rv">
          <h2 className="h24">{formula.title}</h2>
          <p className="mut">{formula.body}</p>
          <div className="fig">
            <b>{formula.value}</b>
            <span className="s14 mut">{formula.caption}</span>
          </div>
          <Link className="pill lt" href={scienceHref(SCIENCE_ANCHORS.sessionLoad)}>
            {formula.cta}
          </Link>
        </div>
        <div className="c8 pic court rv">
          <Img name="02-court" alt={formula.alt} sizes={WIDE} />
          <div className="tr">
            {formula.tags.map((tag) => (
              <Tag key={tag}>{tag}</Tag>
            ))}
          </div>
          <div className="card">
            <div className="hdr">
              <span>{formula.cardTitle}</span>
              <Tag>{formula.cardTag}</Tag>
            </div>
            {[card.duration, card.effort, card.load].map((field, index) => (
              <div key={field.name} className="r">
                <span>{field.name}</span>
                <span className={index === 2 ? "w5" : undefined}>{field.value}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

/** 8. What the estimates cover today: four figures in a dashed row (where the reference lists awards). */
export function Tracked() {
  const { tracked } = LANDING_COPY.features;
  const cells = [
    [tracked.regions, tracked.regionsLabel],
    [tracked.structures, tracked.structuresLabel],
    [tracked.activities, tracked.activitiesLabel],
    [tracked.weeks, tracked.weeksLabel],
  ] as const;
  return (
    <section className="sec blk flush">
      <div className="rule g12">
        <h2 className="h24 c4 rv">{tracked.title}</h2>
        <div className="c8 dash rv">
          {cells.map(([value, label]) => (
            <div key={label}>
              <b>{value}</b>
              <span className="s14 mut">{label}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

/** Under a picture: the screen's name and one line. */
function Caption({ name, line }: { name: string; line: string }) {
  return (
    <div className="cap">
      <div className="l">
        <h3 className="s14 w5">{name}</h3>
        <p className="mut">{line}</p>
      </div>
    </div>
  );
}

/** 9. What it actually does: one wide picture, four tall ones, each with its name and one line. */
export function WhatItDoes() {
  const { features } = LANDING_COPY;
  const { alts } = features;
  const tall = [
    { backdrop: "07-backdrop-body", screen: "body", alt: alts.body3d, copy: features.body3d },
    { backdrop: "08-backdrop-decode", screen: "review", alt: alts.decode, copy: features.decode },
    { backdrop: "09-backdrop-voice", screen: "voice", alt: alts.voice, copy: features.voice },
    { backdrop: "10-backdrop-heatmap", screen: "trends", alt: alts.heatmap, copy: features.heatmap },
  ] as const;
  return (
    <section className="sec" id={LANDING_ANCHORS.does} aria-labelledby="does-heading">
      <h2 id="does-heading" className="h32 rv" style={{ maxWidth: 640 }}>
        {features.title} <span className="t2">{features.lede}</span>
      </h2>
      <div className="work">
        <article className="rv">
          <div className="pic wide">
            <Img name="12-backdrop-good-fit" sizes={FULL} />
            <div className="ctr">
              <Phone screen="simple" alt={alts.bodyMap} />
            </div>
          </div>
          <Caption name={features.bodyMap.eyebrow} line={features.bodyMap.title} />
        </article>
        {/* On phones this row scrolls sideways, so it is a named, focusable region. */}
        <div className="four" role="group" aria-label={features.title} tabIndex={0}>
          {tall.map((item) => (
            <article key={item.screen} className="rv">
              <div className="pic tall">
                <Img name={item.backdrop} sizes="(min-width: 720px) 25vw, 82vw" />
                <Phone screen={item.screen} alt={item.alt} className="ctr" />
              </div>
              <Caption name={item.copy.eyebrow} line={item.copy.title} />
            </article>
          ))}
        </div>
        <div className="cta rv">
          <a className="pill" href={`#${LANDING_ANCHORS.earlyAccess}`}>
            {features.cta}
          </a>
        </div>
      </div>
    </section>
  );
}

function Signature({ name, role }: { name: string; role: string }) {
  return (
    <figcaption className="sig rv">
      <span className="mkc">
        <Zeta />
      </span>
      <span className="s14 w5">{name}</span>
      <span className="s14 mut">{role}</span>
    </figcaption>
  );
}

/** 12. Simple or detailed, opening the second black band: two rows and the stage with the matching screen. */
export function SimpleOrDetailed() {
  return (
    <section className="sec blk" id={LANDING_ANCHORS.simpleDetailed} aria-labelledby="simple-detailed-heading">
      <SimpleDetailedTabs />
    </section>
  );
}

/** 13. Private by default: six hairline cells, one short line each. */
export function PrivateByDefault() {
  const { trust } = LANDING_COPY;
  return (
    <section className="sec blk flush" id={LANDING_ANCHORS.privacy}>
      <div className="rule g12">
        <div className="c4 col rv">
          <h2 className="h24">{trust.heading}</h2>
          <p className="s14 mut" style={{ maxWidth: 360 }}>
            {trust.body}
          </p>
        </div>
        <div className="c8 cells rv">
          {trust.cards.map((card, index) => (
            <div key={card.number} className={index === trust.cards.length - 1 && trust.cards.length % 2 === 1 ? "cell full" : "cell"}>
              <b>{card.number}</b>
              <div className="ct">
                <h3 className="w5">{card.title}</h3>
                <p className="s14 mut">{card.body}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

const FLOATING: readonly { screen: ImageKey; style: Record<string, string> }[] = [
  { screen: "body", style: { left: "6%", top: "10%", rotate: "-8deg" } },
  { screen: "review", style: { left: "23%", top: "52%", rotate: "6deg", animationDelay: "-2s" } },
  { screen: "history", style: { left: "44%", top: "-12%", rotate: "4deg", animationDelay: "-4s" } },
  { screen: "detailed", style: { right: "22%", top: "60%", rotate: "-5deg", animationDelay: "-1s" } },
  { screen: "ask", style: { right: "6%", top: "14%", rotate: "7deg", animationDelay: "-3s" } },
];

/** 14. A good fit: who Zamor is for, beside the app's screens floating on a dark picture. */
export function GoodFit() {
  const { goodFit } = LANDING_COPY;
  return (
    <section className="sec blk flush">
      <div className="rule g12" style={{ alignItems: "end" }}>
        <div className="c4 col rv">
          <h2 className="h24">{goodFit.title}</h2>
          <p className="s14 mut">{goodFit.body}</p>
          <a className="pill lt" href={`#${LANDING_ANCHORS.earlyAccess}`}>
            {goodFit.cta}
          </a>
        </div>
        <div className="c8 pic fit rv">
          <Img name="12-backdrop-good-fit" sizes={WIDE} />
          {FLOATING.map((tile) => (
            <div key={tile.screen} className="tile fl" style={tile.style} aria-hidden="true">
              <Img name={tile.screen} sizes="112px" />
            </div>
          ))}
          <p className="line">{goodFit.tag}</p>
        </div>
      </div>
    </section>
  );
}

/** 15. What Zamor does not do, signed by Zamor (where the reference quotes a client); the detail is `/science#limits`. */
export function NumbersStatement() {
  const { quote } = LANDING_COPY;
  return (
    <section className="sec blk flush">
      <div className="rule" style={{ paddingTop: 120 }}>
        <figure className="quote">
          <span className="lg rv">
            <Zeta />
            {quote.source}
          </span>
          <blockquote className="q32 wr" style={{ margin: 0 }}>
            <Words lead={quote.lead} muted={quote.muted} quoted />
          </blockquote>
          <Signature name={quote.source} role={quote.role} />
        </figure>
        <div className="cta rv" style={{ marginTop: 32 }}>
          <Link className="pill lt" href={scienceHref(SCIENCE_ANCHORS.limits)}>
            {LANDING_COPY.nav.science}
          </Link>
        </div>
      </div>
    </section>
  );
}

/**
 * The card pictures, in the order of the cards: a real screenshot of the screen each card is
 * about, in the phone frame on a dark ground (owner 2026-12-04; before that illustrations).
 */
const CARD_SCREENS: readonly ImageKey[] = ["review", "body", "trends", "checkin", "session", "ask", "sharing"];

/** 16. Everything you log, in one record: the seven feature cards, one line each. */
export function FeatureCards() {
  const { product } = LANDING_COPY;
  return (
    <section className="sec" id={LANDING_ANCHORS.features} aria-labelledby="features-heading">
      <h2 id="features-heading" className="h24 rv">
        {product.titleStart} {product.titleAccent}
      </h2>
      <div className="cards" role="group" aria-labelledby="features-heading" tabIndex={0}>
        {product.cards.map((card, index) => {
          const slot = index % CARD_SCREENS.length;
          return (
            <article key={card.title} className="cd rv">
              <div className="pic shot">
                <Phone screen={CARD_SCREENS[slot]!} alt={product.alts[slot]!} />
              </div>
              <h3 className="w5">{card.title}</h3>
              <p className="s14 mut">{card.body}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
}

/** 17. Have questions? */
export function Questions() {
  const { faq } = LANDING_COPY;
  return (
    <section className="sec flush" id={LANDING_ANCHORS.questions}>
      <div className="rule g12">
        <h2 className="h24 c4 rv">{faq.title}</h2>
        <FaqList />
      </div>
    </section>
  );
}
