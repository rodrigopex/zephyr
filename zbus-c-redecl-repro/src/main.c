/*
 * SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

/* Suppress unrelated header diagnostics, but keep the warning for this file. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wredundant-decls"
#include <zephyr/zbus/zbus.h>
#pragma GCC diagnostic pop

struct message {
	uint32_t value;
};

ZBUS_CHAN_DECLARE(chan);

static void on_message(const struct zbus_channel *channel)
{
	ARG_UNUSED(channel);
}

/* The observer list provides the listener's first declaration. */
ZBUS_CHAN_DEFINE(chan, struct message, NULL, NULL, ZBUS_OBSERVERS(lis), ZBUS_MSG_INIT(0U));
ZBUS_LISTENER_DEFINE(lis, on_message);

int main(void)
{
	return 0;
}
