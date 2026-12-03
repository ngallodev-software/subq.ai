---
name: subq-savant
description: Use SubQ Savant through the OpenAI-compatible API for text generation, coding-agent requests, or long-context text tasks.
---

# SubQ Savant

Use this skill for text generation and long-context work, including coding-agent harnesses configured for an OpenAI-compatible provider. Savant is currently documented as a preview model.

## API

- Base URL: `https://api.subq.ai/v1`
- Model: `subq-savant-1.4` (versioned ID; `subq-savant-latest` tracks the newest release)
- Authentication: `SUBQ_API_KEY` as the bearer/API key
- Supported text endpoints: Chat Completions and Responses

Use the endpoint that matches the client. Chat Completions sends the full `messages` list each turn and returns answer text in `choices[0].message.content`. Responses accepts `input`; for continuing work, pass `previous_response_id` and resend `instructions` each turn because instructions are not inherited. Read the SDK's `output_text`; do not assume `output[0]` is the answer because reasoning may appear first.

Savant reasons before answering. The documented effort values are `low`, `high` (default), and `max`; reasoning cannot be disabled. Reasoning uses the output-token allowance. Omit temperature or set it to `1`; other values are rejected. Keep reasoning and answer within the shared output cap.

For an agent harness with OpenAI-compatible provider settings, configure base URL `https://api.subq.ai/v1`, the secret from `SUBQ_API_KEY`, and the model ID. Do not store the key in a project config, prompt, source, or logs. A background agent server may need its own secret environment configuration; a shell export alone does not guarantee that server can read it.

For files, structured output, function calling, reasoning details, limits, and current model availability, consult [Generate text](https://docs.subq.ai/using-the-api/generate-text/), [coding-agent setup](https://docs.subq.ai/cookbook/coding-agents/), and [Models](https://docs.subq.ai/using-the-api/models/).
