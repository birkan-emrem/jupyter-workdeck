# Terminal

Select **Terminal**, **Shell 2** or **Shell 3** to start a shell on the Jupyter host. A POSIX PTY is required. Each slot has a separate process. Shift-click a shell to open it beside Files. Right-click its icon to rename it. Use **Tools** for display and connection settings.

A shell runs with your normal account permissions, even if Files is read-only. Running a command can change files outside the project. Commands can also affect other applications running as your account.

## Connections

WebSocket is the primary transport. Workdeck waits for PTY output and writes received text to the bundled terminal renderer. If a proxy blocks the connection, the terminal can switch to HTTP fallback. In this mode input is sent in order and each completed write triggers an output check. Network latency still affects typing.

If the terminal feels slow, inspect the connection mode. Compare typing in JupyterLab’s own terminal on the same host. Check the proxy’s WebSocket support, host load and shell startup scripts. Workdeck does not echo typed characters locally.

## Reopening and stopping

Opening the same project and shell slot can reconnect to a live shell and display recent output. Multiple views share input and terminal size. Stop affects every attached view of that slot. Closing a tab does not guarantee that its process has ended. A saved layout cannot restore a stopped shell. See [checkpoint limits](WORKSPACE.md#save-and-resume).
