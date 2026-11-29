# Contributing

Start by running the demo and test suite from the checkout:

```sh
python -m agent_recovery_lab demo
python -m unittest discover -s tests -v
```

For a new case, describe the target contract, expected verdict for each policy and the observation that explains their difference. Start with a copy of a packaged trace. Use invented labels, inert effects and a declared synthetic origin. Include the expected exit status and reason codes in a regression test. Preserve the existing v1 input and output contract when changing the implementation.

Use the standard library for runtime and tests. Keep event ingestion passive and input bounds explicit. Make source and revision bindings visible when changing the report. Rebuild the checked-in sample after changing the corpus, policy or renderer:

```sh
python -m agent_recovery_lab report -o examples/replay.html
```

For an adapter example, describe which process produced each observation. Keep third-party transcripts, credentials, usernames, machine-specific paths and private code out of issues, fixtures and patches. Submitters must be able to distribute their contributions under the project license.

Include a short explanation and local test output with a proposed change. Identify which observations are synthetic and which, if any, were measured against a real local repository.
