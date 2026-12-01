.. SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
.. SPDX-License-Identifier: Apache-2.0

.. zephyr:code-sample:: checked_coverage
   :name: Checked coverage with GCC SSA

   Compare what two Ztest cases execute with what their assertions depend on.

Overview
********

The calculator doubles and triples an input before choosing which value to
return. Each test checks a different return value. GCC's GIMPLE single static
assignment (SSA) dump shows the dependencies, and per-test gcov counters show
which branch each test took.

Build and run
*************

From the Zephyr repository root, use the Zephyr SDK (ARM GCC and QEMU) and
Twister's lcov backend:

.. code-block:: console

   west twister -p mps2/an385 -T samples/application_development/checked_coverage \
     --coverage-tool lcov --coverage-formats lcov --coverage-per-test \
     --coverage-per-instance --disable-coverage-aggregation -O twister-checked-coverage

All four Ztest cases should pass. Find the GIMPLE, SSA and CFG dumps for
``calculator.c`` and ``test_calculator.c`` under ``CMakeFiles/app.dir/src/``
inside the Twister instance. In the test SSA, follow the predicate passed to
``z_zassert`` back to the calculator call. In the calculator SSA, the return
value is a PHI with one argument from each branch. Match the executed return
line to its PHI predecessor, and include the branch condition because it
selects the value used by the assertion.

Twister's summary and coverage matrix filter out sources under ``samples/``.
To see this sample's counters, use the SDK's matching ``arm-zephyr-eabi-gcov``
directly. For each file tagged with ``@@checked_coverage.test_*``, pair its
counters with the ``.gcno`` file from the same build. With ``gcov`` set to the
path of the SDK's ARM gcov executable:

.. code-block:: sh

   notes=$(find twister-checked-coverage -name calculator.c.gcno)
   obj=$(dirname "$notes")
   for dump in "$obj"/calculator.c.gcda.*@@checked_coverage.test_*; do
     tmp=$(mktemp -d)
     cp "$notes" "$tmp/calculator.c.gcno"
     cp "$dump" "$tmp/calculator.c.gcda"
     printf '%s\n' "${dump##*@@}"
     "$gcov" -t -b "$tmp/calculator.c.gcda"
     rm "$tmp/calculator.c.gcno" "$tmp/calculator.c.gcda"
     rmdir "$tmp"
   done

Reproduce the manually reconstructed backward slices:

.. code-block:: console

   python3 samples/application_development/checked_coverage/slice_calculator.py

Collect machine-readable artifacts
**********************************

On Linux, with a configured west workspace and ``lcov`` installed, run
the collector from the Zephyr repository root. Set ``ZEPHYR_SDK_INSTALL_DIR``
to the root of a Zephyr SDK with ARM GCC 14.3.0, the version supported by
this experiment:

.. code-block:: console

   python3 samples/application_development/checked_coverage/collect_artifacts.py \
     --sdk "$ZEPHYR_SDK_INSTALL_DIR" --output build/checked-coverage/phase1

By default, the build uses the west workspace's modules. To use only the
CMSIS modules needed for this sample, pass ``--module`` twice with the
paths to ``modules/hal/cmsis`` and ``modules/hal/cmsis_6`` in that workspace.

Use a new output directory for every run. The collector runs Twister on
``mps2/an385``, verifies the compiler used by the build and exports per-test
line and branch counts using the matching SDK ``gcov``. The output directory
contains the raw build and test reports under ``twister/`` and an
``artifacts.json`` manifest. The manifest maps each sample source to its
SSA path relative to that directory and to the gcov records for each test.
A ``null`` record means no tagged counter file was produced for that
source and test; it is not a measured zero. The collector does not infer
which lines contributed to an assertion.

Analyze receipt assertions
**************************

Pass the collected manifest to the analyzer. This step uses Python only and
does not rebuild or run the sample:

.. code-block:: console

   python3 samples/application_development/checked_coverage/analyze_artifacts.py \
     build/checked-coverage/phase1/artifacts.json

The JSON report is keyed by Ztest case. It reports the execution count and
classification of each supported field-store line in the producing function.
For checked lines, ``assertions`` lists dependency chains from the assertion
predicate through the test's field read and direct call to the store. The
subtotal store is checked in both receipt tests. The total store is executed
but unchecked in ``test_subtotal_only`` and checked in
``test_subtotal_and_total``.

This analyzer supports one direct call to a straight-line producer returning
a local struct by value, direct field reads, and simple scalar expressions.
It requires the same relevant operations on all paths through the test's
lowered Ztest assertion code, and evidence that the call and assertion lines
each ran once. It does not resolve the calculator's conditional return or
analyze indirect memory accesses. Unsupported test shapes and missing
evidence produce ``unknown`` with a reason. The report does not classify
all executable lines or treat missing coverage as non-execution.

Limitations:

* Only ``zassert_*`` predicates count as assertions. ``zexpect_*``,
  ``zassume_*`` and assertions inside helper functions make the test
  ``unknown``.
* A second producer call, a copy of the returned struct, or passing its
  address to another function makes the test ``unknown``.
* *Checked* means the value reaches an assertion predicate, not that the
  predicate is a strong oracle. ``zassert_equal(actual.total, actual.total)``
  checks the total store by this definition.
* A store overwritten before the return is reported as executed but
  unchecked, because no assertion can observe it.

Validating the analyzer
=======================

Run the regression tests from the sample directory:

.. code-block:: console

   python3 -m unittest test_analyze_artifacts

Two independent collections of the unmodified sample produced
byte-identical analyzer reports. Two temporary mutants of ``receipt.c``,
built from a copy of the sample, matched the analyzer's predictions: a
test fails only if it checks the mutated line and the mutation changes the
value for its inputs.

.. list-table::
   :header-rows: 1

   * - Mutant
     - ``test_subtotal_only``
     - ``test_subtotal_and_total``
   * - ``price * quantity`` → ``price + quantity``
     - Fails (line 13 checked)
     - Fails (line 13 checked)
   * - ``+ shipping`` → ``- shipping``
     - Passes (line 14 unchecked)
     - Fails (line 14 checked)

Results
*******

Each test executes both multiplications, the condition, and one return.
``test_mode_one`` checks the doubled value; the tripled value is executed but
unchecked. ``test_mode_two`` reverses those roles. Counting only the two
assignments, the condition, and the two returns, each test executes four of
five statements and checks three of five. The suite union checks all five,
even though each test leaves one executed statement unchecked.

These counts are not gcov line coverage. Here, *checked* means contributing
to the observed assertion, not that the statement is proven correct.
``slice_calculator.py`` still walks a hand-written graph for the calculator;
only the branch-free receipt analysis is automated.

Branch-free receipt experiment
******************************

The same Twister run also exercises ``receipt.c``. Both receipt tests pass
the same values: a price of 10, a quantity of 2, and shipping of 5.
``test_subtotal_only`` asserts that the subtotal is 20.
``test_subtotal_and_total`` also asserts that the total is 25.

Read the per-test counters using the same procedure as above, substituting
``receipt.c`` for ``calculator.c`` and ``@@receipt.test_*`` for
``@@checked_coverage.test_*``. Both calculations execute once in both
tests. In the SSA, the first test reads only the returned ``subtotal``
field, while the second also reads ``total``. The shipping calculation
therefore contributes only to the second test's assertions.

To test that prediction, make a temporary copy of the sample and change
``receipt.subtotal + shipping`` to ``receipt.subtotal - shipping``. Run
Twister on the copy. The subtotal-only test still passes, but the test
that checks the total fails: the total is now 15 instead of 25. This
validates the prediction for one fault; it does not validate an automatic
dependency analyzer or establish that the assertions cover the full spec.
