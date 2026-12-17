# 04: Live OpenAI Generate smoke test

**What to build:** After the owner provides the API key, one manual live Generate proves the real OpenAI path writes the default PNG from the default Model and returns the success JSON. This check is not part of the automated suite.

**Blocked by:** 01 Agent can Generate with imagegen

**Status:** ready-for-human

- [ ] The owner has provided OPENAI_API_KEY in the environment
- [ ] One live Generate with the default Model and default format writes a PNG to the requested output path
- [ ] stdout is one success JSON line whose path, model, format, and sha256 match the written file
- [ ] The live call is recorded as a manual smoke check, not an automated test
- [ ] The API key does not appear in the smoke output

## Comments

- 2026-12-17: Smoke still uses the default PNG path. Other formats stay covered by automated fake-server checks unless the owner asks for more live calls.
- 2026-12-17: Not run. `OPENAI_API_KEY` is unset in this session. After the key is in the environment:

```bash
python3 /Users/carl/Dev/Carl/imagegen/imagegen.py --prompt "a small red cube on a white background" --output /tmp/imagegen-live-smoke.png
```

Expect exit 0, a PNG at that path, and one stdout JSON line whose `path`, `model`, `format`, and `sha256` match the file. The key must not appear in the output.
