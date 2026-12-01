/*
 * SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include "calculator.h"

int32_t checked_coverage_calculate(int32_t input, int32_t mode)
{
	int32_t doubled = input * 2;
	int32_t tripled = input * 3;

	if (mode == 1) {
		return doubled;
	}

	return tripled;
}
