# Deploy the status page

Use this procedure when `origin/main` has monitor-state commits or the status page needs a forced deployment.

## Sync before push

1. Fetch the latest remote state:

   ```bash
   git fetch origin
   ```

2. If local commits and remote monitor commits have diverged, rebase:

   ```bash
   git rebase origin/main
   ```

3. If `data/state.json` conflicts, keep the upstream snapshot. During a rebase, `--ours` selects the branch being rebased onto:

   CAUTION: Save local edits before you continue. This discards local changes to `data/state.json`.

   1. Select the upstream snapshot:

      ```bash
      git checkout --ours data/state.json
      ```

   2. Stage the snapshot:

      ```bash
      git add data/state.json
      ```

   3. Continue the rebase:

      ```bash
      git rebase --continue
      ```

4. Reseed generated fields from the live sources:

   ```bash
   uv run opencode-monitor --no-link-check
   ```

5. Verify the regenerated snapshot. Every model must contain every tracked field. `data/history.json` must not gain false **Change entries**, and **Last changed** values must not change during seeding.

6. Commit the generated snapshot separately when it changed:

   ```bash
   git add data/state.json
   git commit -m "chore: seed monitor state"
   ```

## Push and deploy

1. Push `main`. The tracked pre-push hook runs pytest and the browser suite:

   ```bash
   git push origin main
   ```

2. Start the forced monitor workflow. Pushing runs CI only; it does not deploy the status page:

   ```bash
   gh workflow run monitor.yml -f force=true
   ```

3. Watch the workflow and confirm both the monitor and deploy jobs succeed:

   ```bash
   gh run watch <run-id> --exit-status
   ```
