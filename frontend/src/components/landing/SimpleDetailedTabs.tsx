"use client";

import Link from "next/link";
import { useState } from "react";
import { SCIENCE_ANCHORS, scienceHref } from "@/components/science/copy";
import { cn } from "@/lib/cn";
import { LANDING_COPY } from "./copy";
import { Img, Phone, Tag } from "./parts";

const MODES = ["simple", "detailed"] as const;

/** Section 12's two rows and the stage beside them: the open row shows its line and its screen. */
export function SimpleDetailedTabs() {
  const { simpleDetailed, hero } = LANDING_COPY;
  const [mode, setMode] = useState<(typeof MODES)[number]>("simple");
  return (
    <div className="g12" style={{ alignItems: "end" }}>
      <div className="c4 col rv">
        <h2 id="simple-detailed-heading" className="h24">
          {simpleDetailed.title}
        </h2>
        <div className="tabs">
          {MODES.map((item) => (
            <button key={item} type="button" className={cn("tab", item === mode && "on")} aria-expanded={item === mode} onClick={() => setMode(item)}>
              <span className="tt">{simpleDetailed[item].title}</span>
              <span className="td">
                <span>{simpleDetailed[item].body}</span>
              </span>
            </button>
          ))}
        </div>
        <Link className="pill lt" href={scienceHref(SCIENCE_ANCHORS.musclesTendons)}>
          {simpleDetailed.more}
        </Link>
      </div>
      <div className="c8 pic stage rv">
        <Img name="11-backdrop-simple-detailed" sizes="(min-width: 720px) 66vw, 100vw" />
        <div className="tr">
          <Tag>{hero.exampleData}</Tag>
        </div>
        {MODES.map((item) => (
          <div key={item} className={cn("tp", item === mode && "on")} aria-hidden={item === mode ? undefined : true}>
            <Phone screen={item} alt={simpleDetailed.alts[item]} />
          </div>
        ))}
      </div>
    </div>
  );
}
