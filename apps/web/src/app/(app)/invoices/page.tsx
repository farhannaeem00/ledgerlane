import type { Metadata } from "next";
import { InvoicesPage } from "@/components/invoices-table";

export const metadata: Metadata = { title: "Invoices" };

export default function InvoicesRoute() {
  return <InvoicesPage />;
}