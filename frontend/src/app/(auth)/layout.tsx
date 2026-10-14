import type { ReactNode } from "react";
import { APP_NAME } from "@/lib/brand";

/**
 * Decorative heat cells for the brand panel (levels 0-4 on the landing page's dark ramp). Not
 * data: hidden from assistive tech and labelled nowhere as an estimate.
 */
const PATTERN: readonly (readonly number[])[] = [
  [4, 3, 1, 0, 2, 3, 1],
  [3, 4, 2, 1, 1, 2, 0],
  [2, 2, 3, 0, 1, 4, 1],
  [1, 2, 4, 1, 0, 3, 2],
  [0, 1, 2, 3, 1, 2, 4],
];
const CELL_CLASSES = ["bg-[#1c2652]", "bg-[#2b3c7e]", "bg-[#4d6bd9]", "bg-[#7d98ff]", "bg-[#c9d5ff]"];

/**
 * Shell for log in, sign up and the email-link screens. Below 1024px: the wordmark on top and one
 * column. From 1024px: a dark brand panel on the left (the landing page's palette and display
 * type) and the form on the right. No app navigation.
 */
export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh">
      <div className="relative hidden w-[44%] max-w-[44rem] shrink-0 flex-col justify-between overflow-hidden bg-[#0b1026] p-12 text-white lg:flex">
        <p className="text-2xl font-black tracking-tight uppercase italic">
          {APP_NAME}
          <span className="text-[#d4ff3f]">.</span>
        </p>
        <div className="flex flex-col gap-8">
          <p className="max-w-md text-5xl leading-[0.95] font-black tracking-tight uppercase italic">
            Know what training does to <span className="text-[#d4ff3f]">your body.</span>
          </p>
          <p className="max-w-sm text-base text-[#aeb6d6]">
            Describe your training in your own words. {APP_NAME} keeps track.
          </p>
          <div aria-hidden="true" className="grid w-fit grid-cols-7 gap-1.5 rounded-[20px] bg-[#121a3d] p-4">
            {PATTERN.flatMap((row, rowIndex) =>
              row.map((level, columnIndex) => (
                <span key={`${String(rowIndex)}-${String(columnIndex)}`} className={`h-7 w-9 rounded-[5px] ${CELL_CLASSES[level] ?? ""}`} />
              )),
            )}
          </div>
        </div>
        <p className="text-sm text-[#aeb6d6]">&copy; 2026 {APP_NAME}</p>
      </div>

      <div className="flex min-w-0 flex-1 flex-col pt-[var(--safe-top)] pb-[var(--safe-bottom)]">
        <header className="mx-auto flex h-14 w-full max-w-lg items-center px-4 lg:hidden">
          <p className="text-xl font-black tracking-tight italic">{APP_NAME}</p>
        </header>
        <main
          id="main"
          className="mx-auto w-full max-w-lg flex-1 px-4 pt-2 pb-8 pl-[max(1rem,var(--safe-left))] pr-[max(1rem,var(--safe-right))] lg:flex lg:max-w-md lg:flex-col lg:justify-center lg:px-0 lg:py-16"
        >
          {children}
        </main>
      </div>
    </div>
  );
}
