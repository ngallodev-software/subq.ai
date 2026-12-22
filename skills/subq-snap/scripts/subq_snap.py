#!/usr/bin/env python3
"""Small standard-library client for SubQ Snap decisions."""

import argparse
import json
import os
import sys
import time
from email.utils import parsedate_to_datetime
from math import isclose, isfinite
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.subq.ai/v1"
DEFAULT_MODEL = "subq-snap-latest"
MAX_RETRIES = 2
MAX_CHOICE_OPTIONS = 2_500
MAX_STATE_BYTES = 64 * 1024
MAX_QUESTIONS_BYTES = 48 * 1024
MAX_REQUEST_BYTES = 64 * 1024


def _validate_question(name, question):
    if not isinstance(name, str) or not name or len(name) > 100:
        raise ValueError("question names must be 1–100 characters")
    if (
        not isinstance(question, dict)
        or not isinstance(question.get("instructions"), str)
        or not question["instructions"].strip()
    ):
        raise ValueError(f"{name}: question needs instructions")
    kind = question.get("type")
    criteria = question.get("criteria")
    if kind == "noul":
        if criteria is not None and not isinstance(criteria, dict):
            raise ValueError(f"{name}: noul criteria must be an object")
        if criteria and (
            not set(criteria) <= {"true", "false"}
            or not all(isinstance(v, str) for v in criteria.values())
        ):
            raise ValueError(f"{name}: noul criteria may contain true/false descriptions")
    elif kind == "choice":
        if not isinstance(criteria, dict) or not 2 <= len(criteria) <= MAX_CHOICE_OPTIONS:
            raise ValueError(f"{name}: choice criteria needs 2–{MAX_CHOICE_OPTIONS:,} named options")
        if not all(
            isinstance(k, str) and k and (v is None or isinstance(v, str))
            for k, v in criteria.items()
        ):
            raise ValueError(f"{name}: choice option names must be non-empty and descriptions text or null")
    elif kind == "score":
        if not isinstance(criteria, list) or not 2 <= len(criteria) <= 10:
            raise ValueError(f"{name}: score criteria needs 2–10 ordered levels")
        if not all(isinstance(level, str) and level.strip() for level in criteria):
            raise ValueError(f"{name}: score levels must be non-empty strings")
    else:
        raise ValueError(f"{name}: type must be noul, choice, or score")


def _validate(state, questions):
    if not isinstance(state, (str, dict, list)):
        raise ValueError("state must be text, an object, or an array")
    if not isinstance(questions, dict) or not 1 <= len(questions) <= 256:
        raise ValueError("questions must contain 1–256 named questions")
    for name, question in questions.items():
        _validate_question(name, question)


def _probability(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1


def _distribution(values, keys):
    return (
        isinstance(values, dict)
        and values.keys() == keys
        and all(_probability(value) for value in values.values())
        and isclose(
            sum(values.values()),
            1,
            abs_tol=max(0.001, 0.005 * len(keys) + 1e-9),
        )
    )


def _json_bytes(value):
    return len(json.dumps(value, allow_nan=False).encode())


def _validate_payload_sizes(state, questions, model):
    try:
        state_bytes = _json_bytes(state)
        questions_bytes = _json_bytes(questions)
        request_bytes = _json_bytes({
            "model": model,
            "state": state,
            "questions": questions,
        })
    except (TypeError, ValueError, RecursionError) as error:
        raise ValueError("state and questions must contain JSON-compatible values") from error
    if state_bytes > MAX_STATE_BYTES:
        raise ValueError(f"state exceeds {MAX_STATE_BYTES} bytes; project the relevant evidence")
    if questions_bytes > MAX_QUESTIONS_BYTES:
        raise ValueError(f"questions exceed {MAX_QUESTIONS_BYTES} bytes; simplify the question criteria")
    if request_bytes > MAX_REQUEST_BYTES:
        raise ValueError(f"request exceeds {MAX_REQUEST_BYTES} bytes; project state and questions to fit")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _trace_json(label, value, api_key):
    body = json.dumps(value, indent=2)
    print(f"{label}:\n{body.replace(json.dumps(api_key)[1:-1], '[REDACTED]')}", file=sys.stderr)


def _retry_delay(retry_after, attempt):
    if retry_after:
        text = str(retry_after).strip()
        try:
            delay = float(text)
        except ValueError:
            try:
                delay = parsedate_to_datetime(text).timestamp() - time.time()
            except (ValueError, OverflowError, OSError):
                return 2**attempt
        if not isfinite(delay):
            return 2**attempt
        return min(max(delay, 0), 30)
    return 2**attempt


def _http(method, url, api_key, payload=None, timeout=60, *, trace=False):
    try:
        data = None if payload is None else json.dumps(payload, allow_nan=False).encode()
    except (TypeError, ValueError, RecursionError) as error:
        raise ValueError("state and questions must contain JSON-compatible values") from error
    headers = {"Authorization": f"Bearer {api_key}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(_NoRedirect())
    if trace:
        print(f"{method} {url} (authorization redacted)", file=sys.stderr)
        if payload is not None:
            _trace_json("Request JSON", payload, api_key)
    for attempt in range(MAX_RETRIES + 1):
        try:
            with opener.open(request, timeout=timeout) as response:
                result = json.loads(response.read())
        except urllib.error.HTTPError as error:
            with error:
                if trace:
                    try:
                        failure = json.loads(error.read())
                    except (ValueError, RecursionError):
                        print(f"HTTP {error.code} returned a non-JSON error body", file=sys.stderr)
                    else:
                        _trace_json(f"Response JSON (HTTP {error.code})", failure, api_key)
            if (error.code == 429 or 500 <= error.code <= 599) and attempt < MAX_RETRIES:
                delay = _retry_delay(error.headers.get("Retry-After") if error.headers else None, attempt)
                if trace:
                    print(f"HTTP {error.code}, retrying in {delay:g}s", file=sys.stderr)
                time.sleep(delay)
                continue
            hint = {
                400: "request rejected",
                401: "check SUBQ_API_KEY",
                402: "check available credits",
                403: "check --list-models for Snap IDs allowed by this key",
                422: "check the model, state, and question criteria",
            }.get(error.code, "request failed")
            raise RuntimeError(f"SubQ HTTP {error.code}: {hint}") from None
        except urllib.error.URLError as error:
            if attempt < MAX_RETRIES:
                delay = _retry_delay(None, attempt)
                if trace:
                    print(
                        f"Connection failed ({type(error.reason).__name__}), retrying in {delay:g}s",
                        file=sys.stderr,
                    )
                time.sleep(delay)
                continue
            raise RuntimeError(f"SubQ connection failed ({type(error.reason).__name__})") from None
        except (ValueError, RecursionError):
            raise RuntimeError("SubQ returned an invalid JSON response") from None
        if trace:
            _trace_json("Response JSON", result, api_key)
        return result


def list_models(api_key=None, *, trace=False):
    key = api_key or os.environ.get("SUBQ_API_KEY")
    if not key:
        raise RuntimeError("Set SUBQ_API_KEY in the environment")
    result = _http("GET", f"{API}/models", key, trace=trace)
    models = result.get("data") if isinstance(result, dict) else None
    if not isinstance(models, list) or not all(
        isinstance(model, dict) and isinstance(model.get("id"), str) and model["id"]
        for model in models
    ):
        raise RuntimeError("SubQ response is missing a valid model list")
    return result


def decide(state, questions, model=DEFAULT_MODEL, api_key=None, timeout=60, *, trace=False):
    _validate(state, questions)
    if not isinstance(model, str) or not model.strip():
        raise ValueError("model must be a non-empty model ID")
    _validate_payload_sizes(state, questions, model)
    key = api_key or os.environ.get("SUBQ_API_KEY")
    if not key:
        raise RuntimeError("Set SUBQ_API_KEY in the environment")
    result = _http("POST", f"{API}/systemone", key, {
        "model": model,
        "state": state,
        "questions": questions,
    }, timeout, trace=trace)
    answers = result.get("answers") if isinstance(result, dict) else None
    if not isinstance(answers, dict):
        raise RuntimeError("SubQ response is missing the answers object")
    if answers.keys() != questions.keys():
        raise RuntimeError("SubQ answer names do not match the request")
    for name, question in questions.items():
        answer = answers[name]
        kind = question["type"]
        if not isinstance(answer, dict) or answer.get("type") != kind:
            raise RuntimeError(f"SubQ response is missing a valid {name} answer")
        value = answer.get(kind)
        if kind == "noul":
            valid = _probability(value)
        elif kind == "choice":
            options = question["criteria"]
            valid = (
                isinstance(value, str)
                and value in options
                and _distribution(answer.get("probabilities"), options.keys())
                and _probability(answer.get("confidence"))
            )
        else:
            levels = question["criteria"]
            legend = {str(index): label for index, label in enumerate(levels)}
            valid = (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and 0 <= value <= len(levels) - 1
                and answer.get("legend") == legend
                and _distribution(answer.get("probabilities"), legend.keys())
                and _probability(answer.get("confidence"))
            )
        if not valid:
            raise RuntimeError(f"SubQ returned an invalid {kind} answer for {name}")
    return result


def ask_noul(
    state, instructions, *, name="decision", true_criteria=None,
    false_criteria=None, model=DEFAULT_MODEL, api_key=None, timeout=60,
):
    criteria = {k: v for k, v in (("true", true_criteria), ("false", false_criteria)) if v is not None}
    question = {"type": "noul", "instructions": instructions}
    if criteria:
        question["criteria"] = criteria
    return decide(state, {name: question}, model, api_key, timeout)


def ask_choice(
    state, instructions, criteria, *, name="decision", model=DEFAULT_MODEL, api_key=None, timeout=60,
):
    question = {"type": "choice", "instructions": instructions, "criteria": criteria}
    return decide(state, {name: question}, model, api_key, timeout)


def ask_score(
    state, instructions, criteria, *, name="decision", model=DEFAULT_MODEL, api_key=None, timeout=60,
):
    question = {"type": "score", "instructions": instructions, "criteria": criteria}
    return decide(state, {name: question}, model, api_key, timeout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, help="JSON template containing model and questions")
    state = parser.add_mutually_exclusive_group()
    state.add_argument("--state", help="Text state to evaluate")
    state.add_argument("--state-file", type=Path, help="UTF-8 text file containing the state")
    state.add_argument("--state-json-file", type=Path, help="UTF-8 JSON file containing string, object, or array state")
    parser.add_argument("--model", help=f"Override template model (default: {DEFAULT_MODEL})")
    parser.add_argument("--timeout", type=float, default=60, metavar="SECONDS",
                        help="HTTP timeout in seconds (default: 60)")
    parser.add_argument("--list-models", action="store_true", help="Print model IDs allowed by SUBQ_API_KEY")
    parser.add_argument("--json", action="store_true", help="Write one API response object to stdout")
    parser.add_argument("--trace", action="store_true", help="Trace payloads to stderr (may contain sensitive data)")
    args = parser.parse_args()
    try:
        if args.list_models:
            result = list_models(trace=args.trace)
        else:
            if not args.template or all(
                value is None for value in (args.state, args.state_file, args.state_json_file)
            ):
                parser.error("--template and one of --state, --state-file, or --state-json-file are required")
            template = json.loads(args.template.read_text(encoding="utf-8"))
            if not isinstance(template, dict) or not isinstance(template.get("questions"), dict):
                raise ValueError("template must contain a questions object")
            if args.state is not None:
                value = args.state
            elif args.state_file is not None:
                value = args.state_file.read_text(encoding="utf-8")
            else:
                value = json.loads(args.state_json_file.read_text(encoding="utf-8"))
            model = args.model if args.model is not None else template.get("model", DEFAULT_MODEL)
            result = decide(
                value,
                template["questions"],
                model,
                timeout=args.timeout,
                trace=args.trace,
            )
        if args.json:
            print(json.dumps(result))
        elif args.list_models:
            for model in result["data"]:
                print(model["id"])
        else:
            print("Model answers:")
            for name, answer in result["answers"].items():
                confidence = answer.get("confidence")
                suffix = f" (confidence {confidence:.2f})" if _probability(confidence) else ""
                print(f"{name}: {answer[answer['type']]}{suffix}")
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
