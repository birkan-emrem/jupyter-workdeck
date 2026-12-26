# Contributing to Jupyter Workdeck

Workdeck has one notebook entry point, `workspace()`. Keep the default experience useful on a local Jupyter server. Treat scheduler, graphics and scientific dependencies as optional.

## Development setup

Run these commands from the extracted source tree using Python 3.10+ and Node.js 24.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,resources]"
npm ci --ignore-scripts
python -m pytest
npm test
npm run lint:frontend
```

For browser and notebook checks, follow [Testing](docs/TESTING.md). Use a temporary project and a private Jupyter configuration. Never include a notebook with live output, a real job script containing account data, an environment dump or a user catalog.

## Source layout

| Directory | Responsibility |
| --- | --- |
| `src/jupyter_workdeck/` | Python distribution and server extension |
| `src/jupyter_workdeck/frontend/` | Workspace, tool panels and packaged browser assets |
| `src/jupyter_workdeck/gui_runtime/` | GUI process supervision, X11, viewer transport, environment setup and locks |
| `tests/` | Python tests grouped by feature and integration boundary |
| `frontend_tests/` | Node test runner cases for browser behavior |
| `scripts/` | Local verification, performance measurements and packaging checks |
| `examples/` | Output-free notebook, sample files and application definitions |
| `docs/` | User guides, design contracts, testing and release procedure |
| `.github/workflows/` | Python, frontend and security checks |

See the [architecture guide](docs/ARCHITECTURE.md) for process boundaries and ownership.

## Making a change

1. Reproduce the problem with a focused test. Keep fixtures deterministic and independent of a particular cluster.
2. Keep the [notebook API](docs/API.md), [frontend contract](docs/FRONTEND_CONTRACT.md) and [security model](docs/SECURITY.md) consistent. New tools should fail gracefully when optional dependencies are missing.
3. Run relevant unit tests and a real-browser check for UI changes. Include narrow screens and keyboard use. Do not edit vendored terminal files by hand.
4. Describe observable behavior, affected hosts, verification and remaining limitations in the pull request. Confirm the [release checks](docs/RELEASE_PROCESS.md) before packaging.
