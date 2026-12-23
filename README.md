# Lucas AutoFlow

An independent, experimental Windows/Python toolkit for preparing image-to-video jobs and managing a **manually started** Google Flow workflow. Derived from Lucas's V0.8 automation engine and later Omni/Veo runner. This is a sanitized public preview, not an official Google product.

[中文说明](README.zh-CN.md)

## What it does

- Validate single-image and start/end-frame jobs, static 1920×1080 PNG inputs, MD5 fingerprints, prompts, durations, unique output names and a user-specified credit cap.
- Rehearse draft preparation against a bundled **offline mock page**. It checks existing draft protection, file-slot order and no generation actions.
- Experimental live UI adapter for Omni 1.2 Flash / Veo 3.1 Lite. It uses a separate Chrome profile, verifies the visible model, settings and generation quote; records a submission ticket before clicking and refuses to resubmit when receipt is uncertain. It checks decoded 1080p output and records an archive checksum.
- Explicit stop/pause markers; no automatic retry. Live mode creates a new Flow project for a run; do not use it with an existing production project.

**Read this first:** The public preview's offline tests passed, but its refactored live adapter has not been tested against the live site. Selectors use the Chinese interface and may break after UI changes. Nothing is guaranteed to work on another account, locale, or model. Use only when permitted by Google's [Terms of Service](https://policies.google.com/terms), [Flow Help](https://support.google.com/flow/answer/16353333), and applicable policies. Never bypass rate limits, CAPTCHAs, account/access restrictions or content protections. Use only images you have the right to upload. Flow charges credits under the user's own account. Pricing changes; **no example price is a real quote**.

## Setup (Windows, Python 3.10+, Chrome)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe make_demo.py
.\.venv\Scripts\python.exe checks.py
.\.venv\Scripts\python.exe flow.py test
.\.venv\Scripts\python.exe runner.py jobs.json check
.\.venv\Scripts\python.exe runner.py jobs.json status
```

The synthetic demo generates two abstract circle PNGs and sample job files locally. It does not log in, upload, generate, or spend credits. Browser rehearsal runs in an isolated offline context. Keep your own inputs and outputs outside source control.

## Prepare your own jobs

Use a separate job directory and a JSON file in that directory with relative PNG inputs and MP4 outputs. Use unique ASCII file names and job IDs, valid MD5 checksums, and the actual prices you see in the Flow UI. The `price` and `upscale_price` values below are deliberately hypothetical; replace them with verified values before considering live use.

```json
{
  "name": "demo_batch",
  "model": "Veo 3.1 - Lite",
  "cap": 10,
  "jobs": [
    {
      "id": "DEMO_01",
      "duration": 4,
      "price": 10,
      "upscale_price": 0,
      "frames": [{"path": "inputs/start.png", "md5": "replace_with_real_32_hex_md5"}],
      "prompt": "A circle moves gently to the right. Locked camera.",
      "out": "outputs/demo_01.mp4"
    }
  ]
}
```

For Omni choose `Omni 1.2 Flash`; current adapter validation allows 3–15 seconds for single image, 3–10 seconds for paired frames, and 4/6/8 seconds for Veo. These are the original adapter's supported ranges, not a guarantee of current Flow availability. Verify the actual UI. The user must specify any 1080p surcharge.

## Experimental live adapter (opt-in)

Only consider this after offline checks pass and you explicitly accept the credit and upload implications. Log in manually in a **new isolated Chrome profile**, never copy your daily browser profile. The program does not ask for or export a password or cookie. Login and CAPTCHA must be handled manually by you.

```powershell
.\.venv\Scripts\python.exe flow.py login
.\.venv\Scripts\python.exe runner.py jobs.json check
# Only with your OWN verified job file and price cap, not the synthetic demo:
.\.venv\Scripts\python.exe runner.py jobs.json run --confirm-run
```

Stop by creating a file named `STOP` in `runs/<name>/`. The program checks at job boundaries and refuses new submissions with an existing pause/stop marker. A submitted job may still finish on Google's servers. If uncertain or paused, inspect the Flow project and local records manually; never delete ledger files merely to retry. A run creates a separate project, verifies single-take price, and may also request 1080p download. Do not turn a non-zero surcharge into a zero-price assumption.

## Privacy, safety & known limitations

- This repository deliberately excludes account profiles, browser state, runtime logs, private jobs, previous project footage and production-specific adapters.
- `private/`, `inputs/`, `outputs/`, `runs/`, job files, cache and downloaded media are ignored. **Do not commit them**, and use explicit file allowlists instead of adding an entire working directory.
- Use a clean dedicated project and inspect any unexpected state rather than retrying. The live runner is UI-dependent, and neither the credit cap nor error detection is a billing guarantee.
- No Google API keys or unofficial credentials are supplied. No affiliation with or endorsement by Google. Google Flow, Gemini, Omni and Veo are third-party product names.
- No cloud API/Drive syncing, automatic retries or unofficial quota workarounds are included. The original customized production installation remains separate.

## Verification

Public preview on Windows/Python 3.10: 30 unit/regression tests, 17 offline Chromium rehearsal cases, synthetic batch check and pending status verification passed. Live provider interactions, charged generation and 1080p downloads were intentionally not tested in this release. See [TESTING.md](TESTING.md).

## License

[MIT](LICENSE), copyright 2026 Guy-YiNan. Third-party dependencies retain their own licenses.
