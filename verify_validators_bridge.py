"""Replicate server/rust/src/evals/scoring.rs Graders::start for the validator rows.

Copies the same five embedded modules into a temp ``graders`` package and drives
``grade.py`` over stdin with ``-I -S -B``, comparing each reply with the expected score.
"""

from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent
SOURCES = {
    "sdk.py": "sdks/python/grad/validators.py",
    "_errors.py": "sdks/python/grad/_errors.py",
    "trainer.py": "server/trainer/grad_trainer/validators.py",
    "errors.py": "server/trainer/grad_trainer/errors.py",
    "grade.py": "server/trainer/grad_trainer/evals/grade.py",
}

# server/rust/src/evals/scoring.rs: graders_consume_the_reasoning_prefix_once
SHARED = [
    ('choice', 'Answer: B\n</think>\n\nAnswer: C', 'C', 1.0),
    ('choice', 'Answer: B\n</think>\n\nAnswer: C', 'B', 0.0),
    ('final_number', '42\n</think>\n', '42', 0.0),
    ('math_equivalence', '\\boxed{7}\n</think>\n4', '4', 1.0),
    ('choice', 'Answer: A ...</think> Answer: B', 'B', 0.0),
    ('choice', 'B. Note the </think> tag closes reasoning.', 'B', 1.0),
    ('choice', '<think>Answer: B', 'B', 0.0),
    ('math_equivalence', '\\boxed{4}. The tag </think> closes reasoning.', '4', 1.0),
    ('choice', 'Answer: B</think>C', 'work</think>C', 1.0),
    ('choice', 'Answer: C</think>B', 'work</think>C', 0.0),
    ('math_equivalence', '<think>work</think>\\boxed{4}. The tag </think> closes reasoning.', '4', 1.0),
]

INSTRUCTION = "Answer with the letter of the correct option, for example 'Answer: B'."

ISSUE_ROWS = {
    "337": [
        ("choice", "Answer: B\nActually, I misread it. Final answer: C", "B", 0.0),
        ("choice", "Answer: B\nActually, I misread it. Final answer: C", "C", 1.0),
        ("choice", INSTRUCTION + "\nAnswer: C", "B", 0.0),
        ("choice", INSTRUCTION + "\nAnswer: C", "C", 1.0),
        ("choice", "Final answer: C", "B", 0.0),
        ("choice", "Final answer: C", "C", 1.0),
    ],
    "338": [
        ("math_equivalence", "\\boxed{(1, 100)}", "(1,100)", 1.0),
        ("math_equivalence", "\\boxed{1100}", "(1,100)", 0.0),
        ("math_equivalence", "\\boxed{(1,100)}", "(1,100)", 1.0),
        ("math_equivalence", "1100", "1,100", 1.0),
    ],
}


def main() -> int:
    issue = sys.argv[1]
    rows = SHARED + ISSUE_ROWS[issue]
    python3 = shutil.which("python3") or sys.executable
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        graders = tmp / "graders"
        graders.mkdir()
        (graders / "__init__.py").write_text("")
        for name, source in SOURCES.items():
            shutil.copyfile(ROOT / source, graders / name)
        proc = subprocess.Popen(
            [python3, "-I", "-S", "-B", str(graders / "grade.py"), str(tmp), "--ready"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        ready = proc.stdout.readline().strip()
        if ready != "ready":
            print("bridge did not start:", repr(ready), proc.stderr.read())
            return 1
        failures = 0
        for name, output, ref, expected in rows:
            proc.stdin.write(json.dumps([name, output, ref]) + "\n")
            proc.stdin.flush()
            reply = proc.stdout.readline()
            try:
                got = json.loads(reply)
            except ValueError:
                got = None
            if got is None or abs(got - expected) > 0.0:
                failures += 1
                print("FAIL", issue, name, repr(output), repr(ref), "expected", expected, "got", repr(reply))
        proc.stdin.close()
        proc.wait(timeout=10)
        print(f"bridge {issue}: {len(rows) - failures}/{len(rows)} rows matched")
        return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
