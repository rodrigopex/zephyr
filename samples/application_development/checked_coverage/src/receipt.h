/*
 * SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef CHECKED_COVERAGE_RECEIPT_H_
#define CHECKED_COVERAGE_RECEIPT_H_

#include <stdint.h>

struct checked_coverage_receipt {
	int32_t subtotal;
	int32_t total;
};

struct checked_coverage_receipt checked_coverage_make_receipt(int32_t price, int32_t quantity,
							     int32_t shipping);

#endif /* CHECKED_COVERAGE_RECEIPT_H_ */
