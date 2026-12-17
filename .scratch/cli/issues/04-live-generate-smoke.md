# 04: Live OpenAI Generate smoke test

**What to build:** After the owner provides the API key, one manual live Generate proves the real OpenAI path writes the default PNG from the default Model and returns the success JSON. This check is not part of the automated suite.

**Blocked by:** 01 Agent can Generate with imagegen

**Status:** ready-for-human

- [x] The owner has provided OPENAI_API_KEY in the environment
- [x] One live Generate with the default Model and default format writes a PNG to the requested output path
- [x] stdout is one success JSON line whose path, model, format, and sha256 match the written file
- [x] The live call is recorded as a manual smoke check, not an automated test
- [x] The API key does not appear in the smoke output

## Comments

- 2026-12-17: Smoke still uses the default PNG path. Other formats stay covered by automated fake-server checks unless the owner asks for more live calls.
- 2026-12-17: Manual live Generate passed. Default Model `gpt-image-2.6-sunburst` wrote PNG `/tmp/imagegen-live-smoke.png` (1024x1024). stdout was one JSON line with matching path, model, format, and sha256 `35c7334488c40b41a09974a90597d29bd67efb86e86fa9ff7dbd27f9af93b1e7`. The API key did not appear in stdout or stderr. This was not added to the automated suite.
