# Public-preview verification

Tested on Windows with Python 3.10, Pillow 12.3.0, PyAV 17.1.0 and locally installed Chrome.

- Original generic unit tests with synthetic data: 15/15 passed.
- Bundled offline mock browser rehearsal: 17/17 passed, zero generation clicks, form submissions, Enter events or external requests.
- New manifest validation regression tests: 15/15 passed (invalid path, duplicate ID/frame, incorrect fingerprint, missing pricing, budget, unauthorized live start).
- Synthetic job file: offline check and status read passed; pending, points reserved 0.
- Python syntax validation: passed for all source files.

Scope: this is an offline verification record, not validation of live Google Flow UI, credit pricing, model availability, live uploads/generation, or paid 1080p downloads. No account was contacted during tests. The live adapter was extracted from the previously project-specific engine; integration still requires deliberate user validation in an authorized account.
