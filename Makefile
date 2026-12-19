PYTHON ?= python3
CXX ?= g++
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra -Wpedantic
.PHONY: all build test verify verify-port strategy mutations benchmark history
all: verify

build: build/bot
build/bot: royale/bot.cpp Makefile
	mkdir -p build
	$(CXX) $(CXXFLAGS) $< -o $@

test: build
	$(PYTHON) -m unittest discover -s python/tests -bv

verify: verify-port

verify-port: build
	$(PYTHON) -m python.royale check --mode port
	$(MAKE) test
	$(PYTHON) -m python.royale compare --strict

strategy: build
	$(PYTHON) -m python.royale check --mode strategy
	$(MAKE) test

mutations: build
	CXX="$(CXX)" CXXFLAGS="$(CXXFLAGS)" $(PYTHON) -m python.royale.mutations

benchmark: build
	$(PYTHON) -m python.royale benchmark

history:
	$(PYTHON) -m python.royale history
