import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Navigate, useLocation } from "react-router";
import { ShieldCheckIcon } from "lucide-react";
import { z } from "zod";

import { ErrorNotice } from "@/components/page";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { useAuth } from "@/lib/auth";

/**
 * The sign-in screen.
 *
 * The rules are declared once in `credentials` and read by both the input and the
 * submit handler, which is what keeps a form from accepting what it says it
 * accepts. The API re-validates everything: this schema is for the operator's
 * benefit, not the server's.
 */
const credentials = z.object({
  // Trim first, then validate the format: an address pasted from a mail client
  // arrives with a trailing space often enough that validating before trimming
  // reads as "that is not an email" to somebody looking straight at one.
  email: z
    .string()
    .trim()
    .min(1, "Enter your email.")
    .pipe(z.email("Enter a valid email.")),
  password: z.string().min(1, "Enter your password."),
});

type Credentials = z.infer<typeof credentials>;

export function LoginRoute() {
  const { user, signIn } = useAuth();
  const location = useLocation();
  const from = readFrom(location.state);

  const form = useForm<Credentials>({
    resolver: zodResolver(credentials),
    defaultValues: { email: "", password: "" },
  });

  const submit = useMutation({
    mutationFn: (values: Credentials) => signIn(values.email, values.password),
  });

  // Already signed in: the login screen has nothing to offer, and leaving it up
  // would let an operator sign in as somebody else without ending this session.
  if (user !== null) {
    return <Navigate to={from} replace />;
  }

  return (
    <div className="grid min-h-svh lg:grid-cols-2">
      <div className="flex flex-col items-center justify-center px-4 py-10 sm:px-6">
        <div className="flex w-full max-w-sm flex-col gap-6">
          <div className="flex items-center gap-2">
            <div className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <ShieldCheckIcon className="size-4" />
            </div>
            <span className="text-sm font-semibold tracking-tight">
              Questly Admin
            </span>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="text-lg">Sign in</CardTitle>
              <CardDescription>
                Administrator accounts only. There is no way to become one from
                this console.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={form.handleSubmit((values) => submit.mutate(values))}
                noValidate
              >
                <FieldGroup>
                  <Field>
                    <FieldLabel htmlFor="email">Email</FieldLabel>
                    <Input
                      id="email"
                      type="email"
                      autoComplete="username"
                      autoFocus
                      aria-invalid={
                        form.formState.errors.email ? true : undefined
                      }
                      {...form.register("email")}
                    />
                    <FieldError
                      errors={[{ message: form.formState.errors.email?.message }]}
                    />
                  </Field>

                  <Field>
                    <FieldLabel htmlFor="password">Password</FieldLabel>
                    <Input
                      id="password"
                      type="password"
                      autoComplete="current-password"
                      aria-invalid={
                        form.formState.errors.password ? true : undefined
                      }
                      {...form.register("password")}
                    />
                    <FieldError
                      errors={[
                        { message: form.formState.errors.password?.message },
                      ]}
                    />
                  </Field>

                  {submit.isError ? (
                    <Field>
                      <ErrorNotice error={submit.error} />
                      <FieldDescription>
                        A non-administrator account is refused here even when
                        its credentials are correct.
                      </FieldDescription>
                    </Field>
                  ) : null}

                  <Button
                    type="submit"
                    size="lg"
                    className="w-full"
                    disabled={submit.isPending}
                  >
                    {submit.isPending ? (
                      <>
                        <Spinner />
                        Signing in…
                      </>
                    ) : (
                      "Sign in"
                    )}
                  </Button>
                </FieldGroup>
              </form>
            </CardContent>
          </Card>

          <p className="text-xs text-muted-foreground">
            A refusal carries a request id — quote it when reporting a failure.
            The session ends when the tab closes.
          </p>
        </div>
      </div>

      <div className="relative hidden flex-col justify-end bg-muted p-10 lg:flex">
        <div className="flex max-w-md flex-col gap-3">
          <h2 className="text-2xl font-semibold tracking-tight">
            Identity, moderation, payouts.
          </h2>
          <p className="text-sm text-muted-foreground">
            Every decision taken here writes an audit entry. Reading an identity
            document requires an exclusive claim, and the signed link it answers
            with expires in minutes.
          </p>
          <p className="text-xs text-muted-foreground">
            Signing out clears every queue: nothing is cached between operators
            on one machine.
          </p>
        </div>
      </div>
    </div>
  );
}

/**
 * The path a guard asked to return to, if it is one this console serves.
 *
 * Read with `in` rather than a cast: router state is whatever the caller passed,
 * and a redirect target taken from it unvalidated is an open redirect.
 */
function readFrom(state: unknown): string {
  if (typeof state !== "object" || state === null || !("from" in state)) {
    return "/";
  }
  const candidate = state.from;
  if (typeof candidate !== "string" || !candidate.startsWith("/")) {
    return "/";
  }
  // `//host` is a protocol-relative URL, which a browser would follow off-site.
  return candidate.startsWith("//") ? "/" : candidate;
}
