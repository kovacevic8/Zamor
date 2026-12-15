import type { Metadata } from "next";
import { SupporterHome } from "@/components/home/SupporterHome";

export const metadata: Metadata = { title: "Home" };

export default function HomePage() {
  return <SupporterHome />;
}
