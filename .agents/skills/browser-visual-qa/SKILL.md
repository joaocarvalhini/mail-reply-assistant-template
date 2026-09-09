---
name: browser-visual-qa
description: Validate Mail Reply Assistant visual work in a real browser across desktop and mobile viewports, interaction states and intermediate animations.
---

# Browser Visual QA

Validate the rendered website in a real browser. Automated build and unit tests are supporting evidence only; they do not prove visual quality.

## Required viewports

Test at least: 1920 px, 1440 px, 1024 px, 768 px, 390 px and 375 px wide. Include 320 px if the implementation changes narrow mobile layout.

At each viewport, inspect full-page scrolling, sticky sections, hover states, CTAs, navigation, resize behaviour, keyboard focus and mobile interaction behaviour. Test `prefers-reduced-motion` when motion exists.

Capture the Hero, transition states, workflow, major visual sections, final CTA, mobile Hero and mobile workflow. For animated or scroll-driven material, capture the start, several intermediate states and the end.

## Review criteria

Check margins, alignment, hierarchy, text legibility, contrast, overflow, clipping, overlap, focus visibility, responsive composition, loading/fallback states, continuity between sections and whether interactions remain understandable without pointer hover.

For Mail Reply Assistant specifically, verify that email, context, draft and human review are clear, and that no visual treatment suggests autonomous sending.

## Mandatory loop

`AUDIT → IMPLEMENT → BROWSER REVIEW → CRITIQUE → REFINE → BROWSER REVIEW`

Record material limitations of the environment, such as browser-only testing or absence of physical-device testing. Do not declare visual work complete merely because a build or automated test suite passes.
