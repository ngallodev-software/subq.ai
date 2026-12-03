#!/usr/bin/env python3
"""Small standard-library client for SubQ Snap decisions."""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.subq.ai/v1"
DEFAULT_MODEL = "subq-snap-latest"
MAX_RETRIES = 2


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
        if not isinstance(criteria, dict) or not 2 <= len(criteria) <= 10_000:
            raise ValueError(f"{name}: choice criteria needs 2–10,000 named options")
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
    try:
        json.dumps({"state": state, "questions": questions}, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise ValueError("state and questions must contain JSON-compatible values") from error


def _probability(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1


def _print_json(label, value):
    print(f"{label}:")
    print(json.dumps(value, indent=2, ensure_ascii=False))


def _http(method, url, api_key, payload=None, timeout=60):
    data = None if payload is None else json.dumps(payload, allow_nan=False).encode()
    headers = {"Authorization": f"Bearer {api_key}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    print(f"{method} {url} (authorization redacted)")
    if payload is not None:
        _print_json("Request JSON", payload)
    for attempt in range(MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                result = json.loads(response.read())
        except urllib.error.HTTPError as error:
            try:
                result = json.loads(error.read())
            except json.JSONDecodeError:
                result = {"error": error.reason}
            if (error.code == 429 or error.code >= 500) and attempt < MAX_RETRIES:
                delay = min(2**attempt, 8)
                try:
                    delay = min(max(float(error.headers.get("Retry-After", delay)), 0), 30)
                except (TypeError, ValueError):
                    pass
                print(f"HTTP {error.code}; retrying in {delay:g}s", file=sys.stderr)
                time.sleep(delay)
                continue
            _print_json(f"Response JSON (HTTP {error.code})", result)
            detail = result.get("detail", {}) if isinstance(result, dict) else {}
            message = detail.get("message", str(result))
            if error.code == 403:
                message += "; check GET /v1/models for IDs allowed by this key"
            raise RuntimeError(f"{error.code} {detail.get('error_type', 'http_error')}: {message}") from None
        except urllib.error.URLError as error:
            raise RuntimeError(f"SubQ request failed: {error.reason}") from None
        _print_json("Response JSON", result)
        return result


def list_models(api_key=None):
    key = api_key or os.environ.get("SUBQ_API_KEY")
    if not key:
        raise RuntimeError("Set SUBQ_API_KEY in the environment")
    return _http("GET", f"{API}/models", key)


def decide(state, questions, model=DEFAULT_MODEL, api_key=None, timeout=60):
    _validate(state, questions)
    if not isinstance(model, str) or not model.strip():
        raise ValueError("model must be a non-empty model ID")
    key = api_key or os.environ.get("SUBQ_API_KEY")
    if not key:
        raise RuntimeError("Set SUBQ_API_KEY in the environment")
    result = _http("POST", f"{API}/systemone", key, {
        "model": model,
        "state": state,
        "questions": questions,
    }, timeout)
    answers = result.get("answers") if isinstance(result, dict) else None
    if not isinstance(answers, dict):
        raise RuntimeError("SubQ response is missing the answers object")
    for name, question in questions.items():
        answer = answers.get(name)
        if not isinstance(answer, dict) or answer.get("type") != question["type"]:
            raise RuntimeError(f"SubQ response is missing a valid {name} answer")
        kind = question["type"]
        value = answer.get(kind)
        if kind == "choice":
            probabilities = answer.get("probabilities")
            if (
                value not in question["criteria"]
                or not isinstance(probabilities, dict)
                or set(probabilities) != set(question["criteria"])
                or not all(_probability(p) for p in probabilities.values())
                or not _probability(answer.get("confidence"))
            ):
                raise RuntimeError(f"SubQ returned an invalid choice answer for {name}")
        if kind == "noul" and not _probability(value):
            raise RuntimeError(f"SubQ returned an invalid noul answer for {name}")
        if kind == "score":
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not isinstance(answer.get("legend"), dict)
                or not isinstance(answer.get("probabilities"), dict)
                or not _probability(answer.get("confidence"))
            ):
                raise RuntimeError(f"SubQ returned an invalid score answer for {name}")
    print("Model answers:")
    for name, answer in answers.items():
        kind = answer.get("type")
        value = answer.get(kind)
        confidence = answer.get("confidence")
        suffix = f" (confidence {confidence:.2f})" if isinstance(confidence, (int, float)) else ""
        print(f"{name}: {value}{suffix}")
    return result


def ask_noul(
    state, instructions, *, name="decision", true_criteria=None,
    false_criteria=None, model=DEFAULT_MODEL, api_key=None,
):
    criteria = {k: v for k, v in (("true", true_criteria), ("false", false_criteria)) if v is not None}
    question = {"type": "noul", "instructions": instructions}
    if criteria:
        question["criteria"] = criteria
    return decide(state, {name: question}, model, api_key)


def ask_choice(
    state, instructions, criteria, *, name="decision", model=DEFAULT_MODEL, api_key=None,
):
    question = {"type": "choice", "instructions": instructions, "criteria": criteria}
    return decide(state, {name: question}, model, api_key)


def ask_score(
    state, instructions, criteria, *, name="decision", model=DEFAULT_MODEL, api_key=None,
):
    question = {"type": "score", "instructions": instructions, "criteria": criteria}
    return decide(state, {name: question}, model, api_key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, help="JSON template containing model and questions")
    state = parser.add_mutually_exclusive_group()
    state.add_argument("--state", help="Text state to evaluate")
    state.add_argument("--state-file", type=Path, help="UTF-8 text file containing the state")
    state.add_argument("--state-json-file", type=Path, help="UTF-8 JSON file containing object/array state")
    parser.add_argument("--model", help=f"Override template model (default: {DEFAULT_MODEL})")
    parser.add_argument("--list-models", action="store_true", help="Print model IDs allowed by SUBQ_API_KEY")
    args = parser.parse_args()
    try:
        if args.list_models:
            list_models()
            return 0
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
        decide(value, template["questions"], args.model or template.get("model", DEFAULT_MODEL))
        return 0
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
