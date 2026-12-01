# SPDX-FileCopyrightText: Copyright The Zephyr Project Contributors
# SPDX-License-Identifier: Apache-2.0

"""Build the checked coverage sample and collect same-build SSA and gcov data."""

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

BOARD = "mps2/an385"
GCC_VERSION = "14.3.0"


def find_one(directory, pattern):
    matches = list(directory.rglob(pattern))
    if len(matches) != 1:
        raise ValueError(f"expected one {pattern} under {directory}, found {len(matches)}")
    return matches[0]


def read_counts(gcov, notes, counters, source):
    # gcov requires the notes and counters to have the same basename.
    with TemporaryDirectory() as directory:
        temp = Path(directory)
        shutil.copyfile(notes, temp / notes.name)
        data = temp / notes.with_suffix(".gcda").name
        shutil.copyfile(counters, data)
        result = subprocess.check_output(
            [gcov, "--stdout", "--json-format", "--branch-probabilities", data],
            cwd=temp,
            text=True,
        )
    coverage = json.loads(result)
    if coverage["gcc_version"] != GCC_VERSION:
        raise ValueError(f"unexpected gcov JSON GCC version in {counters}")

    def source_path(entry):
        return (Path(coverage["current_working_directory"]) / entry["file"]).resolve()

    matches = [entry for entry in coverage["files"] if source_path(entry) == source]
    if len(matches) != 1 or not matches[0]["lines"]:
        raise ValueError(f"missing or ambiguous gcov lines for {source} in {counters}")
    return sorted(matches[0]["lines"], key=lambda line: line["line_number"])


def collect(output, sdk, jobs, modules):
    sample = Path(__file__).resolve().parent
    zephyr = sample.parents[2]
    bin_dir = sdk / "gnu" / "arm-zephyr-eabi" / "bin"
    gcc = bin_dir / "arm-zephyr-eabi-gcc"
    gcov = bin_dir / "arm-zephyr-eabi-gcov"
    gcc_version = subprocess.check_output([gcc, "-dumpfullversion"], text=True).strip()
    if gcc_version != GCC_VERSION:
        raise ValueError(f"expected ARM GCC {GCC_VERSION}, found {gcc_version}")

    output.mkdir(parents=True, exist_ok=False)
    build = output / "twister"
    env = dict(
        os.environ,
        ZEPHYR_BASE=str(zephyr),
        ZEPHYR_SDK_INSTALL_DIR=str(sdk),
        ZEPHYR_TOOLCHAIN_VARIANT="zephyr",
    )
    module_args = ["-x", "ZEPHYR_MODULES=" + ";".join(str(path.resolve()) for path in modules)]
    subprocess.run(
        [
            "west", "twister", "-p", BOARD, "-T", str(sample.relative_to(zephyr)),
            "--coverage-tool", "lcov", "--gcov-tool", str(gcov),
            "--coverage-formats", "lcov", "--coverage-per-test", "--coverage-per-instance",
            "--disable-coverage-aggregation", "-O", str(build), "-j", str(jobs),
            *(module_args if modules else []),
        ],
        cwd=zephyr,
        env=env,
        check=True,
    )

    report = json.loads((build / "twister.json").read_text())
    suites = report["testsuites"]
    if len(suites) != 1 or suites[0]["status"] != "passed":
        raise ValueError("expected one passing Twister instance")
    cases = suites[0]["testcases"]
    if not cases or any(case["status"] != "passed" for case in cases):
        raise ValueError("expected all sample test cases to run and pass")
    # Twister strips the Ztest test_ prefix; semihosted counters retain it.
    test_tags = {}
    for case in cases:
        suite, name = case["identifier"].removeprefix(suites[0]["name"] + ".").rsplit(".", 1)
        test_tags[f"{suite}.test_{name}"] = case["identifier"]

    cache = find_one(build, "CMakeCache.txt")
    compilers = [
        Path(line.split("=", 1)[1]).resolve()
        for line in cache.read_text().splitlines()
        if line.startswith("CMAKE_C_COMPILER:") and "=" in line
    ]
    if compilers != [gcc.resolve()]:
        raise ValueError(f"build did not use the requested ARM GCC: {compilers}")

    obj_dir = cache.parent / "CMakeFiles" / "app.dir" / "src"
    sources = {}
    seen_tags = set()
    for source in sorted((sample / "src").glob("*.c")):
        notes = find_one(obj_dir, f"{source.name}.gcno")
        ssa = find_one(obj_dir, f"{source.name}.*.ssa")
        # The runtime can omit untouched translation units. Keep those gaps
        # explicit instead of manufacturing zero counts.
        reports = dict.fromkeys(test_tags)
        for counters in sorted(obj_dir.glob(f"{notes.stem}.gcda.*@@*")):
            tag = counters.name.split("@@", 1)[1]
            if "." not in tag:
                continue  # Suite-level counters are not per-test evidence.
            if tag not in reports or reports[tag] is not None:
                raise ValueError(f"unknown or duplicate counter tag for {source.name}: {tag}")
            reports[tag] = read_counts(gcov, notes, counters, source)
            seen_tags.add(tag)
        sources[source.relative_to(zephyr).as_posix()] = {
            "ssa": ssa.relative_to(output).as_posix(),
            "tests": reports,
        }
    missing_tags = test_tags.keys() - seen_tags
    if missing_tags:
        raise ValueError(f"no application counters for these tests: {sorted(missing_tags)}")

    manifest = {
        "board": BOARD,
        "gcc_version": gcc_version,
        "tests": test_tags,
        "sources": sources,
    }
    artifact = output / "artifacts.json"
    artifact.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(f"Artifacts: {artifact}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", required=True, type=Path, help="Zephyr SDK installation root")
    parser.add_argument("--output", required=True, type=Path, help="new output directory")
    parser.add_argument("-j", "--jobs", default=2, type=int, help="Twister build jobs")
    parser.add_argument("--module", action="append", default=[], type=Path,
                        help="restrict the build to these Zephyr modules (repeatable)")
    args = parser.parse_args()
    try:
        collect(args.output.resolve(), args.sdk.resolve(), args.jobs, args.module)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Artifact collection failed: {exc}\n")


if __name__ == "__main__":
    main()
