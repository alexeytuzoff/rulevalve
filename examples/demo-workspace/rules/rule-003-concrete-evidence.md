---
id: rule-003-concrete-evidence
kind: rule
status: active
repo: tech-blog
language: en
register: technical_note
stage: author
title: Back claims with concrete evidence
priority: 5
tags: evidence, precision
updated_at: 2026-01-15
forbid_regex:
  - (?i)\b(blazingly|insanely|super) fast\b
---
Support every performance or quality claim with a measurable number, a version, or a file path.
Write "rebuild takes 42 ms for 500 files" instead of a vague adjective.
