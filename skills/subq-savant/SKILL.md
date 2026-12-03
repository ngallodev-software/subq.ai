---
name: subq-savant
description: Use SubQ Savant through the OpenAI-compatible API for text generation, coding-agent requests, or long-context text tasks.
---

# SubQ Savant

Use this skill for text generation and long-context work, including coding-agent harnesses configured for an OpenAI-compatible provider. Savant is currently documented as a preview model.

## API

- Use `https://api.subq.ai/v1` as the base URL and `SUBQ_API_KEY` as the bearer/API key.
- Use `subq-savant-1.4` as the versioned model ID. The `subq-savant-latest` alias follows the newest release.

Use the endpoint that matches the client.

- **Chat Completions** (`POST /chat/completions`). Send the full `messages` list each turn. Set effort with `reasoning_effort` and cap output with `max_tokens`. Read answer text from `choices[0].message.content`.
- **Responses** (`POST /responses`). Continue a turn by sending new `input` with `previous_response_id` and resending `instructions`. Set effort with `reasoning.effort` and cap output with `max_output_tokens`. Read the SDK's `output_text`, which extracts message text from the output items.

Savant always reasons before answering. The documented effort values are `low`, `high` (default), and `max`. Omit temperature or set it to `1`. Reasoning and visible text share the output-token allowance, so a low cap can leave the response without visible text.

For an agent harness with OpenAI-compatible provider settings, configure base URL `https://api.subq.ai/v1`, the secret from `SUBQ_API_KEY`, and the model ID. Do not store the key in a project config, prompt, source, or logs. A background agent server may need its own secret environment configuration; a shell export alone does not guarantee that server can read it.

When using Savant, print the request body before sending it and the response text or JSON after receiving it. Then print a concise `Decision:` line stating what action or result you chose from the response, or that no further action was taken. Do not print authorization headers, `SUBQ_API_KEY`, or private chain-of-thought.

For files, structured output, function calling, reasoning details, limits, and current model availability, consult [Generate text](https://docs.subq.ai/using-the-api/generate-text/), [coding-agent setup](https://docs.subq.ai/cookbook/coding-agents/), and [Models](https://docs.subq.ai/using-the-api/models/).
