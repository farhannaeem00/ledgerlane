"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { ApiError, authRequest } from "@/lib/api";

type Mode = "login" | "register";

const COPY = {
  login: {
    title: "Sign in to Ledgerlane",
    button: "Sign in",
    busy: "Signing in...",
    prompt: "New to Ledgerlane?",
    link: "Create an account",
    href: "/register",
  },
  register: {
    title: "Create your account",
    button: "Create account",
    busy: "Creating account...",
    prompt: "Already have an account?",
    link: "Sign in",
    href: "/login",
  },
} as const;

const INPUT_CLASS =
  "h-8 w-full rounded-control border border-line-strong bg-white px-2.5 placeholder:text-muted/70";

function Field(props: {
  label: string;
  name: string;
  type?: string;
  autoComplete: string;
  hint?: string;
  minLength?: number;
  maxLength?: number;
}) {
  const id = `field-${props.name}`;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block font-medium">
        {props.label}
      </label>
      <input
        id={id}
        name={props.name}
        type={props.type ?? "text"}
        autoComplete={props.autoComplete}
        minLength={props.minLength}
        maxLength={props.maxLength}
        required
        className={INPUT_CLASS}
      />
      {props.hint && <p className="mt-1 text-xs text-muted">{props.hint}</p>}
    </div>
  );
}

export function AuthForm({ mode }: { mode: Mode }) {
  const router = useRouter();
  const copy = COPY[mode];
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;

    const body = Object.fromEntries(new FormData(event.currentTarget));
    setPending(true);
    setError(null);
    try {
      await authRequest(mode, body);
      router.push("/");
      router.refresh();
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Something went wrong",
      );
      setPending(false);
    }
  }

  return (
    <div className="panel p-6">
      <h1 className="text-lg font-semibold tracking-tight">{copy.title}</h1>

      <form onSubmit={onSubmit} className="mt-4 space-y-3">
        {mode === "register" && (
          <>
            <Field
              label="Company name"
              name="organization_name"
              autoComplete="organization"
              minLength={2}
              maxLength={200}
            />
            <Field
              label="Your name"
              name="full_name"
              autoComplete="name"
              minLength={2}
              maxLength={200}
            />
          </>
        )}
        <Field
          label="Email"
          name="email"
          type="email"
          autoComplete="email"
          maxLength={320}
        />
        <Field
          label="Password"
          name="password"
          type="password"
          autoComplete={mode === "login" ? "current-password" : "new-password"}
          hint={mode === "register" ? "At least 8 characters" : undefined}
          minLength={mode === "register" ? 8 : 1}
          maxLength={72}
        />

        {error && (
          <p
            role="alert"
            className="rounded-control bg-danger-soft px-3 py-2 text-danger"
          >
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={pending}
          className="btn btn-primary w-full justify-center disabled:opacity-60"
        >
          {pending ? copy.busy : copy.button}
        </button>
      </form>

      <p className="mt-4 text-center text-muted">
        {copy.prompt}{" "}
        <Link href={copy.href} className="font-medium text-accent">
          {copy.link}
        </Link>
      </p>
    </div>
  );
}