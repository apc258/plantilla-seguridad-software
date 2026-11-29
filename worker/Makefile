
# AI Agent Marketplace
# Modulo 1 - Compilacion segura del robot C++

CXX ?= g++

CXXFLAGS ?= -std=c++17 -O2 -g -Wall -Wextra -Wpedantic -fstack-protector-strong -D_FORTIFY_SOURCE=2 -fPIE

LDFLAGS ?= -pie -Wl,-z,relro,-z,now -Wl,-z,noexecstack

LDLIBS := -lcurl

robot: src/robot.cpp
	$(CXX) $(CXXFLAGS) $< -o $@ $(LDFLAGS) $(LDLIBS)

clean:
	rm -f robot

.PHONY: clean
