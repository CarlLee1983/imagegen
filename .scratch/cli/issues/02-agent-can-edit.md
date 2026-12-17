# 02: Agent can Edit with Reference images

**What to build:** The same imagegen command Edits when one or more Reference images are present. The Agent can still choose the Model and output format, and still receives one output file and the same success JSON. A 17th Reference image fails before any paid request.

**Blocked by:** 01 Agent can Generate with imagegen

**Status:** ready-for-agent

- [x] One or more Reference images select Edit; no Reference image still selects Generate
- [x] Edit writes one output file in the chosen format and prints the same success JSON shape as Generate
- [x] Edit accepts the same Model list and the same formats as Generate: png, jpeg, webp, gif, and svg
- [x] The fake Provider Edit request carries the chosen Model, the output format, and the Reference images
- [x] Up to 16 Reference images are accepted
- [x] A 17th Reference image fails before any Provider request
- [x] A missing Reference image file fails before any Provider request
- [x] Unknown Model, unknown format, extension mismatch, and transparent jpeg or gif still fail before any Provider request
- [x] Transparent background, overwrite refusal, and force overwrite still apply to Edit
- [x] Automated checks use a fake HTTP server and do not call the live API

## Comments

- 2026-12-17: Edit follows the same Model and format choices as Generate.
- 2026-12-17: Implemented. `--ref` selects Edit and posts multipart to `/v1/images/edits`. Covered by `tests/test_edit.py` inside the 142-test suite, OK.
