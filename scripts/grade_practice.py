#!/usr/bin/env python3
"""
Git Basics SQL Practice grader.

This script is designed to be run from GitHub Actions on pull_request events.
It grades learner PRs as Complete or Incomplete based on the course practice
checklist branch names, target files, and commit messages.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()

ROUND_RULES = {
    "docs/add-analysis-note": {
        "round": "Round 1 — Edit an analysis note",
        "expected_file": "analysis-notes/visit-count-notes.md",
        "expected_commit": "docs: add analysis note",
        "specific_check": "markdown_note",
    },
    "analysis/clarify-visit-query": {
        "round": "Round 2 — Update a SQL query comment",
        "expected_file": "queries/01-count-visits.sql",
        "expected_commit": "docs: clarify visit count query",
        "specific_check": "sql_comment",
    },
    "metadata/define-visit-date": {
        "round": "Round 3 — Improve a data dictionary entry",
        "expected_file": "data-dictionary/fields.md",
        "expected_commit": "docs: define visit date field",
        "specific_check": "dictionary_row",
    },
}

FEEDBACK_LABEL = "practice-feedback"
FEEDBACK_TITLE_MARKER = "[feedback]"
FEEDBACK_COMMIT = "docs: address review feedback"

BAD_CONTENT_PATTERNS = {
    "possible credential": re.compile(
        r"(?i)\b(password|passwd|secret|token|api[_-]?key)\s*[:=]"
    ),
    "possible connection string": re.compile(
        r"(?i)\b(server|host|uid|user id|database)\s*=\s*[^;\n]+;"
    ),
    "private-looking hostname": re.compile(
        r"(?i)\b[a-z0-9-]+(\.[a-z0-9-]+)*\.(local|internal|corp|lan)\b"
    ),
}


def run_git(args: list[str], check: bool = True) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    if check and result.returncode != 0:
        print(result.stderr)
        raise RuntimeError(f"git {' '.join(args)} failed")

    return result.stdout.strip()


def load_event() -> dict:
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        return {}

    path = Path(event_path)
    if not path.exists():
        return {}

    return json.loads(path.read_text())


def markdown_escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def get_pr_context() -> tuple[str, str, str, set[str], str]:
    event = load_event()
    pr = event.get("pull_request", {})

    head_ref = (
        pr.get("head", {}).get("ref")
        or os.environ.get("GITHUB_HEAD_REF")
        or run_git(["branch", "--show-current"], check=False)
    )

    base_ref = (
        pr.get("base", {}).get("ref")
        or os.environ.get("GITHUB_BASE_REF")
        or "main"
    )

    title = pr.get("title", "")

    labels = {
        label.get("name", "").lower()
        for label in pr.get("labels", [])
        if isinstance(label, dict)
    }

    return head_ref, base_ref, title, labels, pr.get("html_url", "")


def fetch_base(base_ref: str) -> str:
    run_git(
        [
            "fetch",
            "--no-tags",
            "origin",
            f"+refs/heads/{base_ref}:refs/remotes/origin/{base_ref}",
        ],
        check=True,
    )

    return f"origin/{base_ref}"


def changed_files(base_ref: str) -> list[str]:
    output = run_git(
        [
            "diff",
            "--name-only",
            "--diff-filter=ACMRT",
            f"{base_ref}...HEAD",
        ]
    )
    return [line.strip() for line in output.splitlines() if line.strip()]


def commit_subjects(base_ref: str) -> list[str]:
    output = run_git(["log", "--format=%s", f"{base_ref}..HEAD"])
    return [line.strip() for line in output.splitlines() if line.strip()]


def added_lines(base_ref: str, file_path: str) -> list[str]:
    output = run_git(
        [
            "diff",
            "--unified=0",
            f"{base_ref}...HEAD",
            "--",
            file_path,
        ],
        check=False,
    )

    lines: list[str] = []

    for line in output.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            lines.append(line[1:])

    return lines


def non_empty_added_lines(base_ref: str, file_path: str) -> list[str]:
    return [line for line in added_lines(base_ref, file_path) if line.strip()]


def scan_changed_files(files: list[str]) -> list[str]:
    findings: list[str] = []

    for file_name in files:
        path = ROOT / file_name

        if not path.exists() or not path.is_file():
            continue

        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue

        for label, pattern in BAD_CONTENT_PATTERNS.items():
            if pattern.search(text):
                findings.append(f"{file_name}: {label}")

    return findings


def round_specific_check(check_name: str, added: list[str]) -> tuple[bool, str]:
    if check_name == "markdown_note":
        meaningful_lines = [
            line
            for line in added
            if line.strip()
            and not line.strip().startswith("#")
            and len(line.strip()) >= 8
        ]

        return (
            bool(meaningful_lines),
            "Adds at least one meaningful note line.",
        )

    if check_name == "sql_comment":
        comment_lines = [
            line
            for line in added
            if re.match(r"^\s*--\s+\S+", line)
        ]

        return (
            bool(comment_lines),
            "Adds or improves at least one SQL comment line.",
        )

    if check_name == "dictionary_row":
        table_lines = [
            line
            for line in added
            if line.strip().startswith("|") and line.count("|") >= 4
        ]

        return (
            bool(table_lines),
            "Adds or revises a Markdown table row.",
        )

    return True, "No round-specific content check configured."


def emit_annotation(level: str, title: str, message: str) -> None:
    safe_title = title.replace("\n", " ")
    safe_message = message.replace("\n", " ")
    print(f"::{level} title={safe_title}::{safe_message}")


def write_summary(lines: list[str]) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        Path(summary_path).write_text("\n".join(lines) + "\n")
    else:
        print("\n".join(lines))


def main() -> int:
    head_ref, base_ref_name, pr_title, labels, pr_url = get_pr_context()
    base_ref = fetch_base(base_ref_name)

    files = changed_files(base_ref)
    commits = commit_subjects(base_ref)

    checks: list[tuple[str, bool, str]] = []
    warnings: list[str] = []

    def add_check(name: str, passed: bool, detail: str) -> None:
        checks.append((name, passed, detail))
        if not passed:
            emit_annotation("error", "Practice round incomplete", f"{name}: {detail}")

    def add_warning(message: str) -> None:
        warnings.append(message)
        emit_annotation("warning", "Practice round warning", message)

    rule = ROUND_RULES.get(head_ref)

    add_check(
        "Recognized practice branch",
        rule is not None,
        (
            f"Branch `{head_ref}` maps to a checklist round."
            if rule
            else "Use one of: "
            + ", ".join(f"`{branch}`" for branch in ROUND_RULES)
        ),
    )

    if rule is not None:
        expected_file = rule["expected_file"]
        expected_commit = rule["expected_commit"]
        round_name = rule["round"]

        expected_file_changed = expected_file in files
        expected_commit_found = expected_commit in commits
        added = non_empty_added_lines(base_ref, expected_file)

        add_check("Round", True, round_name)

        add_check(
            "Expected file changed",
            expected_file_changed,
            f"`{expected_file}` should be changed in this PR.",
        )

        add_check(
            "Expected commit message present",
            expected_commit_found,
            f"Expected commit subject: `{expected_commit}`.",
        )

        add_check(
            "Work was added",
            bool(added),
            "The expected file should include at least one added non-empty line.",
        )

        if expected_file_changed:
            specific_passed, specific_detail = round_specific_check(
                rule["specific_check"], added
            )
            add_check(
                "Round-specific content check",
                specific_passed,
                specific_detail,
            )

        extra_files = [file_name for file_name in files if file_name != expected_file]
        if extra_files:
            add_warning(
                "This PR changes extra files: "
                + ", ".join(f"`{file_name}`" for file_name in extra_files)
            )

    feedback_required = (
        FEEDBACK_LABEL in labels
        or FEEDBACK_TITLE_MARKER in pr_title.lower()
        or "feedback practice" in pr_title.lower()
    )

    if feedback_required:
        add_check(
            "Round 4 feedback commit present",
            FEEDBACK_COMMIT in commits,
            f"When feedback practice is requested, include commit subject: `{FEEDBACK_COMMIT}`.",
        )

        add_check(
            "Round 4 has more than one commit",
            len(commits) >= 2,
            "Push a follow-up commit to the same branch so the existing PR updates automatically.",
        )
    else:
        checks.append(
            (
                "Round 4 feedback practice",
                True,
                f"Not requested. Add label `{FEEDBACK_LABEL}` or put `{FEEDBACK_TITLE_MARKER}` in the PR title to require it.",
            )
        )

    sensitive_findings = scan_changed_files(files)
    add_check(
        "No obvious private or credential-like content",
        not sensitive_findings,
        (
            "No obvious private content patterns found."
            if not sensitive_findings
            else "; ".join(sensitive_findings)
        ),
    )

    all_passed = all(passed for _, passed, _ in checks)
    status = "Complete" if all_passed else "Incomplete"

    summary_lines = [
        f"# Practice round grading: {status}",
        "",
        f"Branch: `{head_ref}`",
        f"Base: `{base_ref_name}`",
    ]

    if pr_url:
        summary_lines.append(f"Pull request: {pr_url}")

    summary_lines.extend(
        [
            "",
            "| Check | Result | Details |",
            "| --- | --- | --- |",
        ]
    )

    for name, passed, detail in checks:
        result = "Complete" if passed else "Incomplete"
        summary_lines.append(
            f"| {markdown_escape(name)} | {result} | {markdown_escape(detail)} |"
        )

    if warnings:
        summary_lines.extend(["", "## Warnings"])
        for warning in warnings:
            summary_lines.append(f"- {warning}")

    write_summary(summary_lines)
    print(f"Practice round status: {status}")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
