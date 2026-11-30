import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Navigate, useLocation } from "react-router";
import { z } from "zod";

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
import { describeError } from "@/lib/errors";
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
  email: z.string().trim().min(1, "Enter your email.").email("Enter a valid email."),
  password: z.string().min(1, "Enter your password."),
});

type Credentials = z.infer<typeof credentials>;

export function LoginRoute() {
  const { user, signIn } = useAuth();
  const location = useLocation();
  const state = location.state;
  const from = readFrom(state);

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
    <div className="flex min-h-svh items-center justify-center px-6 py-12">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-lg">Questly Admin</CardTitle>
          <CardDescription>
            Sign in with an administrator account. There is no way to become one
            from this console.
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
                  aria-invalid={form.formState.errors.email ? true : undefined}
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
                  aria-invalid={form.formState.errors.password ? true : undefined}
                  {...form.register("password")}
                />
                <FieldError
                  errors={[{ message: form.formState.errors.password?.message }]}
                />
              </Field>

              {submit.isError ? (
                <Field>
                  <FieldError>{describeError(submit.error)}</FieldError>
                  <FieldDescription>
                    A non-administrator account is refused here even when its
                    credentials are correct.
                  </FieldDescription>
                </Field>
              ) : null}

              <Button type="submit" disabled={submit.isPending}>
                {submit.isPending ? "Signing in…" : "Sign in"}
              </Button>
            </FieldGroup>
          </form>
        </CardContent>
      </Card>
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
