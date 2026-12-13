# Host harness: translated C + harness.c, TRACE hook on.
# Default: split build (work/gen_exec, 18 files, one function per region).
# Compiler: clang -O0 builds the single-file prog_exec.c (one 54,500-insn
# function) in ~16 s; gcc -O0/-O2 on it did not finish in >3 min under load
# (killed twice). Split + gcc should also work. prog_*.c include "rt.h"
# from ../work (WoF rt.h copy, host version).
CC ?= clang
CFLAGS ?= -O0 -DHOST -DTRACE -I../work -Wall -Wno-unused-variable
GEN := $(wildcard ../work/gen_exec/*.c)
harness: harness.c $(GEN) ../work/rt.h
	$(CC) $(CFLAGS) -o harness harness.c $(GEN)
harness_single: harness.c ../work/prog_exec.c ../work/rt.h
	$(CC) $(CFLAGS) -o harness_single harness.c ../work/prog_exec.c
clean:
	rm -f harness harness_single
