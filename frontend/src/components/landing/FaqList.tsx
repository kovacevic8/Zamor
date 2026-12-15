import Link from "next/link";
import { cn } from "@/lib/cn";
import { LANDING_COPY } from "./copy";

/**
 * The questions as rows that open (native `<details>`): a few short ones, all shown. An answer
 * may end with one link (the method questions go to the Science page).
 */
export function FaqList() {
  const { items } = LANDING_COPY.faq;
  return (
    <div className="c8 faq rv">
      {items.map((item, index) => (
        <details key={item.question} open={index === 0 ? true : undefined} className={cn(index === items.length - 1 && "last")}>
          <summary>
            {item.question}
            <svg className="chev" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
              <path d="M3 6l5 5 5-5" />
            </svg>
          </summary>
          <p className="ans">
            {item.answer}
            {item.link ? (
              <>
                {" "}
                <Link className="lnk" href={item.link.href}>
                  {item.link.label}
                </Link>
              </>
            ) : null}
          </p>
        </details>
      ))}
    </div>
  );
}
