/*
 * SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/ztest.h>

#include "receipt.h"

ZTEST(receipt, test_subtotal_only)
{
	struct checked_coverage_receipt actual = checked_coverage_make_receipt(10, 2, 5);

	zassert_equal(actual.subtotal, 20);
}

ZTEST(receipt, test_subtotal_and_total)
{
	struct checked_coverage_receipt actual = checked_coverage_make_receipt(10, 2, 5);

	zassert_equal(actual.subtotal, 20);
	zassert_equal(actual.total, 25);
}

ZTEST_SUITE(receipt, NULL, NULL, NULL, NULL, NULL);
