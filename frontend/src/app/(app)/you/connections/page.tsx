import type { Metadata } from "next";
import { ConnectDataScreen } from "@/components/integrations/ConnectDataScreen";

export const metadata: Metadata = { title: "Connect data" };

export default function ConnectionsPage() {
  return <ConnectDataScreen />;
}
