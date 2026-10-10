import { redirect } from "next/navigation";
import { trendsPathFor } from "@/lib/load/weekRedirect";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/** `/week` became `/trends` (docs/DESIGN.md section 3); old links keep their `?start=`. */
export default async function WeekRedirectPage({ searchParams }: { searchParams: SearchParams }) {
  const params = await searchParams;
  redirect(trendsPathFor(params.start));
}
