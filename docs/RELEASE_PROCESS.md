# Release procedure

1. Set the Python version in `src/jupyter_workdeck/constants.py`. Setuptools reads that value. Keep the npm package and lock file, README, installation commands and release description consistent.
2. Review the [trust model](THREAT_MODEL.md), public documentation and [example notebook](../examples/workdeck_demo.ipynb). Run the [test suite](TESTING.md) and the [manual checks](MANUAL_TEST_20_STEPS.md) on target hosts.
3. Run `python scripts/release_files.py`. The script checks selected source files for absolute home paths, credential patterns and notebook outputs. Set `WORKDECK_PRIVATE_TERMS` locally to a comma-separated list of additional terms to reject. The check is heuristic. Review the complete file list and any repository history independently.
4. Run `python scripts/release_audit.py --quick` for consistency checks, Python tests and frontend tests where Node.js is available. Run lint, static analysis and `pip-audit` separately in a development environment with access to advisory data.
5. In a clean checkout, use `bash scripts/build_release.sh dist` with an empty output directory. This builds a source distribution, wheel and repository ZIP. It does not publish anything.
6. Install the wheel in a separate environment outside the checkout. Run `python -m pip check`, enable the extension and verify the version, import location, notebook, terminal and viewer assets. Repeat with the optional readers enabled.
7. Confirm rights to release the code and bundled assets, review the license holder, and enable a private reporting channel. Verify the default Linux CI jobs, native display test and site acceptance checks.
8. Record test environments, skipped checks and SHA-256 digests. Verify that only intended files are in the archives. Review the candidate before tagging or publishing it.

The repository ZIP contains examples, tests and development tooling. The wheel contains only runtime files and package metadata.
