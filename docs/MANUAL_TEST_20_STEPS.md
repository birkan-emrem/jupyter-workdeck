# Acceptance checklist

Use a disposable project. Record the platform, Python and browser versions, installed features, result and reason for each skip. Repeat on local Jupyter and the intended Open OnDemand site. Use an authorized test allocation for scheduler operations.

1. Install the wheel outside the source tree and verify `jupyter_workdeck.server` validates.
2. Start a fresh Jupyter server and execute the [demo notebook](../examples/workdeck_demo.ipynb).
3. Confirm Files opens at the kernel directory with editing off and dotfiles hidden.
4. Upload a small file in JupyterLab. Verify it appears in Workdeck automatically.
5. Enable file actions and the editor. Create a test folder and a UTF-8 file.
6. Edit text, use Find, review the diff and save. Check the bytes on disk.
7. Modify the file externally while a draft is open. Verify the draft survives and stale writes are blocked.
8. Copy, rename, download, trash and restore disposable files. Check the resulting contents.
9. Open Commands. Check its five groups, search, keyboard navigation and Escape.
10. Shift-click a second tool. Resize, swap and stack panes. Check a narrow window and light and dark themes.
11. Run `pwd` in each shell. Rename a shell. Confirm typing order, paste, interrupt and resize.
12. Refresh the workspace. Check the same shell PID where reattachment is available. Stop that shell and verify its exit.
13. Checkpoint a draft and reopen with the same project settings. Verify the draft, layout and saved tabs.
14. Run System import checks. Confirm an unavailable optional reader leaves basic file previews usable.
15. Enable cell monitoring, run a calculation and verify the event. Disable monitoring and check that collection stops.
16. Preview text, a ZIP archive and the included XYZ sample. Verify preview limits and keyboard controls.
17. On a configured Linux host, register, validate, start and stop a trusted host GUI. Check keyboard, pointer, fullscreen and reconnect.
18. Where supported, repeat with an installed Conda program and a module-provided program. Confirm the selected environment.
19. Open Browser, load a permitted URL, reconnect and stop. Verify multiple views share the managed browser.
20. On Slurm, inspect the queue and follow output. With authorization, review and submit a harmless test job, then confirm cancellation of that job only. Check the final state independently.

Stop test applications and shells, save wanted edits, and clear notebook outputs before sharing.
