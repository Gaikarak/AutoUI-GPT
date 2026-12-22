# Changelog

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0]

- Natural-language desktop agent: parses an instruction, finds elements on screen, acts.
- Added the missing `press` action, which the parser and prompt already emitted.
- Element search ranks exact, then shortest substring, then fuzzy matches; the retry loop is bounded (5 attempts); the model key and endpoint come from environment variables.
- CI runs lint and 19 tests with a fake `pyautogui`; recorded run in `docs/proof/test-run.txt`.
- Dependabot, CodeQL, security policy, contributing guide, templates and pre-commit added.
