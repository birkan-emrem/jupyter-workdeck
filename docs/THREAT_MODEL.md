# Jupyter Workdeck threat model

Workdeck assumes the user already has an authenticated Jupyter Server session and operating-system permissions on the host. It protects against accidental workspace escape, use of a Files token to invoke Terminal actions, unvalidated GUI launch and catalog-edit requests, malformed paths, oversized previews, stale or reused process IDs, unauthenticated viewer attachment, unrelated cross-origin viewer attachment, and filesystem-controlled data becoming executable UI markup.

Files and Terminal capabilities are least-privilege grants within Workdeck, not operating-system sandboxes. A Terminal shell, Firefox session, or GUI application runs with the same Unix identity and resource limits as the Jupyter process and can access resources available to that identity.

Browser and Apps viewer connections require Jupyter authentication, a matching recorded owner, and an allowed direct or proxy-visible origin. The reverse proxy remains part of the trusted deployment boundary; Workdeck validates common forwarding headers and Jupyter origin settings instead of requiring a custom WebSocket subprotocol that may not survive the proxy.

Persisted Browser and Apps PIDs are not trusted by themselves. Workdeck validates process start time, executable/process group, and available launch markers before status or termination. When an old state record cannot be verified, Workdeck prefers detaching the record over signaling a potentially unrelated process.

Workdeck does not claim to defend against malicious Python code already executing in the notebook kernel, a compromised Jupyter Server process, a malicious administrator catalog, or an attacker who already controls the user's operating-system account.

Catalog management remains a trusted-user feature within the authenticated Jupyter account. Workdeck validates IDs, source types, argument arrays, Conda environment names, module names, colors, and metadata before writing the user catalog. It does not treat administrator manifests as untrusted input.

## Account isolation

Use one Unix account per user with an authenticated, single-user Jupyter server. Proxy headers must come from a trusted proxy. The default viewer uses an owner-only socket directory. Local processes under the same UID can access that user's graphical display. An explicitly enabled direct loopback bridge is outside the authenticated viewer boundary and is unsuitable for shared machines. See [GUI runtime](GUI_RUNTIME.md).

Workdeck filters selected Jupyter credentials from child environments. Other variables, shell startup files, module code, applications and project files can still carry secrets or execute code. Use only trusted environments. A project folder is a Files boundary. Shells and apps retain account permissions.
