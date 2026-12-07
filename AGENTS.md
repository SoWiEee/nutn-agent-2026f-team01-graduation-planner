# Project agent guidance

## Verification

For changes to study tasks or planning, build the frontend
(`cd frontend; vp run build`) and run the browser check from the repo root:
`uv run --locked python scripts/verify_student_browser.py`. It should print two
`PASS` lines.

## ui-sdk

Before using ui-sdk, follow the `ui-sdk` skill if it is installed (including
the upstream `ui-sdk-write-code` skill), and read
`frontend/node_modules/@ui-sdk/vue/docs/llms.txt`.

When building a new component, also search
`frontend/node_modules/@ui-sdk/vue/docs/core.md` by heading for the relevant
guidance, and read `frontend/node_modules/@ui-sdk/vue/docs/rendering.md`.

Install project skills at project scope, not globally.

ui-sdk is unstyled. Preserve the existing palette, typography and rounded
`--radius-sm` / `--radius-md` tokens when composing its parts.

避免不必要的次要標籤或說明。讓版面設計來說話。
