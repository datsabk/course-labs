# 05-capstone: one change, from your laptop to production

This lab goes with lesson 16, the last lesson of the course,
[From Laptop to Production: The Life of a Code Change](https://abhishekkothari.in/courses/ci-cd-and-devops-fundamentals/laptop-to-production.html).

You make a one-line change on a branch, open a pull request, watch its CI checks, review and merge it, approve
the production deploy, and then run the deployed container on your laptop. It uses everything from labs `01` to
`04`. The app and the pipeline are the ones from `04-deploy`; only the folder, the workflow's name and the file
name differ:

| File | What it is |
| --- | --- |
| `app/message.txt` | The one line you change: `Hello from the sample app` |
| `app/greeting.py`, `app/server.py` | The web server: every request gets the greeting and `version: ` followed by the commit SHA |
| `tests/` | Seven unit tests, run with Python's built-in `unittest`. One checks that `message.txt` is one line of at most 80 characters |
| `Dockerfile` | Builds the image on `python:3.12-slim` and bakes the commit SHA in as `APP_VERSION` |
| `compose.yaml` | The "server": runs one container of `ghcr.io/<owner>/sample-app:<sha>` |
| `capstone.yml` | The workflow `Capstone`. On a pull request: `test` and `build` (nothing is pushed). On a push to `main`: `test`, `build` (pushes the image), `staging`, then `production` after approval |

The app listens on port 8080. `compose.yaml` publishes it as `127.0.0.1:8080:8080`, so it answers only on your
own machine, at `http://localhost:8080`.

## What you need

- Your fork of `datsabk/course-labs`, cloned with `gh repo fork --clone`, public, with Actions enabled (see the
  labs README).
- No other lab workflow in `.github/workflows/`. Remove any left over (for example `deploy.yml`) with `git rm`,
  then commit and push.
- The GitHub CLI, logged in (`gh auth status`), and Docker with Compose v2 (`docker compose version`) and curl.
- The package `sample-app` public, as at the end of `04-deploy`. If you deleted it, the first push creates it
  again as private; make it public as described in `04-deploy/README.md` before you pull it on your laptop.

In the commands below, replace `your-name` with your GitHub user name, in lowercase.

## Start: get your fork ready (once)

1. **The protected environment.** On github.com, open your fork, then **Settings**, **Environments**. If
   `production` is not listed, click **New environment**, type `production` and click **Configure environment**.
   Tick **Required reviewers**, add your own user name, leave **Prevent self-review** unticked, and click
   **Save protection rules**. Do this before the first push: a workflow that names a missing environment creates
   it without any rule. `staging` needs no rule.
2. **Point `gh` at your fork.** `gh repo fork --clone` made `datsabk/course-labs` the default repository of your
   clone, so `gh pr create` would open your pull request there. From the top of your clone, the `course-labs`
   folder:

   ```sh
   gh repo set-default your-name/course-labs
   gh repo set-default --view
   ```

   You should see `✓ Set your-name/course-labs as the default repository for the current directory`, and then
   `--view` prints `your-name/course-labs`. `does not correspond to any git remotes` means a typo in the name.
3. **Add the workflow to `main`:**

   ```sh
   mkdir -p .github/workflows
   cp ci-cd-and-devops-fundamentals/05-capstone/capstone.yml .github/workflows/
   git add .github/workflows/capstone.yml
   git commit -m "add capstone workflow"
   git push
   ```

4. In the **Actions** tab, open **Capstone** and the run `add capstone workflow`. You should see `test`, `build`
   and `staging` turn green while `production` waits. Click **Review deployments**, tick `production` and click
   **Approve and deploy**. Production now runs the old greeting: your "before" picture.

## The change: branch, commit, push, pull request

From the top of your clone, on `main`:

```sh
git switch -c my-first-change
```

Open `ci-cd-and-devops-fundamentals/05-capstone/app/message.txt` and replace its one line with your own, for
example `Hello from my first change`. Keep it to one line of at most 80 characters. `git diff` should show one
line removed (`-`) and one added (`+`). Then:

```sh
git commit -am 'change message' && git push -u origin my-first-change && gh pr create --fill
```

`gh` prints `Creating pull request for my-first-change into main in your-name/course-labs`, then the web address
of the pull request. `--fill` uses your commit message as its title.

## Check that it works

1. **CI on the pull request.** Open the address `gh` printed. You should see your CI checks running in the merge
   box at the bottom: `test` and `build` turn green; `staging` and `production` are skipped, because a pull
   request never deploys. The `build` job builds the image but does not push it.
2. **Review.** Open **Files changed**: you should see your one-line diff. GitHub does not let you approve your own
   pull request, so on your own you can only read it or leave a comment; on a team, a teammate approves it.
3. **Merge.** Back on **Conversation**, click **Merge pull request**, then **Confirm merge**. You may delete the
   branch.
4. **Deliver.** The merge is a push to `main`, so a new **Capstone** run starts, named after the merge commit
   (`Merge pull request #… from your-name/my-first-change`). `test`, `build` and `staging` turn green and
   `production` waits. Approve it as before. In `production`, open **Smoke test**: you should see your new
   message, then `version: ` and the merge commit's SHA.
5. **On your laptop.** Fetch the merge commit and run the image built from it:

   ```sh
   git switch main
   git pull
   cd ci-cd-and-devops-fundamentals/05-capstone
   export IMAGE_OWNER=your-name
   export APP_VERSION=$(git rev-parse HEAD)
   docker compose pull && docker compose up -d && curl localhost:8080
   ```

   You should see:

   ```text
   <your new message>
   version: <the 40-character SHA that git rev-parse HEAD prints>
   ```

   In PowerShell, set `$env:IMAGE_OWNER = "your-name"` and `$env:APP_VERSION = git rev-parse HEAD`, then run the
   three commands one by one, typing `curl.exe`.

## Try a failing change (optional)

Make a second branch, put two lines in `app/message.txt`, commit, push and open a pull request the same way. The
`test` check turns red (`test_shipped_message_is_one_line` fails) and `build` never starts, because it `needs:`
the test job. Nothing was built, pushed or deployed. Close the pull request without merging. On a team, a branch
rule that requires the `test` check (lesson 5) would also stop anyone merging it.

## If it goes wrong

- **The pull request opened on `datsabk/course-labs`:** you skipped `gh repo set-default`. Close that pull request
  at once (`gh pr close <number> --repo datsabk/course-labs`), run step 2 of "Start", then `gh pr create --fill`.
- **No checks appear on the pull request:** `capstone.yml` is not on `main` in `.github/workflows/`, or Actions is
  turned off for your fork.
- **`test` is red:** `message.txt` is empty or has more than one line, or the line is longer than 80 characters.
  Fix it, `git commit -am 'fix message'` and `git push`; the checks run again on the same pull request.
- **`production` runs without waiting:** `production` had no reviewer rule when the job ran. Add the rule; the
  next run waits.
- **`build` fails at the push with `denied`:** keep `packages: write` in the `build` job, and check under the
  package's **Package settings**, **Manage Actions access**, that `course-labs` has write access.
- **`docker compose pull` says `denied` or `unauthorized`:** the `sample-app` package is private, or
  `IMAGE_OWNER` is not your user name in lowercase.
- **`manifest unknown` or `not found`:** no image exists for that SHA yet. Wait until the merge run's `build` job
  is green, and check that `git pull` brought in the merge commit (`git log -1` shows `Merge pull request`).
- **`port is already allocated`:** another program uses port 8080, often the app from `04-deploy`. Run
  `docker compose down` in `04-deploy`, or change the host side of the mapping in `compose.yaml` to
  `"127.0.0.1:8081:8080"` and open `http://localhost:8081`.
- **`curl: (7) Failed to connect` or `(56) Recv failure`:** the container is still starting. Wait a few seconds,
  or run `docker compose ps` and `docker compose logs`.

## Stop and clean up

On your laptop, from the `05-capstone` folder, stop the app and remove its container and network:

```sh
docker compose down
```

You should see Compose stop and remove `capstone-app-1`. To remove the workflow, from the top of your clone:

```sh
git rm .github/workflows/capstone.yml
git commit -m "remove capstone workflow"
git push
```

Delete the merged branch with `git branch -d my-first-change`. To delete the image and the environments, follow
the last part of `04-deploy/README.md`. Your pull request, runs and deployments stay on GitHub as history.
