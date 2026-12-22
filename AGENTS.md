# Project agent guidance

## Verification

After changes, build the frontend (`cd frontend; vp run build`) and run the
browser check from the repo root:
`uv run --locked python scripts/verify_student_browser.py`. It should print four
`PASS` lines.

## ui-sdk

Before using ui-sdk, follow the `ui-sdk` skill if it is installed, and read
`frontend/node_modules/@ui-sdk/vue/docs/llms.txt`. To build a new component,
also search `frontend/node_modules/@ui-sdk/vue/docs/core.md` by heading, and
read `rendering.md` next to it.
