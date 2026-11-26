"""Isolated TypeScript shader capability mutation checks."""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

NODE = shutil.which("node")
if NODE is None:
    raise RuntimeError("Node.js executable not found in PATH")

SCHEMA = "src/bridge/shader-capability-schemas.ts"

TARGET = "validates concrete socket capability output"

PAGINATION_TARGET = "validates pagination consistency"

PAGINATION_MUTATIONS = {
    "ignore_remaining_count",
    "ignore_page_progress",
    "ignore_continuation_offset",
}

MUTATIONS = [
    (
        "ignore_utf16_limit",
        'typeof value === "string" && value.length <= 4096',
        'typeof value === "string"',
    ),
    (
        "ignore_remaining_count",
        "if (count > remaining) {",
        "if (false) {",
    ),
    (
        "ignore_page_progress",
        "if (remaining > 0 && count === 0) {",
        "if (false) {",
    ),
    (
        "ignore_continuation_offset",
        "if (page.next_offset !== expectedNext) {",
        "if (false) {",
    ),
    (
        "ignore_enabled",
        "socket.enabled !== true ||",
        "false ||",
    ),
    (
        "ignore_readability_consistency",
        "socket.readable !== (socket.value !== null)",
        "false",
    ),
    (
        "ignore_tree_editability",
        "result.tree_editable !== true",
        "false",
    ),
    (
        "ignore_required_value",
        "!socket.readable ||",
        "false ||",
    ),
    (
        "ignore_blocking_reason",
        "socket.write_eligible !== (socket.blocked_reason === null)",
        "false",
    ),
    (
        "ignore_declared_support",
        "!socket.write_supported ||",
        "false ||",
    ),
    (
        "ignore_link",
        "socket.linked !== false ||",
        "false ||",
    ),
    (
        "ignore_availability",
        "socket.unavailable !== false ||",
        "false ||",
    ),
    (
        "ignore_rna_readonly",
        "socket.rna_readonly !== false ||",
        "false ||",
    ),
    (
        "ignore_value_type",
        "if (!valid) {",
        "if (false) {",
    ),
    (
        "ignore_material_editability",
        "result.material_editable !== true ||",
        "false ||",
    ),
]


def run(work):
    report = work / "mutation-report.json"
    report.unlink(missing_ok=True)

    process = subprocess.run(
        [
            str(NODE),
            str(ROOT / "node_modules/vitest/vitest.mjs"),
            "run",
            "tests/unit/shader-capabilities.test.ts",
            "--reporter=json",
            "--outputFile=" + str(report),
        ],
        cwd=work,
        capture_output=True,
        text=True,
        timeout=90,
    )

    if not report.exists():
        raise RuntimeError(
            "No test report: " + process.stdout + process.stderr
        )

    data = json.loads(report.read_text(encoding="utf-8"))

    results = [
        assertion
        for file in data["testResults"]
        for assertion in file["assertionResults"]
    ]

    if len(results) != 5 or any(
        item["status"] not in ("passed", "failed")
        for item in results
    ):
        raise RuntimeError("Unexpected test results: " + str(results))

    return process.returncode, results


def baseline(work):
    code, results = run(work)

    if code != 0 or any(
        item["status"] != "passed" for item in results
    ):
        raise RuntimeError("Baseline failed: " + str(results))


with tempfile.TemporaryDirectory(
    prefix="shader-ts-mutations-", dir=ROOT
) as tmp:
    work = Path(tmp)

    for folder in ("src", "tests"):
        shutil.copytree(ROOT / folder, work / folder)

    for name in ("package.json", "tsconfig.json"):
        shutil.copy2(ROOT / name, work / name)

    baseline(work)
    print("PASS: baseline (5 tests)", flush=True)

    path = work / SCHEMA
    original = path.read_bytes()

    for label, old, new in MUTATIONS:
        old, new = old.encode(), new.encode()

        if original.count(old) != 1:
            raise RuntimeError(
                "Mutation anchor missing or ambiguous: " + label
            )

        try:
            path.write_bytes(original.replace(old, new, 1))

            code, results = run(work)

            failed = [
                item for item in results
                if item["status"] == "failed"
            ]

            expected_targets = {TARGET}

            if label in PAGINATION_MUTATIONS:
                expected_targets = {PAGINATION_TARGET}

                if label != "ignore_page_progress":
                    expected_targets.add(TARGET)

            if (
                code != 1
                or len(failed) != len(expected_targets)
                or {item["title"] for item in failed} != expected_targets
                or not any(
                    "AssertionError" in str(message)
                    and "expected true to be false" in str(message)
                    for item in failed for message in item.get("failureMessages", [])
                )
            ):
                raise RuntimeError(
                    "Mutation not killed by intended assertion: "
                    + label + " " + str(results)
                )

            print("KILLED: " + label, flush=True)

        finally:
            path.write_bytes(original)

        baseline(work)

    print(
        f"PASS: {len(MUTATIONS)}/{len(MUTATIONS)} "
        "isolated TypeScript mutations and restored baselines",
        flush=True,
    )
