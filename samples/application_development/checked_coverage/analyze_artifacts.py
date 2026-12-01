# SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
# SPDX-License-Identifier: Apache-2.0

"""Analyze direct, single-call struct-return assertions in GCC 14.3.0 artifacts."""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

IDENT = r"[A-Za-z_]\w*"
SSA = rf"{IDENT}_\d+|_\d+"
FIELD = rf"({IDENT})\.({IDENT})"
LOCATION = re.compile(r"\[([^][\n]+):(\d+):\d+(?: discrim \d+)?\] ?")
EDGE = r"goto <bb (\d+)>;(?: \[[A-Z]+\])?"


class Unsupported(ValueError):
    """The evidence does not establish a result within the supported subset."""


@dataclass(frozen=True)
class Statement:
    source: str
    line: int | None
    text: str


def functions(source, dump):
    """Yield the named GIMPLE bodies, without signatures or local declarations."""
    for section in re.split(r"(?m)^;; Function ", dump)[1:]:
        name = section.split(maxsplit=1)[0]
        body = section.partition("\n{\n")[2].partition("\n}")[0]
        if body:
            yield name, source, body


def is_local_struct(function, name):
    declarations = function[1].split("<bb ", 1)[0]
    return re.search(rf"(?m)^\s*struct {IDENT} {re.escape(name)};$", declarations) is not None


def statements(function, *, test=False):
    """Project each path onto the same sequence of analysis-relevant operations."""
    source, body = function
    parts = re.split(r"(?m)^\s*<bb (\d+)>\s*:\s*$", body)
    blocks = dict(zip(parts[1::2], parts[2::2], strict=True))
    order = list(blocks)
    if not order or len(blocks) * 2 != len(parts) - 1:
        raise Unsupported("missing or duplicate SSA blocks")
    successors = {}
    operations = {}
    for index, (block, lines) in enumerate(blocks.items()):
        following = order[index + 1:index + 2]
        edges = []
        ops = []
        conditional = False
        returned = False
        vdef_line = None
        for raw in lines.splitlines():
            code = LOCATION.sub("", raw).strip()
            code = re.sub(r"^\[0:0\]\s*", "", code)
            locations = {
                int(location.group(2)) for location in LOCATION.finditer(raw)
                if location.group(1) == source or location.group(1).endswith("/" + source)
            }
            if len(locations) > 1:
                raise Unsupported("multiple source lines in one SSA instruction")
            line = next(iter(locations), None)
            previous_vdef, vdef_line = vdef_line, None
            if re.fullmatch(r"# \.MEM_\d+ = VDEF <[^>]+>", code):
                vdef_line = line
                continue
            if (not code or code.startswith("//") or re.fullmatch(r"<L\d+>:", code)
                    or re.fullmatch(r"# VUSE <[^>]+>", code)):
                continue
            if returned:
                raise Unsupported("unexpected SSA after return")
            if test and re.fullmatch(r"if \(_msg_\d+ != 0\)", code):
                if edges or conditional:
                    raise Unsupported("unexpected Ztest diagnostic branch")
                conditional = True
                continue
            if test and code == "else" and conditional and len(edges) == 1:
                continue
            if match := re.fullmatch(EDGE, code):
                edges.append(match[1])
                continue
            if edges or conditional:
                raise Unsupported("unexpected SSA after a branch")
            if test and re.fullmatch(
                rf'(?:_msg_\d+ = 0;|iftmp\.\d+_\d+ = (?:"(?:\\.|[^"\\])*"|0B);'
                rf'|# iftmp\.\d+_\d+ = PHI <[^>]+>|(?:{SSA}) = ~_ret_\d+;)', code
            ):
                # Ztest generates message selection and assertion-return temporaries.
                # They cannot supply an analyzed value: no definitions are recorded.
                continue
            ops.append(Statement(source, line if line is not None else previous_vdef, code))
            returned = code.startswith("return")

        if ((edges and len(edges) != (2 if conditional else 1))
                or (conditional and not edges)):
            raise Unsupported("incomplete SSA branch")
        successors[block] = edges or ([] if returned else following)
        if not successors[block] and not returned:
            raise Unsupported("SSA path has no return")
        operations[block] = tuple(ops)

    # In order to infer execution without a trace, all paths must have the
    # same operations. Only the Ztest message branches may differ.
    finished = {}
    visiting = set()

    def project(block):
        if block in visiting or block not in operations:
            raise Unsupported("loop or unresolved SSA edge")
        if block not in finished:
            visiting.add(block)
            tails = [project(target) for target in successors[block]]
            if tails and any(tail != tails[0] for tail in tails):
                raise Unsupported("paths disagree on the operations that execute")
            finished[block] = operations[block] + (tails[0] if tails else ())
            visiting.remove(block)
        return finished[block]

    return project(order[0])


@dataclass(frozen=True, eq=False)
class Value:
    statement: Statement
    inputs: tuple = ()


def scalar(values, token, *, parameter=False):
    if token in values:
        return (values[token],)
    if re.fullmatch(r"-?\d+", token) or (parameter and re.fullmatch(rf"(?:{SSA})\(D\)", token)):
        return ()
    raise Unsupported(f"unresolved scalar operand: {token}")


def arithmetic(values, code, *, parameter=False):
    if call := re.fullmatch(rf"({IDENT}) \(.*\)", code):
        raise Unsupported(f"unsupported call: {call[1]}")
    terms = code.split()
    operators = {"+", "-", "*", "==", "!="}
    if len(terms) == 1 or (len(terms) == 3 and terms[1] in operators):
        return tuple(
            dep for token in terms[::2] for dep in scalar(values, token, parameter=parameter)
        )
    raise Unsupported(f"unsupported scalar expression: {code}")


def clobber(code):
    return re.fullmatch(rf"({IDENT}) =\{{v\}} \{{CLOBBER\(eos\)\}};", code)


def producer(function):
    """Track stores to a single local returned by value, not arbitrary memory SSA."""
    fields = {}
    values = {}
    stores = []
    result = None
    record = None
    for stmt in statements(function):
        code = stmt.text
        if match := re.fullmatch(rf"{FIELD} = (.+);", code):
            if record is None and not is_local_struct(function, match[1]):
                raise Unsupported("field stores do not target a local struct")
            if result is not None or (record is not None and record != match[1]):
                raise Unsupported("more than one local aggregate or a store after the return copy")
            record = match[1]
            if stmt.line is None or any(store.statement.line == stmt.line for store in stores):
                raise Unsupported("ambiguous coverage location for a field store")
            value = Value(stmt, arithmetic(values, match[3], parameter=True))
            fields[match[2]] = value
            stores.append(value)
        elif match := re.fullmatch(rf"({SSA}) = (.+);", code):
            dest, rhs = match.groups()
            if field := re.fullmatch(FIELD, rhs):
                if field[1] != record or field[2] not in fields:
                    raise Unsupported(f"unresolved field read: {rhs}")
                inputs = (fields[field[2]],)
            else:
                inputs = arithmetic(values, rhs, parameter=True)
            values[dest] = Value(stmt, inputs)
        elif code == f"<retval> = {record};" and fields and result is None:
            result = dict(fields)
        elif (match := clobber(code)) and match[1] == record and result is not None:
            fields.clear()
        elif code == "return <retval>;" and result is not None:
            return result, stores
        else:
            raise Unsupported(f"unsupported producer SSA: {code}")
    raise Unsupported("no supported struct return")


def count_on(manifest, source, tag, line):
    records = manifest["sources"][source]["tests"].get(tag) or []
    counts = [record["count"] for record in records if record["line_number"] == line]
    if len(counts) != 1:
        raise Unsupported(f"missing or ambiguous gcov count: {source}:{line}")
    return counts[0]


def assertions(manifest, tag, function, definitions):
    values = {}
    record = None
    targets = None
    roots = []
    for stmt in statements(function, test=True):
        code = stmt.text
        if match := re.fullmatch(
            rf"({IDENT}) = ({IDENT}) \((-?\d+(?:, -?\d+)*)\); \[return slot optimization\]", code
        ):
            if targets is not None:
                raise Unsupported("multiple producer calls in one test")
            callee = definitions.get(match[2], [])
            if len(callee) != 1:
                raise Unsupported(f"missing or ambiguous direct callee: {match[2]}")
            record = match[1]
            if not is_local_struct(function, record):
                raise Unsupported("call result is not stored in a local struct")
            if stmt.line is None or count_on(manifest, stmt.source, tag, stmt.line) != 1:
                raise Unsupported("direct call line was not executed exactly once")
            returned, targets = producer(callee[0])
            fields = {field: Value(stmt, (value,)) for field, value in returned.items()}
        elif match := re.fullmatch(r"_ret_\d+ = z_zassert \(([^,]+), .+\);", code):
            if stmt.line is None or count_on(manifest, stmt.source, tag, stmt.line) != 1:
                raise Unsupported("assertion line was not executed exactly once")
            roots.append(Value(stmt, scalar(values, match[1])))
        elif match := re.fullmatch(rf"({SSA}) = (.+);", code):
            dest, rhs = match.groups()
            if field := re.fullmatch(FIELD, rhs):
                if field[1] != record or field[2] not in fields:
                    raise Unsupported(f"unresolved return field: {rhs}")
                inputs = (fields[field[2]],)
            else:
                inputs = arithmetic(values, rhs)
            values[dest] = Value(stmt, inputs)
        elif (match := clobber(code)) and match[1] == record:
            record = None
        elif code != "return;":
            raise Unsupported(f"unsupported test SSA: {code}")
    if not roots or targets is None:
        raise Unsupported("no supported assertion or direct struct-return call")
    return roots, targets


def evidence(root, target):
    """Find one reproducible assertion-to-store chain, if the store is in the slice."""
    pending = [(root, ())]
    visited = set()
    while pending:
        value, prefix = pending.pop()
        if value in visited:
            continue
        visited.add(value)
        stmt = value.statement
        chain = (*prefix, {"source": stmt.source, "line": stmt.line, "ssa": stmt.text})
        if value is target:
            return chain
        pending.extend((dep, chain) for dep in reversed(value.inputs))
    return None


def analyze(path):
    manifest = json.loads(path.read_text())
    if (manifest["gcc_version"], manifest["board"]) != ("14.3.0", "mps2/an385"):
        raise ValueError("expected mps2/an385 artifacts from ARM GCC 14.3.0")
    definitions = {}
    for source, artifact in sorted(manifest["sources"].items()):
        for name, file, body in functions(source, (path.parent / artifact["ssa"]).read_text()):
            definitions.setdefault(name, []).append((file, body))

    results = {}
    for tag in sorted(manifest["tests"]):
        cases = definitions.get(tag.replace(".", "_"), [])
        try:
            if len(cases) != 1:
                raise Unsupported("missing or ambiguous Ztest function")
            roots, targets = assertions(manifest, tag, cases[0], definitions)
            rows = []
            for target in targets:
                stmt = target.statement
                count = None
                try:
                    count = count_on(manifest, stmt.source, tag, stmt.line)
                    if count != 1:
                        raise Unsupported("expected one hit in the straight-line producer")
                    chains = [chain for root in roots if (chain := evidence(root, target))]
                    result = {
                        "classification": "checked" if chains else "executed but unchecked",
                        "assertions": chains,
                    }
                except Unsupported as exc:
                    result = {"classification": "unknown", "reason": str(exc)}
                rows.append({"source": stmt.source, "line": stmt.line, "count": count, **result})
            results[tag] = {
                "statements": sorted(rows, key=lambda row: (row["source"], row["line"])),
            }
        except Unsupported as exc:
            results[tag] = {"classification": "unknown", "reason": str(exc)}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="artifacts.json from collect_artifacts.py")
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.manifest), indent=2, sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Analysis failed: {exc}\n")


if __name__ == "__main__":
    main()
