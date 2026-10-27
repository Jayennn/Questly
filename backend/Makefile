UV ?= uv

# Backend tests import django.contrib.gis, which needs the GDAL and GEOS shared
# libraries. A machine without them cannot run the suite from the host, so the
# same checks are available through a container image built from
# Containerfile.test. The `container-` targets mount the whole repository at
# /repo so that the contract-consistency test can read the API contract document;
# mounting only backend/ would make that test skip instead of run.
PODMAN ?= podman
IMAGE ?= questly-backend-test
REPO_ROOT := $(abspath $(CURDIR)/..)
TEST_ENV = -e HOME=/tmp \
	-e DJANGO_SECRET_KEY=local-test-only \
	-e DATABASE_URL=postgis://questly:questly-local-only@127.0.0.1:55432/questly \
	-e TEST_DATABASE_NAME=questly_test
PODMAN_RUN = $(PODMAN) run --rm --userns=keep-id --security-opt label=disable \
	--network host -v "$(REPO_ROOT):/repo" -w /repo/backend $(TEST_ENV) $(IMAGE)

.PHONY: format format-check lint typecheck test test-api \
	container-image container-test container-lint container-typecheck

format:
	$(UV) run ruff format .
	$(UV) run ruff check --fix .

format-check:
	$(UV) run ruff format --check .

lint:
	$(UV) run ruff check .

typecheck:
	DJANGO_SECRET_KEY=local-test-only $(UV) run mypy apps config tests --cache-dir=/tmp/mypy-cache

test:
	$(UV) run python -m pytest -q

test-api:
	$(UV) run python -m pytest tests -q

container-image:
	$(PODMAN) build -f Containerfile.test -t $(IMAGE) .

container-test:
	$(PODMAN_RUN) python -m pytest -q -p no:cacheprovider

container-lint:
	$(PODMAN_RUN) ruff check .

container-typecheck:
	$(PODMAN_RUN) sh -c 'mypy apps config tests --cache-dir=/tmp/mypy-cache'
