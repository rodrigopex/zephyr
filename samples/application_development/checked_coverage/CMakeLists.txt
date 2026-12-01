# SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
# SPDX-License-Identifier: Apache-2.0

cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(checked_coverage)

if(NOT CMAKE_C_COMPILER_ID STREQUAL "GNU")
  message(FATAL_ERROR "The checked coverage sample requires GCC GIMPLE dumps")
endif()

target_sources(app PRIVATE
  src/calculator.c
  src/receipt.c
  src/test_calculator.c
  src/test_receipt.c
)

target_compile_options(app PRIVATE
  -fdump-tree-gimple
  -fdump-tree-ssa-lineno-vops
  -fdump-tree-cfg-graph
)
