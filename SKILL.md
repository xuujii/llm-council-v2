---
name: llm-council-v2
description: Convene or configure an LLM Council with the active Codex model and user-configured API models for independent answers, anonymous peer review, and synthesis. Use for LLM Council, 模型议会, or 多模型会审.
---

# LLM Council V2

Use the active Codex model as a council member and by default as chairman. Other seats come from the enabled models under each configured provider.

## Configuration

Open `Open-Model-Settings.cmd` to edit providers, Base URLs, protocols, local API credentials, model catalogues, and roundtable seats. The window supports OpenAI Chat Completions, Anthropic Messages, and Gemini GenerateContent. Fetch a catalogue or add a model ID manually. Fetched models join the council only after the user enables them. A loopback endpoint may omit its key.

Windows Credential Manager stores keys separately by provider, protocol, and endpoint. Leave the field blank to keep the saved key. Enter a new key and save to rotate it. Existing credentials and gateway settings are preserved on upgrade. `DEEPSEEK_API_KEY`, `ARK_API_KEY` and `ANTHROPIC_API_KEY` are fallbacks only for the corresponding official endpoints. Keep keys out of chat.

If the user asks only to open settings, launch the Windows launcher or `scripts/configure.py`. If credentials are missing during a run, identify the provider and let the user enter the key locally.

## Run a council

1. Prepare a self-contained question using material authorized for external calls. The question, drafts and relevant reviews go to the selected providers. Ask before including private files or earlier chat content outside the requested scope.
2. Write an independent Codex draft before reading any external outputs. Save the question and draft in distinct UTF-8 files in a disposable local directory. Reserve a separate path for the session.
3. Run `prepare` below using Python 3.10+ and the absolute script path relative to this skill. Read the output `review_packet` without opening the raw session file. If it supplies candidates, rank them in Codex using `review_prompt` and save the ranking JSON to a UTF-8 file.
4. Run `finish` using the same session file. Omit `--codex-review-file` when no candidates were supplied. An external chair makes one extra API request.
5. Synthesize in Codex when `final` is empty. Otherwise, use `final.answer` as the basis. Interpret drafts and reviews with the report’s `models` mapping. Surface meaningful disagreement, uncertainty and failed stages. If only Codex succeeded, identify that result as single-model.
6. Save the final user-facing synthesis to a disposable UTF-8 answer file. Run `publish` on the report from `finish` and that answer. Include the returned absolute `review_page` as a clickable **查看本场复盘** link in the chat, then clean up disposable inputs, report and session. Keep the published HTML archive. For a request to open past discussions, run `scripts/replay.py` or open **讨论记录** in model settings.

```text
python -B -X utf8 <skill-dir>/scripts/council.py prepare --question-file <question> --codex-draft-file <draft> --session-file <session>
python -B -X utf8 <skill-dir>/scripts/council.py finish --session-file <session> --codex-review-file <review> --report-file <report>
python -B -X utf8 <skill-dir>/scripts/council.py publish --report-file <report> --answer-file <answer>
```

A complete council makes one draft and one review call per external seat, plus one call for an external chair. Rankings reflect model judgments. No automatic retries.
