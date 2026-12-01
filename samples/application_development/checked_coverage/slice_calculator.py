# SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
# SPDX-License-Identifier: Apache-2.0

"""Walk the manually reconstructed Ztest assertion slices."""


def backward_slice(dependencies, root):
    visited = set()
    pending = [root]
    while pending:
        node = pending.pop()
        if node not in visited:
            visited.add(node)
            pending.extend(dependencies.get(node, ()))
    return visited


def main():
    statements = {"doubled", "tripled", "condition", "return doubled", "return tripled"}
    always_executed = {"doubled", "tripled", "condition"}
    suite_executed = set()
    suite_checked = set()

    # gcov identifies the executed predecessor for each test. That predecessor supplies
    # the PHI operand in the calculator's SSA; the condition controls which one is used.
    for test, computation in (("test_mode_one", "doubled"), ("test_mode_two", "tripled")):
        selected_return = f"return {computation}"
        dependencies = {
            "doubled": ("input",),
            "tripled": ("input",),
            "condition": ("mode",),
            selected_return: (computation, "condition"),
            "result": (selected_return,),
            "assertion": ("result",),
        }
        executed = always_executed | {selected_return}
        checked = executed & backward_slice(dependencies, "assertion")
        print(f"{test}:")
        print(f"  Checked: {', '.join(sorted(checked))}")
        print(f"  Executed but unchecked: {', '.join(sorted(executed - checked))}")
        print(f"  Unexecuted: {', '.join(sorted(statements - executed))}")
        print(f"  Executed: {len(executed)}/{len(statements)}; "
              f"checked: {len(checked)}/{len(statements)}")
        suite_executed |= executed
        suite_checked |= checked

    print(f"Suite union: executed {len(suite_executed)}/{len(statements)}; "
          f"checked {len(suite_checked)}/{len(statements)}")


if __name__ == "__main__":
    main()
