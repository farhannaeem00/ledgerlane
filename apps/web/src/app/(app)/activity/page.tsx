import type { Metadata } from "next";
import { ActivityFeed } from "@/components/activity-feed";

export const metadata: Metadata = { title: "Activity" };

export default function ActivityRoute() {
  return <ActivityFeed />;
}