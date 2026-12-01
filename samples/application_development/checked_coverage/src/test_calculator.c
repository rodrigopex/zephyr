/*
 * SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/ztest.h>

#include "calculator.h"

ZTEST(checked_coverage, test_mode_one)
{
	int32_t result = checked_coverage_calculate(10, 1);

	zassert_equal(result, 20);
}

ZTEST(checked_coverage, test_mode_two)
{
	int32_t result = checked_coverage_calculate(10, 0);

	zassert_equal(result, 30);
}

ZTEST_SUITE(checked_coverage, NULL, NULL, NULL, NULL, NULL);
