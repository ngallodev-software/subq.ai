---
name: subq-snap
description: Use SubQ Snap for API-backed yes/no, classification, routing, or rating decisions that should return typed answers with probabilities.
---

# SubQ Snap

Use this skill when a coding task needs a structured judgment over supplied text or images. Snap answers decisions; it is not the text-generation model.

## API

- Base endpoint: `POST https://api.subq.ai/v1/systemone`
- Model: `subq-snap-1.2` (versioned ID)
- Authentication: `Authorization: Bearer $SUBQ_API_KEY`
- Request fields include `model`, `state`, and named `questions`.

Choose a question type based on the output the application needs:

- `noul`: yes/no gate with the probability of yes.
- `choice`: one of 2–255 named options, with probabilities and confidence.
- `score`: rating over 2–10 ordered levels, with probabilities and confidence.

Ask one narrow judgment per question. Group related questions about the same state in one request, send only relevant state, and provide clear criteria for each answer. Keep deterministic rules in application code. Set confidence thresholds from labeled data and send uncertain or high-impact cases for human review.

The question answer is returned under its name in `answers`; read the field matching the selected type (`noul`, `choice`, or `score`) and its confidence/probabilities where provided. Do not treat probabilities as calibrated without validation on the application's data.

Use `SUBQ_API_KEY` from the environment. Never put credentials in prompts, source, logs, or committed configuration. Retry `429` and `5xx` with backoff. Correct `400` and `422` requests before retrying.

For request limits, image input, full response shape, and current model availability, consult [Make a decision](https://docs.subq.ai/using-the-api/make-a-decision/), [Decisions API](https://docs.subq.ai/endpoints/decisions-api/), and [Models](https://docs.subq.ai/using-the-api/models/).
