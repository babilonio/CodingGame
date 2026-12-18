PYTHON ?= python3
CXX ?= g++
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra -Wpedantic
.PHONY: all build test verify benchmark history
all: verify

build: build/bot
build/bot: royale/bot.cpp Makefile
	mkdir -p build
	$(CXX) $(CXXFLAGS) $< -o $@

test: build
	$(PYTHON) -m unittest discover -s python/tests -v

verify: test
	$(PYTHON) -m python.royale compare --strict

benchmark: build
	$(PYTHON) -m python.royale benchmark

history:
	$(PYTHON) -m python.royale history
