import type { Metadata } from "next";

export const metadata: Metadata = { title: "Overview" };

export default function OverviewPage() {
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Overview</h1>
        <p className="text-muted">
          The dashboard numbers arrive in the next batch, once the app is
          connected to the API.
        </p>
      </header>

      <section className="panel p-4">
        <h2 className="text-sm font-semibold">Design check</h2>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <span className="badge badge-success">Paid</span>
          <span className="badge badge-warning">Needs approval</span>
          <span className="badge badge-danger">High risk</span>
          <span className="badge badge-accent">Scheduled</span>
          <button type="button" className="btn btn-primary">
            Approve and send
          </button>
          <button type="button" className="btn">
            Secondary
          </button>
        </div>
      </section>
    </div>
  );
}