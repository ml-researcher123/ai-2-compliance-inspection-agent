---
version: alpha
name: Proofline
description: A document review desk pairing marked passages with policy notes.
colors:
  primary: "#244ccb"
  ink: "#18263b"
  paper: "#ffffff"
  desk: "#f3f5f9"
  muted: "#516379"
  danger: "#a32732"
typography:
  body:
    fontFamily: "Segoe UI, system-ui, sans-serif"
  document:
    fontFamily: "Georgia, serif"
  mono:
    fontFamily: "Consolas, monospace"
rounded:
  control: "8px"
  panel: "14px"
spacing:
  gap: "20px"
  page: "1200px"
components:
  workspace:
    backgroundColor: "{colors.desk}"
    textColor: "{colors.ink}"
  caption:
    textColor: "{colors.muted}"
    backgroundColor: "{colors.paper}"
  error:
    textColor: "{colors.danger}"
    backgroundColor: "{colors.paper}"
  button:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.paper}"
---

# Proofline

## Overview
A proofreader's desk for a compliance officer using AI-2. One English workspace;
there is no market-specific legal copy. The signature is a line of colored highlighter
ink connected to a margin note by its exact character range. Avoid dashboard statistics,
chat bubbles, and any visual suggestion that the model has approved the document.

## Colors
Light paper and slate ink, blue for actions and focus, severity-specific marks with text labels.
Use system outlines in forced colors. The CSS root in web/style.css owns all runtime tokens:
frontmatter keys map directly to CSS variables of the same name. Check parity in browser tests.

## Typography
Source material uses Georgia at reading size with preserved whitespace and system fallback
for non-Latin scripts. Controls use Segoe UI, while rule IDs and half-open ranges use Consolas.

## Layout
A broad document and narrower findings list share a header. Stack below 800px.
Independent reading panes keep related notes in reach. Retain natural page scrolling.

## Elevation & Depth
Thin borders separate paper from the desk. Only modal dialogs sit over a dimmed background.

## Shapes
Rounded rectangular actions and panels. Underlined text marks follow the glyphs.

## Components
Solid blue for the next step, outlines for secondary actions. Hover tints surfaces;
focus rings, pressed borders, persistent status text, and disabled states survive color loss.
Spinner only during requests, static with reduced motion. Titles accompany outline icons.
The input, rules and decision dialogs use the same dismiss controls and native modal focus.

## Do's and Don'ts
Keep source text verbatim. Never equate an empty result with compliance.
