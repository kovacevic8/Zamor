import Link from "next/link";
import { LandingFooter } from "@/components/landing/LandingFooter";
import { LANDING_ANCHORS } from "@/components/landing/copy";
import { Zeta } from "@/components/landing/parts";
import { APP_NAME } from "@/lib/brand";
import { cn } from "@/lib/cn";
import { SITE_HREF } from "@/lib/siteLink";
import { SCIENCE_ANCHORS, SCIENCE_COPY, SCIENCE_LEVELS, type ScienceSection } from "./copy";

/**
 * The Science page (`/science`, owner 2026-12-03): the one place that holds the method, the
 * evidence and the limits, so no other screen has to explain them. Public, and the same page for
 * a signed-in visitor, who gets "Back to the app" in place of the log in and early-access links.
 *
 * It is set in the landing page's black band (`.z .blk`, src/app/landing.css, plus
 * src/app/science/science.css): the public site's own look, and dark like the app it is opened
 * from. Server-rendered and still: nothing waits hidden for a scroll. `main#main` is the skip
 * link's target; the section ids are `SCIENCE_ANCHORS`, which other screens link to.
 */
export function SciencePage({ signedIn = false, className }: { signedIn?: boolean; className?: string }) {
  const { hero, sections, sources, toc } = SCIENCE_COPY;
  const contents = [...sections, sources];
  return (
    <div data-theme="site" id={LANDING_ANCHORS.top} className={cn("z sci", className)}>
      <div className="zi">
        <ScienceTop signedIn={signedIn} />
        <main id="main" className="blk">
          <section className="sec sci-hero" aria-labelledby="science-heading">
            <p className="s14 mut">{hero.eyebrow}</p>
            <h1 id="science-heading">{hero.title}</h1>
            <p className="sci-sum">{hero.summary}</p>
            <dl className="dash sci-facts">
              {hero.facts.map((fact) => (
                <div key={fact.label}>
                  <dt className="s14 mut">{fact.label}</dt>
                  <dd>{fact.value}</dd>
                </div>
              ))}
            </dl>
          </section>
          <div className="sec flush">
            <div className="rule g12">
              <nav className="c4 stick sci-toc" aria-label={toc.label}>
                <ol>
                  {contents.map((section) => (
                    <li key={section.id}>
                      <a href={`#${section.id}`}>
                        <span className="step" aria-hidden="true">
                          {section.number}
                        </span>
                        {section.title}
                      </a>
                    </li>
                  ))}
                </ol>
              </nav>
              <div className="c8 sci-secs">
                {sections.map((section) => (
                  <Section key={section.id} section={section} />
                ))}
                <Sources />
              </div>
            </div>
          </div>
        </main>
        <LandingFooter home={signedIn ? SITE_HREF : "/"} />
      </div>
    </div>
  );
}

/** The header: the wordmark, and either the public links or the way back into the app. */
function ScienceTop({ signedIn }: { signedIn: boolean }) {
  const { header } = SCIENCE_COPY;
  const home = signedIn ? SITE_HREF : "/";
  return (
    <div className="top dk">
      <header className="hd">
        <Link className="wm" href={home} aria-label={header.home}>
          <Zeta />
          {APP_NAME}
        </Link>
        <nav className="nav" aria-label={header.label}>
          <Link href={home}>{header.homeLink}</Link>
          {signedIn ? null : <Link href="/login">{header.login}</Link>}
        </nav>
        {signedIn ? (
          // `/` with the session cookie goes to the account's home (src/proxy.ts).
          <Link className="pill" href="/">
            {header.backToApp}
          </Link>
        ) : (
          <Link className="pill" href={`/#${LANDING_ANCHORS.earlyAccess}`}>
            {header.cta}
          </Link>
        )}
      </header>
    </div>
  );
}

function SectionHead({ section }: { section: Pick<ScienceSection, "id" | "number" | "title" | "status" | "lead"> }) {
  return (
    <>
      <div className="sci-meta">
        <span className="step" aria-hidden="true">
          {section.number}
        </span>
        <span className="tag">{section.status}</span>
      </div>
      <h2 id={`${section.id}-heading`}>{section.title}</h2>
      <p className="sci-lead">{section.lead}</p>
    </>
  );
}

function Section({ section }: { section: ScienceSection }) {
  // The limits read as a list of what is not done, closed by the one thing to do instead.
  const asList = section.id === SCIENCE_ANCHORS.limits;
  const body = asList ? section.paragraphs.slice(0, -1) : section.paragraphs;
  return (
    <section id={section.id} className="sci-sec" aria-labelledby={`${section.id}-heading`}>
      <SectionHead section={section} />
      {section.id === SCIENCE_ANCHORS.sessionLoad ? <Example /> : null}
      {section.id === SCIENCE_ANCHORS.levels ? <LevelScale /> : null}
      {section.facts ? (
        <dl className="sci-figs">
          {section.facts.map((fact) => (
            <div key={fact.label}>
              <dt className="s14 mut">{fact.label}</dt>
              <dd>{fact.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {asList ? (
        <>
          <ul className="sci-list">
            {body.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
          <p className="sci-close">{section.paragraphs[section.paragraphs.length - 1]}</p>
        </>
      ) : (
        <div className="sci-text">
          {body.map((paragraph) => (
            <p key={paragraph}>{paragraph}</p>
          ))}
        </div>
      )}
    </section>
  );
}

/** The worked example of session load, as one large sum. */
function Example() {
  const { example } = SCIENCE_COPY;
  const terms = [example.minutes, example.effort, example.load];
  return (
    <figure className="sci-sum-fig">
      <p className="vh">{example.spoken}</p>
      <div className="sci-eq" aria-hidden="true">
        {terms.map((term, index) => (
          <span key={term.unit} className="sci-term">
            {index > 0 ? <i>{index === 1 ? "×" : "="}</i> : null}
            <b>{term.value}</b>
            <small>{term.unit}</small>
          </span>
        ))}
      </div>
      <figcaption className="s14 mut" aria-hidden="true">
        <span className="tag">{example.label}</span> {example.title}
      </figcaption>
    </figure>
  );
}

/** The five levels in the app's own colours, each with its word and where it starts. */
function LevelScale() {
  return (
    <ol className="sci-scale" aria-label={SCIENCE_COPY.levels.label}>
      {SCIENCE_LEVELS.map((level) => (
        <li key={level.key} className={`lv-${level.key}`}>
          <b>{level.name}</b>
          <span className="s14 mut">{level.from}</span>
        </li>
      ))}
    </ol>
  );
}

function Sources() {
  const { sources } = SCIENCE_COPY;
  const { model, own } = sources;
  return (
    <section id={sources.id} className="sci-sec" aria-labelledby={`${sources.id}-heading`}>
      <SectionHead section={sources} />
      <div className="sci-text">
        <p>{sources.intro}</p>
      </div>
      <ol className="sci-refs">
        {sources.references.map((reference) => (
          <li key={reference.citation}>
            <p className="sci-cite">{reference.citation}</p>
            <p className="s14 mut">
              {sources.usedFor}: {reference.use}
            </p>
            <span className="tag">{sources.read[reference.read]}</span>
          </li>
        ))}
      </ol>
      <h3>{own.title}</h3>
      <ul className="sci-list">
        {own.items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
      <h3>{model.title}</h3>
      <div className="sci-text">
        <p>{model.body}</p>
        <p>
          “{model.attribution}” (
          <a className="lnk" href={model.licenceUrl} rel="noopener noreferrer">
            {model.licenceLabel}
          </a>
          ).
        </p>
        <p>{model.figure}</p>
      </div>
    </section>
  );
}
