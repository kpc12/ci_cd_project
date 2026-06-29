"""
Validate a built dbt table with Great Expectations and fail (exit 1) if any
expectation does not pass.

This generalizes the original validate_data.py: instead of a hard-coded
database path, it takes --db-path / --table / --suite as arguments so the
exact same script validates the ci, staging, and prod databases - only the
arguments passed by the GitHub Actions workflow differ.

Usage:
    python ci/scripts/run_ge_validation.py \\
        --db-path /path/to/some.db \\
        --context-root-dir gx \\
        --table stg_customers \\
        --suite customer_suite
"""
import argparse
import sys

import great_expectations as gx


def build_suite(validator) -> None:
    """Define the expectations for the customers table.

    Kept in one place so ci, staging, and prod are always validated against
    the identical rule set - there is exactly one definition of "valid
    customer data" for this pipeline.
    """
    validator.expect_column_values_to_not_be_null("customer_id")
    validator.expect_column_values_to_not_be_null("customer_name")
    validator.expect_column_values_to_match_regex(
        "email", r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-path", required=True, help="Path to the sqlite .db file to validate")
    parser.add_argument("--context-root-dir", default="gx", help="Path to the Great Expectations project (default: gx)")
    parser.add_argument("--table", default="stg_customers", help="Table/asset to validate (default: stg_customers)")
    parser.add_argument("--suite", default="customer_suite", help="Expectation suite name (default: customer_suite)")
    parser.add_argument("--datasource", default="sqlite_datasource", help="Datasource name to register/reuse")
    args = parser.parse_args()

    print(f"Validating table '{args.table}' in {args.db_path} against suite '{args.suite}'")

    context = gx.get_context(context_root_dir=args.context_root_dir)

    datasource = context.sources.add_or_update_sqlite(
        name=args.datasource,
        connection_string=f"sqlite:///{args.db_path}",
    )
    asset = datasource.add_table_asset(name=f"{args.table}_asset", table_name=args.table)
    batch_request = asset.build_batch_request()

    # add_or_update (not create_with_name) so reruns against an
    # already-committed suite file don't blow up with "suite already exists".
    context.add_or_update_expectation_suite(expectation_suite_name=args.suite)
    validator = context.get_validator(
        batch_request=batch_request,
        expectation_suite_name=args.suite,
    )

    build_suite(validator)

    # Persist the suite definition so gx/expectations/<suite>.json and the
    # generated Data Docs actually reflect the checks that ran - without
    # this call, the suite always shows as empty even though validation
    # used these expectations in memory.
    validator.save_expectation_suite(discard_failed_expectations=False)

    results = validator.validate()
    context.build_data_docs()

    print()
    print(results)

    if not results["success"]:
        print(
            f"\nGreat Expectations validation FAILED for '{args.table}' "
            f"({results['statistics']['unsuccessful_expectations']} of "
            f"{results['statistics']['evaluated_expectations']} expectations failed).",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"\nGreat Expectations validation PASSED for '{args.table}'.")


if __name__ == "__main__":
    main()
