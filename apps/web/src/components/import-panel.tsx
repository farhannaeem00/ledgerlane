"use client";

import { useRef, useState, type FormEvent } from "react";
import { ApiError, apiFetch } from "@/lib/api";
import type { ImportResult } from "@/lib/types";

const MAX_BYTES = 2 * 1024 * 1024;

function messageOf(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : "Something went wrong";
}

export function ImportPanel({ onImported }: { onImported: () => void }) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);

  async function downloadTemplate() {
    setError(null);
    try {
      const csv = await apiFetch<string>("/invoices/import/template");
      const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = "ledgerlane-invoice-template.csv";
      link.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(messageOf(caught));
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;

    const file = fileInput.current?.files?.[0];
    if (!file) {
      setError("Choose a CSV file first");
      return;
    }
    if (!file.name.toLowerCase().endsWith(".csv")) {
      setError("The file must be a .csv file");
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("The file is larger than 2 MB");
      return;
    }

    const form = new FormData();
    form.append("file", file);
    setPending(true);
    setError(null);
    setResult(null);
    try {
      const imported = await apiFetch<ImportResult>("/invoices/import", {
        method: "POST",
        body: form,
      });
      setResult(imported);
      if (fileInput.current) fileInput.current.value = "";
      onImported();
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="panel p-4" aria-labelledby="import-heading">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 id="import-heading" className="text-sm font-semibold">
            Import from CSV
          </h2>
          <p className="text-muted">
            Customers are created for you, and invoice numbers that already
            exist are skipped.
          </p>
        </div>
        <button type="button" className="btn" onClick={downloadTemplate}>
          Download template
        </button>
      </div>

      <form
        onSubmit={onSubmit}
        className="mt-3 flex flex-wrap items-center gap-2"
      >
        <label htmlFor="csv-file" className="sr-only">
          CSV file
        </label>
        <input
          id="csv-file"
          ref={fileInput}
          type="file"
          accept=".csv,text/csv"
          className="max-w-full text-muted file:mr-3 file:h-8 file:cursor-pointer file:rounded-control file:border file:border-line-strong file:bg-white file:px-3 file:font-medium file:text-ink"
        />
        <button
          type="submit"
          disabled={pending}
          className="btn btn-primary disabled:opacity-60"
        >
          {pending ? "Importing..." : "Import"}
        </button>
      </form>

      {error && (
        <p
          role="alert"
          className="mt-3 rounded-control bg-danger-soft px-3 py-2 text-danger"
        >
          {error}
        </p>
      )}

      {result && (
        <div role="status" className="mt-3 space-y-2">
          <p>
            <strong>
              {result.created} {result.created === 1 ? "invoice" : "invoices"}{" "}
              imported.
            </strong>{" "}
            <span className="text-muted">
              {result.customers_created} new{" "}
              {result.customers_created === 1 ? "customer" : "customers"},{" "}
              {result.skipped_duplicates} duplicates skipped, out of{" "}
              {result.total_rows} rows.
            </span>
          </p>
          {result.error_count > 0 && (
            <div className="rounded-control bg-warning-soft p-3 text-warning">
              <p className="font-semibold">
                {result.error_count}{" "}
                {result.error_count === 1 ? "row was" : "rows were"} not
                imported
              </p>
              <ul className="mt-1 max-h-40 overflow-auto">
                {result.errors.map((item) => (
                  <li key={item.row}>
                    Row {item.row}: {item.message}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}