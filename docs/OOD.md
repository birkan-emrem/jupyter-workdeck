# Open OnDemand

Use a JupyterLab terminal inside your allocation. Check the Python used by the Jupyter application. A notebook’s kernel can use a different Python.

```bash
which python
which jupyter
python -c "import sys, site; print(sys.executable, site.ENABLE_USER_SITE)"
```

Check the versions and the site's security update policy before installation.

```bash
python -c "from importlib.metadata import version; print(version('jupyter_server'), version('jupyterlab'))"
```

The local release baseline used Jupyter Server 2.21.3 and JupyterLab 4.7.0. Older versions can pass functional tests while carrying security advisories. Ask the site to confirm backported fixes or provide a maintained environment. Avoid installing a second copy of the site server in your user directory.

## Install in the server environment

If your site allows user packages and extensions, choose one of the following methods. Run the commands in the Jupyter server environment.

**From GitHub** — If Git is installed and the host can reach GitHub, install the latest code from `main`.

```bash
python -m pip install --user git+https://github.com/birkan-emrem/jupyter-workdeck.git
```

**From a wheel** — If the host cannot reach GitHub, upload the wheel to your home directory. Dependencies must already be installed or available from a package source the host can reach.

```bash
cd ~
python -m pip install --user ./jupyter_workdeck-1.0.0-py3-none-any.whl
```

After either installation, enable and check the extension for your account.

```bash
python -m jupyter_workdeck config enable --user
python -m jupyter server extension list
python -m jupyter_workdeck config diagnose --check-imports
```

Check for `jupyter_workdeck.server` and successful validation. When user packages or extensions are disabled, use an environment supported by your site or ask the administrator to enable the package. Avoid editing shared Python installations.

## Open your project

Start a **new OOD Jupyter session** from the portal once installation is complete. If your site allows simultaneous sessions, leave your running session alone. Jupyter reads extension configuration at server startup. Restarting a kernel cannot register server routes.

Select a kernel with the same Workdeck version and run the [quickstart](QUICKSTART.md) cell. The project directory must be visible to the kernel and server. The default root is the kernel’s current directory. For a smaller project, select a specific folder.

Terminals, GUI applications and resource measurements belong to the Jupyter host. Slurm output can come from other nodes via shared storage. Save edits and checkpoint drafts before the allocation ends. A checkpoint cannot preserve the running processes.

## Site configuration

The proxy must forward the Jupyter base URL, authenticated requests and WebSocket upgrades. Use trusted forwarding headers and an exact origin configuration. A 404 for Workdeck assets warrants checking the server environment and proxy prefix. Terminal can use HTTP fallback. Graphical viewers depend on WebSockets. See [troubleshooting](TROUBLESHOOTING.md).

## Check a new allocation

1. Confirm the server and kernel use the same Workdeck build. Use a scratch project with no sensitive files. Open Files and upload a small CSV in JupyterLab. Verify it appears in Workdeck, then open a plot and the raw data.
2. Open Terminal and run `pwd`. Confirm the working directory. Check for WebSocket transport or the HTTP fallback. Open a second shell and make sure its output stays separate.
3. If permitted, compare the read-only Jobs view with your own queue. Leave job control off during setup. A scheduler timeout does not establish whether a job was submitted.
4. If the site supports desktop applications, run the [GUI checks](GUI_RUNTIME.md). Launch a harmless test app and stop it. Verify the viewer closes and the app exits before ending the allocation.

Use a short, owner-private temporary directory on a filesystem that supports Unix sockets for graphical applications. Keep the default authenticated viewer. The proxy must replace untrusted forwarding headers. Keep authentication, cross-site request checks and origin validation enabled.

## Replacing a test build with the same version

For an existing user installation with dependencies already present, close managed GUI apps and save work first. Verify the new wheel against the release checksum and run the following in the server environment from the directory containing the wheel.

```bash
python -m pip install --user --force-reinstall --no-deps ./jupyter_workdeck-1.0.0-py3-none-any.whl
python -m pip check
python -m jupyter server extension list
```

A user installation is shared between allocations that use the same user site. Use an isolated environment if another allocation must keep the previous files unchanged. Start a fresh Jupyter session to test the new build. Avoid mixing a running server with a different build in the kernel.
