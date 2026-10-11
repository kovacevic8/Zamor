import type { Metadata } from "next";
import { DeleteAccountScreen } from "@/components/account/DeleteAccountScreen";

export const metadata: Metadata = { title: "Delete your account" };

export default function DeleteAccountPage() {
  return <DeleteAccountScreen />;
}
