---
name: subq-snap
description: "Use when the user requests SubQ Snap or the SubQ Decisions API (/v1/systemone), or when a workflow explicitly uses Snap for a typed judgment over supplied text, structured state, or images. Covers yes/no gates (noul), named classification or routing (choice), and ordered ratings (score), with probabilities."
---

# SubQ Snap

Use Snap for structured judgments over supplied state. Use SubQ Savant for generated text.

## Run a decision

Use Python 3 and set `SUBQ_API_KEY` in the environment. From the repository root, run the mixed template against the bundled synthetic support ticket:

```sh
python3 skills/subq-snap/scripts/subq_snap.py \
  --template skills/subq-snap/templates/mixed.json \
  --state-file skills/subq-snap/examples/bob-vance-ticket.txt \
  --json
```

For an installed skill, resolve `scripts/`, `templates/`, and `examples/` relative to this skill's directory. Edit a copy of the template to match the user's task. Use `--state` for inline text, `--state-file` for UTF-8 text, or `--state-json-file` for a JSON string, object, or array.

The client enforces conservative local ceilings before calling the API: 64 KiB for `state`, 48 KiB for `questions`, and 64 KiB for the complete text request. Project only the relevant evidence rather than sending whole documents. Probability distributions are validated with a rounding-aware tolerance (0.005 per option) so API two-decimal rounding is not mistaken for a malformed answer.

Both the client and templates default to `subq-snap-latest`, a moving alias. Use `--model subq-snap-1.3` when you need that exact version and the key has access. Use `--list-models` to check key access, including after a 403. Cross-check listed IDs against the current Models documentation before retrying, since a listed ID can be retired. If no current Snap ID is available, report the access issue. [Models](https://docs.subq.ai/using-the-api/models/)

The Python module exposes `ask_noul(state, instructions, true_criteria=..., false_criteria=...)`, `ask_choice(state, instructions, criteria)`, `ask_score(state, instructions, criteria)`, and `decide(state, questions)`. They return the API response and are quiet by default. Convenience helpers accept `timeout` (default 60 seconds). The client retries HTTP 429/5xx and transient connection failures up to `MAX_RETRIES` and honors `Retry-After`, including fractional seconds; permanent 4xx responses are not retried.

## Choose the question type

- **Noul** returns the probability of yes from 0 to 1. Describe the positive and negative cases with optional `criteria.true` and `criteria.false`. [Template](templates/noul.json)
- **Choice** selects one of 2–2,500 named options in `criteria` on current models, with option probabilities and confidence. Option descriptions can be text or null. [Template](templates/choice.json)
- **Score** uses 2–10 ordered descriptions in `criteria`. It returns a numeric score on the zero-based scale, which can fall between levels, plus a legend, probabilities, and confidence. [Template](templates/score.json)

Ask one narrow question per decision. Batch related questions over the same state to avoid resending it. Question names become keys under `answers`. Read the field matching the type. Keep deterministic rules in application code, choose decision thresholds from labeled data, and send uncertain or high-impact cases for human review.

The default CLI output is a short answer summary. Use `--json` for one response object on stdout. Use `--trace` only when payload inspection is needed. It writes request and response bodies to stderr, which may expose sensitive state or answers. Send only the state needed for the decision. When acting on the result, give the user a concise `Decision:` line explaining the action and which answer fields informed it. [Data retention](https://docs.subq.ai/using-the-api/data-retention/)

## Direct API for images

The bundled client handles text and structured state. For images, send `POST https://api.subq.ai/v1/systemone` with JSON and the bearer key from `SUBQ_API_KEY`. Provide `model`, `state`, and `questions` as in the templates, then add `images` as an array of objects with `mediaType` and `base64`. Use raw base64 and a PNG, JPEG, or WebP media type. The API supports up to 16 images, 4 MiB per image, 8 MiB decoded total, and 13 MiB for the request body. Keep credentials out of payloads and logs.

Send 1–256 named questions with names up to 100 characters. Keep text and images within the model context limit. Back off on 429 and 5xx, and correct 400 and 422 requests before retrying. [Decisions API](https://docs.subq.ai/endpoints/decisions-api/)
