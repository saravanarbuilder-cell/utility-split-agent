# Roadmap

Utility Split Agent is usable as a tested reference implementation today. The
next work is about making it easier to adopt, demo, and extend safely.

## Now

- Add a one-command local setup path with pinned developer dependencies. **Done:
  editable install and `utility-split` console script are defined in
  `pyproject.toml`.**
- Add a sample output file so visitors can inspect results without running code.
  **Done: `docs/sample-output.md` shows the example split output.**
- Add GitHub issue templates for bug reports, provider requests, and roadmap
  tasks. **Done: `.github/ISSUE_TEMPLATE/` now includes scoped templates for
  each workflow.**
- Document how to add a real provider fetcher without committing secrets or
  tenant data. **Done: `docs/adding-a-provider.md` covers registration,
  credential handling, offline tests, selector checks, and a safety checklist.**

## Next

- Add CSV output mode for importing split results into spreadsheets. **Done:
  `utility-split --amount ... --csv` emits spreadsheet-ready split rows.**
- Add validation for tenant config files with clearer error messages. **Done:
  unsupported top-level and method-specific per-unit keys are rejected with
  supported-key guidance.**
- Add a dry-run provider harness that records selector expectations without
  logging into a real account. **Done: `--describe-provider` prints each
  adapter's recorded selector stages and purposes without loading credentials,
  launching a browser, or making a network request.**

## Later

- Support multiple bills in one run.
- Add a minimal web UI for non-technical users.
- Add optional OCR fallback before LLM parsing.
- Add provider-specific examples once they can be documented without exposing
  private account details.

## Contribution Ideas

- Improve README screenshots or terminal output examples.
- Add tests for edge cases around rounding, zero weights, and malformed config.
- Add a new allocation method with a clear real-world use case.
- Create a provider fetcher template for a common utility portal.

## Non-Goals

- Do not automate payment or tenant charge submission.
- Do not store real tenant names, credentials, bills, or account data in the
  repository.
- Do not let LLM output directly determine final charges without validation.
