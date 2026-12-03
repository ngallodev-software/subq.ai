---
name: subq-snap
description: Use SubQ Snap for API-backed yes/no, classification, routing, or rating decisions that should return typed answers with probabilities.
---

# SubQ Snap

Use Snap for structured judgments about supplied state and optional images. Use SubQ Savant for generated text.

## API

- Send `POST https://api.subq.ai/v1/systemone` with JSON and `Authorization: Bearer $SUBQ_API_KEY`.
- Use `subq-snap-1.3` as the versioned model ID. The `subq-snap-latest` alias follows the newest release.
- Check `GET https://api.subq.ai/v1/models` when the key's model access is unknown. Use an ID listed for that key; if a model request returns `403`, check the list and retry only with an allowed Snap ID, or report that the key has no Snap access.
- Send `model`, `state` (a string, object, or array), and `questions` (an object with 1–256 named questions). Each question specifies `type` and `instructions`.

## Use the bundled client

Use `scripts/subq_snap.py` instead of constructing HTTP requests by hand. It reads `SUBQ_API_KEY` from the environment, validates question structures, prints the request and response with credentials omitted, and reports the model answers.

For CLI use, select the matching JSON template and provide the state as text or a UTF-8 file. For example, from the Bob Vance support-ticket sample:

```sh
python3 "$HOME/.agents/skills/subq-snap/scripts/subq_snap.py" \
  --template "$HOME/.agents/skills/subq-snap/templates/choice.json" \
  --state-file "$HOME/.agents/skills/subq-snap/examples/bob-vance-ticket.txt"
```

Use `templates/noul.json`, `templates/choice.json`, or `templates/score.json` for each question type. `--state-json-file` accepts structured object/array state, and `--list-models` prints model IDs available to the current key. The module exposes `ask_noul(state, instructions, true_criteria=..., false_criteria=...)`, `ask_choice(state, instructions, criteria)`, and `ask_score(state, instructions, criteria)`; use `decide(state, questions)` when one request needs multiple named questions.

Choose a question type based on the output the application needs:

- For `noul`, optionally describe both outcomes in `criteria.true` and `criteria.false`. The result is the probability of yes from 0 to 1.
- For `choice`, send a `criteria` object with 2–10,000 named options. The result includes the selected option, probabilities, and confidence.
- For `score`, send a `criteria` array with 2–10 ordered levels. The probability-weighted result can fall between levels and comes with a legend, probabilities, and confidence.

## Example: one request with each question type

This official SubQ example uses one patient message as shared `state`, then asks for escalation (`noul`), queue (`choice`), and response time (`score`). Each question supplies its own `instructions` and `criteria`; there is no `answers` field in the request. The question names become keys in the response's `answers` object.

```json
{
  "model": "subq-snap-1.3",
  "state": "Patient with asthma reports a sore throat, fever since yesterday, and shortness of breath walking to the kitchen this morning.",
  "questions": {
    "escalate": {
      "type": "noul",
      "instructions": "Should a nurse see this chat before the patient books anything?",
      "criteria": {
        "true": "Breathing trouble, chest pain, or a flare of a known condition",
        "false": "Stable symptoms the patient can book for themselves"
      }
    },
    "queue": {
      "type": "choice",
      "instructions": "Which team should own this chat?",
      "criteria": {
        "nurse_line": "Needs a nurse to assess symptoms today",
        "primary_care": "Book with the patient's own doctor",
        "pharmacy": "Refill or medication question only",
        "front_desk": null
      }
    },
    "acuity": {
      "type": "score",
      "instructions": "How soon should someone respond?",
      "criteria": ["Within a week", "Within a day", "Within an hour"]
    }
  }
}
```

The documentation's example response contains `answers.escalate.noul: 0.92`, `answers.queue.choice: "nurse_line"`, and `answers.acuity.score: 1.86` (with the score legend, probabilities, and confidence alongside it). Treat these as example outputs, not fixed answers; the model can vary between requests. See [the full response example](https://docs.subq.ai/endpoints/decisions-api/#response).

When using Snap, print the request JSON before sending it and the response JSON after receiving it. Then print a concise `Decision:` line stating the action or result chosen and the answer fields used. Do not print authorization headers, `SUBQ_API_KEY`, or private chain-of-thought.

Ask one narrow judgment per question. Group related questions about the same state in one request, send only relevant state, and provide clear criteria for each answer. Keep deterministic rules in application code. Set confidence thresholds from labeled data and send uncertain or high-impact cases for human review.

The question answer is returned under its name in `answers`; read the field matching the selected type (`noul`, `choice`, or `score`) and its confidence/probabilities where provided. Do not treat probabilities as calibrated without validation on the application's data.

Use `SUBQ_API_KEY` from the environment. Never put credentials in prompts, source, logs, or committed configuration. Retry `429` and `5xx` with backoff. Correct `400` and `422` requests before retrying; a `403` means the key cannot use the requested model.

For this example and its request guidance, see [Make a decision](https://docs.subq.ai/using-the-api/make-a-decision/). For request limits, image input, full response shape, and current model availability, consult [Decisions API](https://docs.subq.ai/endpoints/decisions-api/) and [Models](https://docs.subq.ai/using-the-api/models/).
