import Image from "next/image";
import type { ReactNode } from "react";
import { ZETA_PATH } from "@/components/site/ZetaMark";
import { cn } from "@/lib/cn";
import { IMAGES, type ImageKey } from "./images";

/** The Zamor mark (the repo's zeta path) at the handoff's proportions; decorative. */
export function Zeta() {
  return (
    <svg className="zt" viewBox="4.2 2.6 15.6 20.3" aria-hidden="true" focusable="false">
      <path d={ZETA_PATH} />
    </svg>
  );
}

/** One of the page's pictures through `next/image`, at its real pixel size. */
export function Img({
  name,
  alt = "",
  className,
  sizes,
  priority = false,
}: {
  name: ImageKey;
  alt?: string;
  className?: string;
  sizes: string;
  priority?: boolean;
}) {
  const image = IMAGES[name];
  return (
    <Image
      src={image.src}
      width={image.width}
      height={image.height}
      alt={alt}
      sizes={sizes}
      className={className}
      preload={priority}
      fetchPriority={priority ? "high" : undefined}
    />
  );
}

/** A real app screenshot in the CSS phone frame; never baked into a picture. */
export function Phone({ screen, alt, className }: { screen: ImageKey; alt: string; className?: string }) {
  return (
    <div className={cn("ph", className)}>
      <Img name={screen} alt={alt} sizes="330px" />
    </div>
  );
}

export function Tag({ children }: { children: ReactNode }) {
  return <span className="tag">{children}</span>;
}

/**
 * A statement whose words light up one after another when it enters the screen: `lead` in the
 * text colour, `muted` in grey. Each word is a span; the motion script marks the paragraph.
 */
export function Words({ lead, muted, quoted = false }: { lead: string; muted: string; quoted?: boolean }) {
  const first = lead.split(" ");
  const second = muted.split(" ");
  if (quoted) {
    first[0] = `“${first[0] ?? ""}`;
    second[second.length - 1] = `${second[second.length - 1] ?? ""}”`;
  }
  // Flat children: the stylesheet orders the words with `.wr > .w:nth-child(n)`.
  const words = [
    ...first.map((word) => ({ word, grey: false })),
    ...second.map((word) => ({ word, grey: true })),
  ];
  return (
    <>
      {words.flatMap(({ word, grey }, index) => [
        <span key={index} className={grey ? "w g" : "w"}>
          {word}
        </span>,
        index < words.length - 1 ? " " : null,
      ])}
    </>
  );
}
