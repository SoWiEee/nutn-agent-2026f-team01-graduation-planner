# Course workspace

Target: the course question view in frontend/src/App.vue (`/courses`); related: frontend/src/styles/app.css, responsive.css, tokens.css. DESIGN.md is the visual source of truth.
Mode: Operate. Audience: students exploring the indexed Computer Science syllabi. Existing RAG scope and factual evidence remain authoritative.

## Direction contract

THESIS: A working course notebook with visible input, useful course facts and source-backed answers. User explicitly requested less showcase and supplied light/dark visual references.

OWN-WORLD: Cream paper, dark ink and chalk blue in light mode; warm charcoal and a lighter chalk blue in dark mode. NUTN UI TC for interface text, self-hosted so it does not depend on installed fonts. No decorative hero image is needed for this task.

STORY: Read the course identity, ask a question, review the answer and sources, copy useful notes. Open technical evidence when needed. Incomplete navigation remains accessible in one clearly labeled disclosure.

FIRST VIEWPORT: The shared shell: page tabs in the top bar, the advisor chat on the left, the course and its question composer on the right. Answers follow the composer. Theme selection is always available in the top bar.

FORM: Code-led implementation of a task workspace rather than a marketing composition. The signature interaction is question-to-source-backed answer with optional evidence disclosure; motion only communicates loading and mobile navigation.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

Verification: desktop/mobile in both themes, successful and refused questions, RAG disclosure, theme persistence/system changes, navigation keyboard use. No new shipping raster assets. Typed review transport lacks required task_name; review and documentation use the main-session fallback.
