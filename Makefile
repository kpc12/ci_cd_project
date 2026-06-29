.PHONY: install ci staging clean

DBT_PROFILES_DIR := $(CURDIR)/profiles

install:
	pip install -r requirements.txt

## Run the same checks as .github/workflows/ci.yml, against a throwaway local db
ci:
	mkdir -p /tmp/ecommerce_ci_schema_dir
	rm -f /tmp/ecommerce_ci.db
	DBT_PROFILES_DIR=$(DBT_PROFILES_DIR) DBT_TARGET=ci \
	DBT_SQLITE_DB_PATH=/tmp/ecommerce_ci.db \
	DBT_SQLITE_SCHEMA_DIR=/tmp/ecommerce_ci_schema_dir \
	bash -c 'cd ecommerce_dbt && dbt seed && dbt build'
	DBT_PROFILES_DIR=$(DBT_PROFILES_DIR) python ci/scripts/run_ge_validation.py \
		--db-path /tmp/ecommerce_ci.db --context-root-dir gx

## Run the same checks as .github/workflows/deploy-staging.yml, against a local staging db
staging:
	mkdir -p ecommerce_dbt/database/_staging_schema_dir
	DBT_PROFILES_DIR=$(DBT_PROFILES_DIR) DBT_TARGET=staging \
	DBT_SQLITE_DB_PATH=$(CURDIR)/ecommerce_dbt/database/ecommerce_staging.db \
	DBT_SQLITE_SCHEMA_DIR=$(CURDIR)/ecommerce_dbt/database/_staging_schema_dir \
	bash -c 'cd ecommerce_dbt && dbt seed && dbt build'
	DBT_PROFILES_DIR=$(DBT_PROFILES_DIR) python ci/scripts/run_ge_validation.py \
		--db-path $(CURDIR)/ecommerce_dbt/database/ecommerce_staging.db --context-root-dir gx

clean:
	rm -rf ecommerce_dbt/target ecommerce_dbt/logs ecommerce_dbt/database/*.db \
		ecommerce_dbt/database/_staging_schema_dir /tmp/ecommerce_ci.db \
		/tmp/ecommerce_ci_schema_dir gx/uncommitted/validations gx/uncommitted/data_docs
