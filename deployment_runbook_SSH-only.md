Runbook: SSH-only Odoo changes and live verification
Use this runbook as the starting instruction in a new conversation.
Instance	SSH host	Checkout	Git branch	Database
Central	vps-demo-erp19	/opt/odoo19/custom-addons	dev-migrate19	erp19
Branch 1	proxmox-3	/opt/odoo19/custom-addons	branch19	abdin_replica19
1. Edit addons only on the intended SSH server. Verify the host, checkout, Git branch, database, and existing changes first. If the host, checkout, branch, or database is wrong, stop and report it. Don’t edit local addon checkouts; they receive changes through Git.
   - Before editing, check `git status --short --branch` on the SSH checkout. If the worktree is clean and the branch tracks the expected upstream, run `git pull --ff-only` automatically. If it was only behind, verify `git rev-parse --short HEAD` and continue without asking.
   - If the checkout has local changes, an unexpected or missing upstream, or a diverged branch, do not pull over it. Preserve the existing work and report the mismatch. If the pull fails, stop and report the error; don’t reset, stash, or force-push to make it pass.
2. Deploy only what changed. Keep unrelated files and existing work intact. Upgrade only the affected Odoo addons when required. Don’t broaden permissions, bypass the normal workflow, or edit stock balances directly to make a test pass.
3. Test directly with real data. Use the live Central and Branch instances as applicable. Pick a real store, product, batch, or document that fits the workflow. Check the starting state, run the smallest valid transaction through the normal workflow, and let it commit. No isolated database, fake data, or rollback. The test is a real business transaction and remains in the records.
4. Verify the result on both sides when the flow crosses servers. Record the store, product or document reference, transaction IDs, and before/after quantities with their units. Confirm the posting happened exactly once. If the outcome is uncertain, check the original transaction before retrying; don’t create a replacement.
5. Document and hand off in Git. Update the relevant docs and changelog on the same SSH checkout. Report the files changed, the live test result, and the proposed commit message. I review and push from the relevant SSH server. Then I pull on my local checkout, and the team pulls the same branch. Use a fast-forward pull and verify the commit hash; don’t reset or force-push to hide a mismatch.
Default: SSH is where changes are made and tested. Git is how those changes reach local and team checkouts.
