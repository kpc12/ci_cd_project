# ecommerce_dbt

A small dbt project (adapter: [`dbt-sqlite`](https://github.com/codeforkjeff/dbt-sqlite)) that stages
customer records for an e-commerce dataset. It's deliberately simple so the
CI/CD pipeline around it (see the repo root `README.md`) is easy to follow.

## What's here

- `seeds/customers.csv` — raw customer records. **Row 4 is intentionally bad**
  (missing name, malformed email) so the pipeline has something real to catch.
- `models/staging/stg_customers.sql` — selects the columns of interest from
  the `customers` seed, via `{{ ref('customers') }}`.
- `models/staging/schema.yml` — dbt schema tests: `customer_id` unique/not-null,
  `customer_name` not-null.

## Changes made vs. the original upload

1. **Removed `models/example/`.** It was dbt's default `dbt init` scaffold
   (`my_first_dbt_model.sql` ships with a hard-coded `null` id row specifically
   to demonstrate a failing test). It had nothing to do with the ecommerce
   data and would make CI fail forever on an unrelated, unfixable demo test.
2. **Fixed `stg_customers.sql` to use `{{ ref('customers') }}`** instead of a
   raw `from main.customers` reference. The raw reference meant dbt didn't
   know the model depended on the seed, so on a brand-new database dbt could
   try to build the model before the seed existed. `ref()` makes dbt build
   things in the correct order every time.
3. **Added `database/*.db` and `*.db` to `.gitignore`.** The original repo had
   `database/ecommerce.db` committed. That file is a build artifact, not
   source — and because `dbt-sqlite`'s `schema_directory` setting auto-attaches
   any `.db` file it finds in that folder, a stale committed copy caused real
   `malformed database schema` errors when a fresh run tried to attach it
   alongside a newly built one. Never commit the `.db` file; every
   environment builds (or downloads) its own.

## Running it locally

```bash
export DBT_PROFILES_DIR=$(pwd)/../profiles
export DBT_TARGET=dev
dbt seed
dbt build
```

`dev` target paths default to `ecommerce_dbt/database/ecommerce_dev.db`, see
`../profiles/profiles.yml`.
