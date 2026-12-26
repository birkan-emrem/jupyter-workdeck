# Jupyter Workdeck security

## Named workspaces and job control

A named workspace issues separate signed capabilities for checkpoints, Files, Jobs and each terminal slot. File editing and file actions default to off. This is a trusted account environment. A shell or launched application can access the user's files outside the selected folder. Use a single-user server and a private state directory. Avoid placing private material in notebook outputs or distributing notebooks with outputs intact.

Checkpoint JSON stores unsaved draft text, paths and layout in plaintext under the Workdeck state directory. New files are created with owner-only permissions on POSIX. Checkpoints exclude terminal output, capabilities and preview payloads. A named terminal holds up to 131,072 recent characters in server memory for concurrent readers. An attached view can see recent output. Summaries shared by kernel and server include activity metadata and paths. Keep the state location private and use trusted projects.

Jobs uses a read scope and an additional control scope for submission and cancellation. The server requires a single-use ticket, checks the session and selected operation, rechecks queue membership for a cancellation and re-reads the script before submission. A scheduler timeout requires an independent queue check. Job scripts and application launchers have the authority of the account. Only use trusted files. A review is an opportunity to inspect exactly what will run.

This document applies to Workdeck v1.0.0.

## File visibility and transfers

A named workspace obtains its listing from the server at display time. Notebook output still holds the project label, root, interpreter information and capability tokens. Clear all Workdeck outputs before sharing notebooks. Use a project directory as root when possible. The file panel's hidden-files preference is cosmetic. Avoid pointing it at directories that contain secrets unless you understand what can be accessed by the account.

Uploads are create-only. Transfers reject symbolic links, private recovery folders, protected names and special files. Ordinary dotfiles in a selected folder can be included in downloads even when hidden. Review a folder before downloading it. The ZIP and TAR viewer lists member metadata without extracting data. Error messages and paths can contain account information.

Workdeck uses file locks, content revisions for edits and exclusive destination creation where appropriate. These measures protect ordinary workflows in a trusted, single-user server. They do not isolate the filesystem from other processes operating as the same user. Commands run in a terminal, GUI app or scheduler script retain account privileges. Review every script and never share an active shell with an untrusted user.

## Workspace and capability boundaries

- File APIs authorize canonical paths below the selected workspace root.
- Notebook-created Files and Terminal sessions use signed, versioned capability tokens plus Jupyter XSRF protection.
- A capability carries a signed audience and explicit scopes. Files capabilities cover file reads, optional edits, optional file actions, and session closure. Terminal capabilities cover PTY start, read, input, resize, status, reset, stop, and session closure.
- Writable Files access does not grant Terminal access. Unknown or missing scopes fail closed before action dispatch.
- Revoked session IDs are stored under `~/.jupyter-workdeck/` with expiry pruning and file locking, so revocation survives Jupyter Server restarts.
- A malformed revocation record blocks validation. Keep the file private and investigate the cause. Restore a known-good copy, or wait for all affected sessions to expire before resetting state. Terminal WebSockets recheck revocation during use.
- Both token segments must use canonical base64url encoding.
- Apps launches only validated server-side manifests; the browser cannot submit arbitrary shell commands.
- Conda environment names, module names, argument arrays, environment variables, and working directories are validated.

## Frontend data handling

- JSON embedded in raw-text script elements is escaped with JSON Unicode escapes, not HTML entities, so values round-trip without allowing `</script>` termination.
- Filesystem names and paths are treated as data. Dynamic Files rows do not interpolate serialized filesystem objects into executable event-attribute code.
- HTML attributes are escaped at their final output context, including iframe and pinned-window identifiers.

## Managed processes

Browser and Apps persist process identity records containing process start time, executable, process group, and launch markers where available. Before Workdeck signals a PID loaded from state, the live process must match the stored identity. Unverifiable or stale records are detached without signaling an unrelated process.

This protects against PID reuse, but it is not an operating-system sandbox. Firefox, Terminal shells, and launched GUI applications run with the same Unix identity and permissions as the Jupyter process.

## Remote viewers

Browser and Apps WebSockets require Jupyter authentication and enforce the recorded authenticated owner of the Browser or Apps session. The common viewer authorization code validates `Origin` against:

- the direct `Host`;
- `X-Forwarded-Host`;
- the standardized `Forwarded` header;
- `JUPYTER_WORKDECK_TRUSTED_ORIGINS`;
- `jupyter_workdeck_trusted_origins`;
- Jupyter `allow_origin` and `allow_origin_pat`.

Unrelated origins and unauthenticated users are rejected. Workdeck deliberately avoids custom WebSocket capability subprotocols because some Open OnDemand proxy stacks remove or rewrite them. It also does not place viewer credentials in URLs.

## Deployment guidance

Keep Jupyter authentication enabled, use HTTPS at the public OOD/Jupyter endpoint, configure exact trusted origins and avoid wildcard origin settings. Have the proxy overwrite incoming forwarding headers. Use the authenticated viewer on shared hosts. See the [display boundary](GUI_RUNTIME.md). Runtime state under `~/.jupyter-workdeck/` should remain private to the user.

## Host and reader updates

The Python dependency minimums describe API compatibility. Use currently patched Jupyter Server and JupyterLab packages. The diagnostic command `python -m jupyter_workdeck config diagnose` reports the package versions in that interpreter and flags builds older than the local release baseline for review. It cannot detect site backports or replace an advisory scan.

Optional readers can bring additional packages such as Pillow through plotting or volume libraries. Install only the required extras. Audit the deployed environment after installation and before enabling optional readers for shared data. Keep a separate environment for unfamiliar datasets.

## Preview data

Only open files and repositories from sources you trust. Readers run under the server account. Size and sample limits reduce ordinary resource use, but compressed files, binary readers, repository metadata and remote filesystems can still consume resources. The Git view is for trusted local checkouts. File previews and local exports can display sensitive data, including repository history, hidden document text and cached spreadsheet values. Pattern-based redaction is incomplete. Keep private data outside the workspace when sharing a screen.

The layout preset and view preferences use browser storage. Previews and file contents are excluded from those preferences. Raw page copy uses the browser clipboard. Review exported CSV values before opening them in a spreadsheet program.
