# 01: Agent can Generate with imagegen

**What to build:** An Agent can run imagegen with a text prompt and an output path, choose a Model and an output format, receive one output file, and read one success JSON line. Failures stay local and visible: missing key, bad arguments, unknown Model or format, a path extension that does not match the format, an incompatible transparent request, and an existing output file without force all stop before a paid call.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [x] A Generate call with a prompt and an output path writes one output file and exits 0
- [x] stdout is exactly one JSON line with status, absolute path, model, format, sha256, and usage; usage is null when the Provider omits it
- [x] The default Model, format, size, and quality are used when those choices are omitted; the default format is png and the default Model is gpt-image-2.6-sunburst
- [x] The Agent can choose any Model on the spec's current OpenAI image Model list
- [x] The Agent can choose png, jpeg, webp, gif, or svg, and the written file uses that format
- [x] The fake Provider request carries the chosen Model and output format
- [x] An unknown Model, a retired Model, an unknown format, or an output extension that does not match the format fails before any Provider request
- [x] Transparent background is accepted with png, webp, or svg, and rejected with jpeg or gif before any Provider request
- [x] Model, size, quality, and transparent background can be set on the call
- [x] Prompt comes from exactly one of an inline argument or a prompt file; both or neither fails
- [x] A missing API key fails immediately and no key appears in stdout, stderr, or the output file
- [x] An existing output file fails unless force is set; force replaces that file
- [x] Invalid size, quality, or a missing prompt file fails before any Provider request
- [x] A Provider error, including a gif or svg access rejection, writes one stderr line and exits non-zero, with no success JSON
- [x] Automated checks use a fake HTTP server and do not call the live API
- [x] Generate goes through the Provider interface; the first version always uses OpenAI
- [x] Python older than 3.12 fails with a clear error
- [x] Help output lists the supported flags, formats, and Models

## Comments

- 2026-12-17: Spec changed so Model and output format are caller choices. Format may be png, jpeg, webp, gif, or svg. Model must be on the current OpenAI image Model list.
- 2026-12-17: Implemented. `python3 -m unittest discover -s tests` ran 144 tests, OK. Fake-server Generate wrote a PNG, exited 0, and printed one JSON line with absolute path, model `gpt-image-2.6-sunburst`, format `png`, and `usage: null`. Missing key and Python 3.11 each exited non-zero with one stderr line.
