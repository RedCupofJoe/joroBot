# JoroBot on OpenCode / OpenChamber.
#
#   make install              plugin if OpenCode or OpenChamber is installed,
#                             otherwise the self-contained harness
#   make install-plugin       plugin for an existing OpenCode or OpenChamber
#   make install-standalone   this repository as the coding harness
#   make start                PatternFly console at http://127.0.0.1:4747
#   make stop                 idle evaluation, then SIGTERM that server
#
# Both installs leave provider login to OpenCode (`opencode auth login`,
# then /models). They do not read or write opencode.json.
#
# JOROBOT_HOST and JOROBOT_PORT choose the bind address.
# JOROBOT_MODEL selects the backend a shutdown evaluation uses.
# Unset (or fake) evaluates with the fake backend.

.DEFAULT_GOAL := help

ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
PYTHON ?= python3
PY := $(ROOT)/.venv/bin/python

JOROBOT_HOST ?= 127.0.0.1
JOROBOT_PORT ?= 4747
export JOROBOT_HOST
export JOROBOT_PORT

.PHONY: help install install-core install-plugin install-standalone uninstall-plugin python-harness ui start stop status

help:
	@echo "make install-core         Python learning package only; does not start the console"
	@echo "make install              plugin if OpenCode or OpenChamber is installed, else the harness"
	@echo "make install-plugin       plugin for an existing OpenCode or OpenChamber"
	@echo "make install-standalone   this repository as the coding harness"
	@echo "make ui                   build the PatternFly console"
	@echo "make start                PatternFly console at http://$(JOROBOT_HOST):$(JOROBOT_PORT)"
	@echo "make stop                 idle evaluation, then shut that server down"
	@echo "make status               pid and URL of the server make start launched"
	@echo "make uninstall-plugin     remove the OpenCode plugin link"
	@echo "Then: opencode auth login, and /models. That is the provider setup."

python-harness:
	$(PYTHON) -m venv $(ROOT)/.venv
	cd $(ROOT) && $(PY) -m pip install -U pip
	cd $(ROOT) && $(PY) -m pip install -e '.[dev,ledger]'

install-core: python-harness

install: python-harness
	$(PY) $(ROOT)/scripts/install.py auto

install-plugin: python-harness
	$(PY) $(ROOT)/scripts/install.py plugin

install-standalone: python-harness
	$(PY) $(ROOT)/scripts/install.py standalone

uninstall-plugin:
	$(PY) $(ROOT)/scripts/install.py uninstall-plugin

ui:
	cd $(ROOT)/ui && if [ -f package-lock.json ]; then npm ci; else npm install; fi && npm run build

start stop status:
	$(PY) $(ROOT)/scripts/appctl.py $@
