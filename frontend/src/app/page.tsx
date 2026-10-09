import { redirect } from "next/navigation";

/** The root has no content of its own; the app opens on "What did you do today?". */
export default function RootPage() {
  redirect("/today");
}
