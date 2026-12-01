/*
 * SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include "receipt.h"

struct checked_coverage_receipt checked_coverage_make_receipt(int32_t price, int32_t quantity,
							     int32_t shipping)
{
	struct checked_coverage_receipt receipt;

	receipt.subtotal = price * quantity;
	receipt.total = receipt.subtotal + shipping;
	return receipt;
}
