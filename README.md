# SubQ model skills

Separate agent skills for the two SubQ API models:

- [SubQ Snap](skills/subq-snap/SKILL.md) for typed decisions.
- [SubQ Savant](skills/subq-savant/SKILL.md) for text generation and long-context work.

Both use `SUBQ_API_KEY`. Keep credentials in the environment; never add keys to this repository.

The model IDs and API guidance follow the [SubQ Quickstart](https://docs.subq.ai/) and linked API documentation.

Run the Snap smoke check without API credentials or network access:

```sh
python3 -B skills/subq-snap/tests/smoke.py
```
