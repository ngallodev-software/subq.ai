"""Run offline with python3 -B skills/subq-snap/tests/smoke.py."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("subq_snap", ROOT / "scripts/subq_snap.py")
snap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(snap)
KEY = "synthetic-test-key"


def response(value):
    return io.BytesIO(json.dumps(value).encode())


def test_answer(question):
    kind = question["type"]
    if kind == "noul":
        return {"type": kind, "noul": 0.75}
    if kind == "choice":
        keys = list(question["criteria"])
        return {
            "type": kind, "choice": keys[0], "confidence": 1,
            "probabilities": dict.fromkeys(keys[1:], 0) | {keys[0]: 1},
        }
    legend = {str(i): label for i, label in enumerate(question["criteria"])}
    return {
        "type": kind, "score": 0.5, "confidence": 0.5, "legend": legend,
        "probabilities": dict.fromkeys(legend, 0) | {"0": 0.5, "1": 0.5},
    }


def main():
    mixed_path = ROOT / "templates" / "mixed.json"
    mixed = json.loads(mixed_path.read_text())["questions"]
    state_path = ROOT / "examples" / "bob-vance-ticket.txt"
    state = state_path.read_text()
    with patch.object(snap.urllib.request, "build_opener") as build:
        open_request = build.return_value.open
        for template_path in sorted((ROOT / "templates").glob("*.json")):
            template = json.loads(template_path.read_text())
            assert template["model"] == snap.DEFAULT_MODEL
            questions = template["questions"]
            valid = {"answers": {name: test_answer(q) for name, q in questions.items()}}
            open_request.return_value = response(valid)
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                assert snap.decide(state, questions, api_key=KEY) == valid
            assert not stdout.getvalue() and not stderr.getvalue()
            assert json.loads(open_request.call_args.args[0].data)["questions"] == questions

        valid = {"answers": {name: test_answer(q) for name, q in mixed.items()}}
        argv = ["snap", "--template", str(mixed_path), "--state-file", str(state_path), "--json"]
        with patch.dict(os.environ, SUBQ_API_KEY=KEY), patch.object(snap.sys, "argv", argv):
            for trace in (False, True):
                open_request.return_value = response(valid)
                if trace:
                    argv.append("--trace")
                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    assert snap.main() == 0
                assert json.loads(stdout.getvalue()) == valid
                assert bool(stderr.getvalue()) == trace
                assert KEY not in stderr.getvalue()

        for name, update in [
            ("urgency", {"score": 99}),
            ("urgency", {"probabilities": {"0": 0, "1": -1, "2": 2}}),
            ("urgency", {"legend": {}}),
            ("which_queue_should_this_ticket_go", {"choice": []}),
        ]:
            malformed = {**valid["answers"], name: {**valid["answers"][name], **update}}
            open_request.return_value = response({"answers": malformed})
            try:
                snap.decide(state, mixed, api_key=KEY)
            except RuntimeError as error:
                assert name in str(error)
            else:
                raise AssertionError(f"accepted malformed {name} answer")

        open_request.return_value = response({"answers": {**valid["answers"], "extra": None}})
        try:
            snap.decide(state, mixed, api_key=KEY)
        except RuntimeError as error:
            assert "answer names" in str(error)
        else:
            raise AssertionError("accepted an unrequested answer")

        retry_at = "Thu, 01 Jan 1970 00:16:50 GMT"
        open_request.side_effect = [
            HTTPError(snap.API, 429, "rate limit", {"Retry-After": retry_at}, response({})),
            HTTPError(snap.API, 503, "unavailable", {}, response({"detail": "transient"})),
            response(valid),
        ]
        with patch.object(snap.time, "time", return_value=1000), patch.object(snap.time, "sleep") as sleep:
            assert snap.decide(state, mixed, api_key=KEY) == valid
        assert [call.args[0] for call in sleep.call_args_list] == [10, 2]

        open_request.side_effect = [
            HTTPError(snap.API, 422, "invalid", {}, response({"detail": KEY})),
        ]
        try:
            snap.decide(state, mixed, api_key=KEY)
        except RuntimeError as error:
            assert "422" in str(error) and KEY not in str(error)
        else:
            raise AssertionError("accepted HTTP 422")

        # Local payload ceilings reject oversized requests before any network call.
        calls_before = open_request.call_count
        for oversized_state, questions, message in [
            ("x" * (snap.MAX_STATE_BYTES + 1), mixed, "state exceeds"),
            (state, {"q": {"type": "noul", "instructions": "x" * (snap.MAX_QUESTIONS_BYTES + 1)}}, "questions exceed"),
            ("x" * (snap.MAX_STATE_BYTES - 1024), {"q": {"type": "noul", "instructions": "y" * 20_000}}, "request exceeds"),
        ]:
            try:
                snap.decide(oversized_state, questions, api_key=KEY)
            except ValueError as error:
                assert message in str(error), error
            else:
                raise AssertionError(f"accepted oversized payload: {message}")
        assert open_request.call_count == calls_before

        too_many_options = {f"option_{i}": None for i in range(snap.MAX_CHOICE_OPTIONS + 1)}
        try:
            snap.decide(state, {"q": {"type": "choice", "instructions": "pick", "criteria": too_many_options}}, api_key=KEY)
        except ValueError as error:
            assert "2–2,500" in str(error)
        else:
            raise AssertionError("accepted too many choice options")

        # Two-decimal rounded distributions are accepted within the rounding tolerance.
        assert snap._distribution(
            {"a": 0.56, "b": 0.23, "c": 0.2, "d": 0.0},
            {"a": None, "b": None, "c": None, "d": None}.keys(),
        )
        assert not snap._distribution(
            {"a": 0.56, "b": 0.23, "c": 0.2, "d": 0.0},
            {"a": None, "b": None, "c": None}.keys(),
        )

        # Fractional Retry-After is honored; non-finite values fall back to backoff;
        # transient connection failures retry.
        assert snap._retry_delay("nan", 2) == 4
        assert snap._retry_delay("inf", 2) == 4
        open_request.side_effect = [
            HTTPError(snap.API, 429, "rate limit", {"Retry-After": "1.5"}, response({})),
            response(valid),
        ]
        with patch.object(snap.time, "sleep") as sleep:
            assert snap.decide(state, mixed, api_key=KEY) == valid
        assert [call.args[0] for call in sleep.call_args_list] == [1.5]

        open_request.side_effect = [URLError("temporary"), response(valid)]
        with patch.object(snap.time, "sleep") as sleep:
            assert snap.decide(state, mixed, api_key=KEY) == valid
        assert [call.args[0] for call in sleep.call_args_list] == [1]

        with patch.object(snap, "decide", return_value=valid) as fake:
            snap.ask_noul(state, "question?", api_key=KEY, timeout=7)
        assert fake.call_args.args[4] == 7

    assert snap._NoRedirect().redirect_request(
        None, None, 302, "redirect", {}, "https://other.example"
    ) is None
    print("Snap offline smoke checks passed")


if __name__ == "__main__":
    main()
