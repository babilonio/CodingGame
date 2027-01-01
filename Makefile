PYTHON ?= python3
CXX ?= g++
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra -Wpedantic
PRODUCTS := $(sort $(notdir $(patsubst %/bot.cpp,%,$(wildcard products/*/bot.cpp))))
PRODUCT ?= code_royale
ifeq ($(filter $(PRODUCTS),$(PRODUCT)),)
$(error Unknown PRODUCT. Choose one of $(PRODUCTS))
endif
BOT := build/$(PRODUCT)/bot
CLI := $(PYTHON) -m products.$(PRODUCT)

.PHONY: all build test test-product verify verify-port strategy mutations benchmark history phase2 candidate check-all
all: verify
build: $(BOT)

build/%/bot: products/%/bot.cpp Makefile
	mkdir -p $(@D)
	$(CXX) $(CXXFLAGS) $< -o $@

test: build
	$(PYTHON) -m unittest discover -s factory/tests -b -v
	$(PYTHON) -m unittest discover -s products/$(PRODUCT)/tests -v
	$(PYTHON) -m factory.experiment_tests $(PRODUCT)

test-product: build
	$(PYTHON) -m unittest discover -s products/$(PRODUCT)/tests -v
	$(PYTHON) -m factory.experiment_tests $(PRODUCT)

verify verify-port: test
	$(CLI) check --mode port
	$(CLI) compare --strict

strategy: test
	$(CLI) check --mode strategy

mutations: build
	CXX="$(CXX)" CXXFLAGS="$(CXXFLAGS)" $(CLI) mutations

benchmark: build
	$(CLI) benchmark

history:
	$(CLI) history

phase2: verify strategy mutations
candidate: build
	$(PYTHON) -B -m factory.candidate check $(PRODUCT)
check-all:
	@status=0; \
	for product in $(PRODUCTS); do \
	  echo "==> $$product phase2"; \
	  if $(MAKE) PRODUCT=$$product phase2; then \
	    echo "PASS $$product phase2"; \
	  else \
	    echo "FAIL $$product phase2"; \
	    status=1; \
	  fi; \
	  if [ -f products/$$product/candidate.json ]; then \
	    echo "==> $$product candidate"; \
	    if $(MAKE) PRODUCT=$$product candidate; then \
	      echo "PASS $$product candidate"; \
	    else \
	      echo "FAIL $$product candidate"; \
	      status=1; \
	    fi; \
	  fi; \
	done; \
	if [ $$status -ne 0 ]; then \
	  echo "check-all: one or more products failed"; \
	fi; \
	exit $$status
