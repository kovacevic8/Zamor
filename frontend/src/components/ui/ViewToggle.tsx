"use client";

import { VIEW_MODE_LABELS, type ViewMode } from "@/lib/load/useViewMode";
import { SegmentedControl, type SegmentOption } from "./SegmentedControl";

type ViewToggleProps = {
  mode: ViewMode;
  onChange: (mode: ViewMode) => void;
  /** Accessible name of the control, e.g. "View" (default). */
  label?: string;
  /** Id of the content the tabs control, when there is one element. */
  panelId?: string;
  className?: string;
};

const OPTIONS: ReadonlyArray<SegmentOption<ViewMode>> = [
  { value: "simple", label: VIEW_MODE_LABELS.simple },
  { value: "detailed", label: VIEW_MODE_LABELS.detailed },
];

/** The Simple / Detailed segmented toggle (docs/DESIGN.md section 3), a `SegmentedControl`. */
export function ViewToggle({ mode, onChange, label = "View", panelId, className }: ViewToggleProps) {
  return (
    <SegmentedControl options={OPTIONS} value={mode} onChange={onChange} label={label} panelId={panelId} className={className} />
  );
}

/** The `id` to give a tab's `panelId` plus the matching `aria-labelledby`, for consumers. */
export function viewPanelProps(panelId: string, mode: ViewMode) {
  return { id: panelId, role: "tabpanel" as const, "aria-label": `${VIEW_MODE_LABELS[mode]} view` };
}
