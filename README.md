# ecommerce_dbt CI/CD: GitHub Actions -> dbt -> Great Expectations -> Staging -> Production

A complete, working CI/CD pipeline around the uploaded `ecommerce_dbt` + `gx`
project. Everything in this repo has been run and verified locally
end-to-end (dbt seed/build/test, Great Expectations validation, and the
promotion script) before being written up here.

```
PR opened  ──────────────▶  ci.yml            dbt build + GE on a throwaway db
                              │  (required check - blocks merge if it fails)
                              ▼
PR merged  ──────────────▶  deploy-staging.yml   dbt build + GE on the staging db
  (push to main)              │  (uploads staging-db artifact only if this passes)
                              ▼
                          promote-prod.yml     downloads the validated staging-db,
                                                re-checks it, copies it to prod
                                                (optional: manual approval gate)
```

## Why this structure

- **One rule set, three databases.** `ci/scripts/run_ge_validation.py` takes
  a `--db-path` argument - the exact same expectations run against the
  ci, staging, and prod databases. There's one definition of "valid data,"
  not three drifting copies.
- **Prod gets promoted, not rebuilt.** `promote-prod.yml` does not re-run dbt
  against production. It downloads the literal `.db` file that staging just
  built and validated, and copies those bytes into the prod slot. What you
  tested is what ships - there's no "it passed in staging but something
  different ran in prod."
- **Identifying "the database" is an explicit, logged step in every
  workflow**, not implicit. Each job has an "Identify the … database" step
  that sets `DBT_SQLITE_DB_PATH` / `DBT_SQLITE_SCHEMA_DIR` and writes them to
  the job summary, so you can always see exactly which file a given run
  built or promoted.
- **A failed gate produces no artifact.** `deploy-staging.yml` only uploads
  the `staging-db` artifact if dbt build *and* Great Expectations both
  succeeded. `promote-prod.yml` only runs at all if `deploy-staging.yml`
  reported success. There's no path where a failure quietly gets promoted.

## About the database: this project uses SQLite

The uploaded project uses [`dbt-sqlite`](https://github.com/codeforkjeff/dbt-sqlite)
against a `.db` file. That's great for a learning project (zero
infrastructure to run this) but it comes with a real limitation worth being
upfront about: **SQLite is a file, not a server.** There's no single
"production database" that multiple services connect to - "the prod
database" here is a `.db` file artifact.

This pipeline handles that with GitHub Actions artifacts (90-day retention)
and documents an optional sync step to push the file to S3/GCS for real
persistence (see the commented-out steps in `deploy-staging.yml` and
`promote-prod.yml`).

**If/when this becomes a real production system**, swap the adapter for a
client/server warehouse (Postgres, Snowflake, BigQuery, Redshift, etc.). The
pipeline structure above - PR check, staging deploy, prod promotion - does
not need to change. What changes:
1. `requirements.txt`: replace `dbt-sqlite` with e.g. `dbt-postgres`.
2. `profiles/profiles.yml`: each target's `outputs.<target>` block uses that
   adapter's connection keys (host/user/password/database/schema) instead of
   `schemas_and_paths`, still driven by `env_var()` reading GitHub
   Environment secrets.
3. "Promotion" becomes a `dbt run --target prod` (or a blue/green
   schema swap) instead of copying a file, since there's no longer a single
   file to copy.
4. Great Expectations' `add_or_update_sqlite` calls in
   `ci/scripts/run_ge_validation.py` become `add_or_update_sql` (or the
   warehouse-specific helper) with a real connection string from secrets.

## What was fixed from the original upload

The original zip had a few issues that would have made a CI pipeline fail
immediately or behave unpredictably. All verified by actually running them:

| Issue | Effect | Fix |
|---|---|---|
| `database/ecommerce.db` was committed to git | `dbt-sqlite`'s `schema_directory` auto-attaches any `.db` file it finds; a stale committed copy caused a real `malformed database schema` error during testing | Added `*.db` to `.gitignore`; every environment now builds/downloads its own db file |
| `stg_customers.sql` used `from main.customers` (raw reference) instead of `{{ ref('customers') }}` | dbt didn't know the model depended on the seed, so build order wasn't guaranteed on a fresh database | Switched to `{{ ref('customers') }}` |
| `models/example/` (dbt's default scaffold) was still in the project | `my_first_dbt_model.sql` ships with a hard-coded null `id` row specifically to demo a failing test - completely unrelated to the ecommerce data, and would fail CI forever | Removed; replaced with real tests on `stg_customers` |
| `validate_data.py` called `create_expectation_suite_with_name`, which errors if the suite already exists (it does, since it's committed) | The validation script would crash on every run after the first | Switched to `add_or_update_expectation_suite` |
| No `profiles.yml` was included | dbt has no profile to find on a fresh checkout/CI runner | Added `profiles/profiles.yml`, fully driven by env vars (no secrets needed for sqlite) |
| `validate_data.py` had no exit code / CLI args | Couldn't be wired into CI as a pass/fail gate, and was hard-coded to one db path | Rewrote as `ci/scripts/run_ge_validation.py`: takes `--db-path`, exits `1` on any failed expectation |
| `great_expectations.yml` had a hard-coded absolute `connection_string` | Pointed at one developer's machine; wrong for every CI run | Removed the hard-coded `fluent_datasources` block; the datasource is registered at runtime by the script with whatever `--db-path` is passed |
| `great_expectations` 0.18.21 needs SQLAlchemy 1.x | Installing SQLAlchemy 2.x (the default `pip install sqlalchemy` today) breaks the fluent sqlite datasource | Pinned `SQLAlchemy>=1.4,<2.0` in `requirements.txt` |

## The seed data is *deliberately* bad - read this before you run it

`ecommerce_dbt/seeds/customers.csv` has one bad row on purpose:

```
4,,invalid_email,India
```

(missing name, invalid email format). This means **as shipped, `dbt build`
and the Great Expectations check both correctly fail** - that's the gate
working, not a bug. It's there so you can see the pipeline actually block a
PR/staging deploy on real data quality, not just on a contrived crash.

To see the full pipeline pass end-to-end (through staging and into
"production"), either fix that row (e.g. `4,Maria,maria@test.com,India`) or
push a PR that does. Verified locally: with that one row fixed, `dbt build`
passes with `PASS=5 WARN=0 ERROR=0`, and Great Expectations reports
`success: true`.

---

## Step-by-step implementation

### 1. Create the repo and push this project

```bash
git init
git add .
git commit -m "ecommerce_dbt CI/CD pipeline"
git branch -M main
git remote add origin <your-repo-url>
git push -u origin main
```

### 2. Set up GitHub Environments (one-time repo setup)

In **Settings -> Environments**, create three environments:

- **`staging`** - no protection rules needed; `deploy-staging.yml` runs
  automatically on every push to `main`.
- **`production`** - optionally add **Required reviewers** here. This is
  the one-click way to turn automatic promotion into "promote, but a human
  has to click approve first," without touching any workflow code.
- (`ci` doesn't need a GitHub Environment - it's PR-scoped, not deployment-scoped.)

If you add cloud storage syncing later (see the commented S3 steps in the
workflows), this is also where you'd add `AWS_ACCESS_KEY_ID` etc. as
environment secrets - scoped per environment so staging and prod use
different buckets/credentials.

### 3. Make the CI check required (one-time repo setup)

In **Settings -> Branches -> Branch protection rules**, add a rule for
`main`:
- Require a pull request before merging
- Require status checks to pass before merging -> select **`validate`**
  (the job in `ci.yml`) once it has run at least once

This is what actually "blocks" a merge on a failing `dbt test` or failing
Great Expectations check - GitHub enforces it at the PR level, not the
workflow file.

### 4. Open a PR and watch `ci.yml` run

Any PR into `main` triggers `.github/workflows/ci.yml`, which:
1. Installs `dbt-core`, `dbt-sqlite`, and `great_expectations`
2. Builds a brand-new, isolated database in `runner.temp` and logs its path
   to the job summary
3. Runs `dbt seed` then `dbt build` (models + dbt schema tests)
4. Runs `ci/scripts/run_ge_validation.py` against that database
5. Uploads the Great Expectations Data Docs HTML as a downloadable artifact
   so a reviewer can see exactly what was checked

With the seed data as shipped, this run **fails** at step 3 (and would also
fail step 4) - that's expected, see above.

### 5. Merge the PR -> `deploy-staging.yml` runs automatically

A merge to `main` is a push to `main`, which triggers
`.github/workflows/deploy-staging.yml`. It repeats the same build + test +
validate sequence against a *persistent* staging database
(`ecommerce_dbt/database/ecommerce_staging.db`), and - only if everything
passes - uploads it as the `staging-db` artifact.

### 6. `promote-prod.yml` runs automatically after staging succeeds

This workflow is triggered by `deploy-staging.yml` completing successfully
on `main` (via `workflow_run`). It:
1. Downloads the exact `staging-db` artifact that the staging run produced
2. Re-runs the Great Expectations check against it one more time (defense
   in depth - never promote anything without a fresh pass/fail check
   immediately beforehand)
3. Copies it into the prod slot via `ci/scripts/promote_artifacts.py`,
   which keeps a `.previous` backup of whatever was in prod before, for a
   quick manual rollback
4. Uploads the result as the `prod-db` artifact

If you configured **Required reviewers** on the `production` environment in
step 2, this job pauses here until someone approves it in the GitHub UI -
otherwise it completes automatically, fulfilling "promote to prod on PR
merge."

### 7. Try it locally before pushing anything

```bash
pip install -r requirements.txt

# mirrors ci.yml
make ci

# mirrors deploy-staging.yml
make staging
```

Both targets print the resolved database path and exit non-zero if either
dbt or Great Expectations fails - exactly like the GitHub Actions jobs.

---

## Repository layout

```
.
├── .github/workflows/
│   ├── ci.yml                  # on PR -> dbt build + GE on a throwaway db
│   ├── deploy-staging.yml      # on push to main -> dbt build + GE on staging db
│   └── promote-prod.yml        # on staging success -> re-validate + promote to prod
├── ecommerce_dbt/               # the dbt project
│   ├── models/staging/
│   │   ├── stg_customers.sql
│   │   └── schema.yml          # dbt schema tests
│   ├── seeds/customers.csv     # intentionally includes one bad row
│   ├── dbt_project.yml
│   └── README.md               # what changed from the original upload, and why
├── gx/                          # the Great Expectations project (data context, suite, plugins)
├── profiles/profiles.yml        # dbt profile - env_var()-driven, no secrets, works for every target
├── ci/scripts/
│   ├── run_ge_validation.py    # parametrized GE check, used by all three workflows
│   └── promote_artifacts.py    # copies + backs up the db file for promotion
├── requirements.txt             # pinned, verified-compatible versions
└── Makefile                     # local equivalents of the CI/staging workflow steps
```
