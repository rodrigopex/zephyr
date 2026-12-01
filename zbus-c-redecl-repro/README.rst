..
   SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
   SPDX-License-Identifier: Apache-2.0

Reproduce the zbus GCC C redeclaration warning
=============================================

This standalone Zephyr application reproduces the GCC warning introduced by the
original head of `Zephyr PR #127288
<https://github.com/zephyrproject-rtos/zephyr/pull/127288>`_. It promotes
``-Wredundant-decls`` to an error only for ``src/main.c`` and suppresses unrelated
redeclarations only while including the zbus header.

Use a west workspace with the Zephyr SDK GNU compiler for ARM installed. If you
checked out the reproducer branch, run this from the ``zbus-c-redecl-repro``
directory:

.. code-block:: sh

   ZEPHYR_BASE="$(cd .. && pwd -P)" ZEPHYR_TOOLCHAIN_VARIANT=zephyr/gnu \
     west build -p always -b qemu_cortex_m3 .

If you copied only the application, use a separate checkout of the original PR
head. From the workspace root, fetch the commit if your ``zephyr`` clone does
not already contain it:

.. code-block:: sh

   git -C zephyr fetch https://github.com/zephyrproject-rtos/zephyr.git refs/pull/127288/head

Create a separate checkout so the build uses the original PR head rather than
any local revision:

.. code-block:: sh

   APP=/absolute/path/to/zbus-c-redecl-repro
   git -C zephyr worktree add --detach "$PWD/zephyr-pr-127288" \
     c3965e208252d7111b4fcb2343f82c9b474685cf
   ZEPHYR_BASE="$PWD/zephyr-pr-127288" ZEPHYR_TOOLCHAIN_VARIANT=zephyr/gnu \
     west build -p always -b qemu_cortex_m3 "$APP" -d build-zbus-c-redecl

The build should fail on the two macro definitions with
``redundant redeclaration of 'chan'`` and ``redundant redeclaration of 'lis'``.
To compare with the PR's parent (``17bf798be778141eac04c61fae6633a14019069d``)
or the revised patch, rerun the build with ``ZEPHYR_BASE`` pointing at that
checkout. Both should link. No emulator run is needed.
