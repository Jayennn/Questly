/**
 * The Railway project, as code.
 *
 * Railway evaluates this file through `railway config plan` / `railway config
 * apply` (the engine ships in the CLI; the `railway` package is only here so the
 * file can be type-checked). One project holds the database, the API and the
 * three scheduled commands, because they are the same image with different
 * start commands — see `backend/Dockerfile`.
 *
 * What this file does not create, and cannot: the object-storage account and the
 * payment-gateway credentials. Those are `preserve()`d, so an operator sets them
 * once in the dashboard and a later `apply` leaves them alone. `deploy/README.md`
 * lists which ones and why.
 */

import {
  defineRailway,
  github,
  group,
  postgres,
  preserve,
  project,
  service,
} from "railway/iac";

/**
 * Singapore: the product's users and both staffed workflows are in Indonesia.
 *
 * Placement is `replicas`, not `deploy.region`. Railway stores a service's
 * region as `multiRegionConfig` and reads `deploy.region` back as null, so a
 * service declared with `deploy.region` is created in the account's default
 * region and every later plan reports a move. `{ [REGION]: 1 }` is the shape the
 * read-back actually has, so the plan is clean after the first apply.
 */
const REGION = "asia-southeast1-eqsg3a";

/** The repository Railway builds. Private, so the GitHub App must be installed. */
const REPOSITORY = "Jayennn/Questly";

/** The service root. `backend/` is the Django project; the rest is not deployed. */
const ROOT_DIRECTORY = "backend";

export default defineRailway(() => {
  const db = postgres("postgres", { region: REGION });

  const source = github(REPOSITORY, {
    branch: "main",
    rootDirectory: ROOT_DIRECTORY,
  });

  const build = () =>
    ({ builder: "DOCKERFILE", dockerfilePath: "Dockerfile" }) as const;

  /**
   * The variables every process reads.
   *
   * A fresh object per service: the graph compiler consumes these nodes, and one
   * shared object would be the same node in four places.
   *
   * `DJANGO_SECRET_KEY` is generated once per environment and kept. The three
   * scheduled commands never mint a token, so their copies differ from the API's
   * without consequence — the key is there because the settings module refuses
   * to load without one.
   *
   * Do not "improve" this by having the three reference `api.env.DJANGO_SECRET_KEY`.
   * Railway accepts the reference but materialises it as a sealed *copy*: the
   * value lands, and the read-back is that sealed value rather than the
   * reference, so every later plan reports the same three changes and `apply`
   * never converges. `generator` matches an existing sealed value and therefore
   * does converge; a reference to one does not.
   */
  const sharedEnv = () => ({
    DATABASE_URL: db.env.DATABASE_URL,
    DJANGO_SECRET_KEY: { generator: "${{secret(64)}}", isSealed: true },

    // `DEBUG` off is also the default; stated because a deployment that flips it
    // prints the settings — including this key — on any 500.
    DJANGO_DEBUG: "false",
    // Reuse connections between requests. Railway has no pooler in front of
    // Postgres, so this is the only thing keeping a worker from reconnecting
    // every request.
    DJANGO_CONN_MAX_AGE: "60",

    // The edge terminates TLS, so Django must be told to trust the forwarded
    // scheme — and, having been told, may redirect and set secure cookies.
    DJANGO_BEHIND_TLS_PROXY: "true",
    DJANGO_SECURE_SSL_REDIRECT: "true",
    DJANGO_SECURE_COOKIES: "true",
    DJANGO_SECURE_HSTS_SECONDS: "31536000",
    DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS: "true",
    DJANGO_SECURE_HSTS_PRELOAD: "true",

    // Object storage: one S3-compatible account, three buckets, one credential
    // pair (the app signs for all three with the same client configuration, so
    // three Railway Buckets — one credential each — cannot back it).
    AWS_ACCESS_KEY_ID: preserve(),
    AWS_SECRET_ACCESS_KEY: preserve(),
    AWS_S3_ENDPOINT_URL: preserve(),
    // Unset means "the same host the API writes through". Declared anyway: with
    // `variables: managed`, a variable that is set on a service but absent from
    // this file is *deleted* by the next apply, so an operator who splits the
    // reader's host from the writer's would lose the setting on the next plan.
    AWS_S3_PUBLIC_ENDPOINT_URL: preserve(),
    AWS_S3_REGION_NAME: preserve(),
    AWS_S3_ADDRESSING_STYLE: preserve(),
    KTP_BUCKET_NAME: preserve(),
    EVIDENCE_BUCKET_NAME: preserve(),
    AVATAR_BUCKET_NAME: preserve(),

    // Payment gateway. `test` refuses to start with a live key, which is the
    // point: a sandbox deployment that is handed the wrong key stops instead of
    // charging somebody.
    XENDIT_SECRET_KEY: preserve(),
    XENDIT_WEBHOOK_TOKEN: preserve(),
    XENDIT_MODE: "test",
  });

  const api = service("api", {
    source,
    build: build(),
    // `$PORT` is Railway's; `${…:-8000}` keeps the command runnable by hand.
    start:
      "sh -c 'exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} " +
      "--workers ${WEB_CONCURRENCY:-2} --timeout 30 --graceful-timeout 30 " +
      "--access-logfile - --error-logfile -'",
    // Migrations run once, before the new deployment takes traffic, and a
    // failure stops the deploy rather than leaving old code on a new schema.
    preDeploy: "python manage.py migrate --noinput",
    // Liveness, not readiness: the deploy gate asks whether the process is up.
    // Readiness (`/api/v1/health/ready/`) touches Postgres and the cache and is
    // for a load balancer, which Railway does not run for a single service.
    healthcheck: "/api/v1/health/",
    healthcheckTimeout: 120,
    replicas: { [REGION]: 1 },
    env: {
      ...sharedEnv(),
      // Railway's healthcheck requests carry `healthcheck.railway.app` as the
      // Host header, and Django answers 400 to a host it does not know — which
      // the healthcheck reads as an unhealthy deployment. The generated
      // `*.up.railway.app` domain is appended by the settings module from
      // `RAILWAY_PUBLIC_DOMAIN`, and a custom domain goes in this variable.
      DJANGO_ALLOWED_HOSTS: "healthcheck.railway.app",

      // Transactional email over HTTPS (Brevo `BREVO_API_KEY` takes precedence
      // over Resend `RESEND_API_KEY`). HTTPS works on every Railway tier
      // (outbound SMTP ports 25/465/587 are blocked on non-Pro plans). Only the
      // API sends mail; the scheduled commands keep the console backend.
      BREVO_API_KEY: preserve(),
      RESEND_API_KEY: preserve(),
      DEFAULT_FROM_EMAIL: preserve(),

      // Cross-origin Web Admin (Vercel) origins. Preserved so dashboard values
      // survive `railway config apply`.
      CORS_ALLOWED_ORIGINS: preserve(),
      CORS_ALLOWED_ORIGIN_REGEXES: preserve(),
      CSRF_TRUSTED_ORIGINS: preserve(),
    },
  });

  // The three scheduled commands. Railway runs a service's start command on the
  // schedule and expects it to exit; `NEVER` stops a crash from being retried in
  // a loop until the next run. The cadences match `SWEEP_INTERVAL_MINUTES` and
  // `RECONCILE_INTERVAL_MINUTES`, and `apps/quests/tests/test_scheduling.py`
  // fails if they drift.
  const sweep = service("sweep", {
    source,
    build: build(),
    start: "python manage.py sweep",
    replicas: { [REGION]: 1 },
    deploy: {
      cronSchedule: "*/5 * * * *",
      restartPolicyType: "NEVER",
    },
    env: sharedEnv(),
  });

  const reconcile = service("reconcile", {
    source,
    build: build(),
    start:
      "sh -c 'python manage.py reconcile_top_ups && " +
      "python manage.py reconcile_withdrawals'",
    replicas: { [REGION]: 1 },
    deploy: {
      cronSchedule: "*/30 * * * *",
      restartPolicyType: "NEVER",
    },
    env: sharedEnv(),
  });

  const maintenance = service("maintenance", {
    source,
    build: build(),
    start:
      "sh -c 'python manage.py purge_orphan_objects && " +
      "python manage.py purge_expired_documents && " +
      "python manage.py purge_unverified_users'",
    replicas: { [REGION]: 1 },
    deploy: {
      // 03:17 UTC — the same time the systemd timer and the cron file use.
      cronSchedule: "17 3 * * *",
      restartPolicyType: "NEVER",
    },
    env: sharedEnv(),
  });

  return project("questly", {
    resources: [group("Backend", [db, api, sweep, reconcile, maintenance])],
  });
});
