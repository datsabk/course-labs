# 04-deploy: deploy with GitHub Actions, behind an approval

This lab goes with lesson 15 of the course,
[Deploy with GitHub Actions: Continuous Delivery Lab](https://abhishekkothari.in/courses/ci-cd-and-devops-fundamentals/deploy-with-github-actions.html).

It holds the sample app from `02-docker-build`, now a small web server, and the full pipeline:

| File | What it is |
| --- | --- |
| `app/greeting.py`, `app/message.txt` | The greeting, the same as in `02-docker-build`: `Hello from the sample app` |
| `app/server.py` | The web server: every request gets the greeting and `version: ` followed by the commit SHA |
| `tests/` | Seven unit tests, run with Python's built-in `unittest` (nothing to install) |
| `Dockerfile` | Builds the image on `python:3.12-slim` and bakes the commit SHA in as `APP_VERSION` |
| `compose.yaml` | The "server": runs one container of `ghcr.io/<owner>/sample-app:<sha>` |
| `deploy.yml` | The workflow: `test`, `build` (pushes the image), `staging`, then `production` after approval |

The app listens on port 8080. `compose.yaml` publishes it as `127.0.0.1:8080:8080`, so it answers only on your
own machine, at `http://localhost:8080`.

GitHub's runners cannot reach your laptop, so each deploy job uses its own runner as a stand-in server: it runs
`compose.yaml` there and checks that the app answers with the right version (the smoke test). Then you run the
same file on your laptop. In a real pipeline, the deploy step would run on a server or hand over to a GitOps tool.

## What you need

- Your fork of `datsabk/course-labs`, cloned, with Actions enabled, and public (see the labs README).
- No other lab workflow in `.github/workflows/`. Remove any left over with `git rm`, then commit and push.
- Docker with Compose v2 (`docker compose version`) and curl on your laptop.

In the commands below, replace `your-name` with your GitHub user name, in lowercase.

## Start

1. Create the protected environment. On github.com, open your fork, then **Settings**, **Environments**,
   **New environment**. Type `production` and click **Configure environment**. Tick **Required reviewers**, add
   your own user name, leave **Prevent self-review** unticked, and click **Save protection rules**.
   Do this before the first push: a workflow that names a missing environment creates it without any rule.
2. `staging` needs no rule. If it is left over from `03-secrets-environments` with a required reviewer, you will
   approve twice; untick the rule or delete that environment.
3. From the top of your clone, the `course-labs` folder, copy the workflow in, commit and push:

   ```sh
   mkdir -p .github/workflows
   cp ci-cd-and-devops-fundamentals/04-deploy/deploy.yml .github/workflows/
   git add .github/workflows/deploy.yml
   git commit -m "add deploy workflow"
   git push
   ```

## Check that it works

1. Open the **Actions** tab, then **Deploy** and the run `add deploy workflow`. You should see four jobs in a
   line: `test`, `build`, `staging`, `production`. The first three get a green tick; `production` waits.
2. Click **Review deployments**, tick `production` and click **Approve and deploy**. The job starts.
3. Open `production`, then **Smoke test**. You should see `Hello from the sample app`, then `version: ` and the
   40-character SHA of your commit.
4. The image is now in GitHub Container Registry: your fork's main page lists `sample-app` under **Packages**
   in the right sidebar.

## Run it on your laptop

A new package is private, so your laptop cannot pull it yet. Make it public: open the package, click
**Package settings**, and under **Danger Zone** click **Change visibility**, choose **Public**, type `sample-app`
and confirm. A public package cannot be made private again; it holds only this lab's sample app.

Then tell Compose which image to run, from the lab folder of your clone (macOS, Linux, WSL or Git Bash):

```sh
cd ci-cd-and-devops-fundamentals/04-deploy
export IMAGE_OWNER=your-name
export APP_VERSION=$(git rev-parse HEAD)
docker compose pull && docker compose up -d && curl localhost:8080
```

In PowerShell, set the variables with `$env:IMAGE_OWNER = "your-name"` and `$env:APP_VERSION = git rev-parse HEAD`,
then run the three commands one by one, typing `curl.exe` (in Windows PowerShell, `curl` is another command).
`git rev-parse HEAD` prints the full SHA of the commit you just pushed.
Compose pulls the image, starts the container, and curl prints the app's reply. You should see:

```text
Hello from the sample app
version: <the same 40-character SHA>
```

`docker compose ps` shows the container `sample-app-app-1` with the status `Up` and `(healthy)` once its health
check passes.

## Ship a change, then roll it back

1. Change the text in `app/message.txt` (keep one line), then commit and push:

   ```sh
   git commit -am "change the greeting"
   git push
   ```

2. Approve `production` in the new run. Its smoke test prints your new greeting and the new SHA. On your laptop,
   run `export APP_VERSION=$(git rev-parse HEAD)`, then `docker compose up -d && curl localhost:8080`; Compose
   pulls the new image because its tag changed.
3. Roll back: in the **Actions** tab, open the older run `add deploy workflow`. In the left sidebar, under
   **Jobs**, click the re-run icon next to `production`, then **Re-run jobs**. A re-run uses the same commit SHA
   as the original run, so it deploys the old image again, after a new approval. Its smoke test prints the old
   greeting and SHA. Re-runs are possible for 30 days after a run.
4. On your laptop, follow it: `export APP_VERSION=$(git rev-parse HEAD~1)`, then
   `docker compose up -d && curl localhost:8080`. You should see the old greeting again.

A rollback puts the old image back, but `main` still holds the change: revert the commit, or the next push ships
it again.

## Read the deployment history

On your fork's main page, click **Deployments** in the right sidebar, then `production` under **Environments**.
You should see one deployment per approved production job: the first commit, the change, and the re-run of the
first commit. Each row links to its commit and, with **View logs**, to its run. The run records who approved
it; the run's number is the last part of its web address:

```sh
gh api repos/your-name/course-labs/actions/runs/RUN_ID/approvals --jq '.[] | .user.login + " " + .state'
```

You should see one line per approval, such as `your-name approved`.

## If it goes wrong

- **`build` fails at the push with `denied` or `permission_denied`:** keep `packages: write` in the `build`
  job. If you already own a package called `sample-app` from another repository, delete it or open its
  **Package settings** and give this repository write access under **Manage Actions access**.
- **`production` runs without waiting:** `production` had no reviewer rule when the job ran. Add the rule; the
  next run waits.
- **`docker compose pull` says `denied` or `unauthorized`:** the package is still private, or `IMAGE_OWNER` is
  not your user name in lowercase.
- **The pull fails at once:** run `docker compose config --images`. If it prints `set_image_owner` or
  `set_app_version`, you skipped an `export` in this terminal.
- **`manifest unknown` or `not found`:** no image exists for that SHA. Wait until the run's `build` job is green,
  and check that you pushed the commit `git rev-parse HEAD` prints.
- **`port is already allocated`:** another program uses port 8080. Stop it, or change the host side of the
  mapping in `compose.yaml` to `"127.0.0.1:8081:8080"` and open `http://localhost:8081`.
- **`curl: (7) Failed to connect` or `(56) Recv failure`:** the container is still starting. Wait a few seconds,
  or run `docker compose ps` and `docker compose logs`.
- **The smoke test fails with `Expected version:`:** the app answered with another version. Check the
  `Deploy with Docker Compose` step's log for the image it pulled.

## Stop and clean up

On your laptop, stop the app and remove its container and network:

```sh
docker compose down
```

You should see Compose stop and remove `sample-app-app-1`. Remove the workflow before you start the next lab:

```sh
git rm .github/workflows/deploy.yml
git commit -m "remove deploy workflow"
git push
```

To delete the image, open the package, **Package settings**, then **Delete this package** under **Danger Zone**.
To delete the environments, open **Settings**, **Environments** and delete `staging` and `production`. Old runs and
deployments stay in the Actions tab and on the Deployments page as history.
