# 03-secrets-environments: secrets, environments and a least-privilege token

This lab goes with lesson 14 of the course,
[GitHub Actions Secrets and Environments, Hands-On](https://abhishekkothari.in/courses/ci-cd-and-devops-fundamentals/github-actions-secrets-and-environments.html).

`secrets.yml` is a workflow with two jobs:

| Job | What it does |
| --- | --- |
| `repo-secret` | Reads the repository secret `DEMO_REPO_SECRET` and echoes it, so you can see the log mask it as `***` |
| `staging` | Waits for `repo-secret`, names the environment `staging` (`environment: staging`), reads that environment's secret `DEMO_TOKEN`, echoes it and prints its length |

A `permissions:` block at the top gives each job's `GITHUB_TOKEN` read access to the repository contents and
nothing else.

This lab uses no port: both jobs run on GitHub's runners and only print to the log, so nothing listens on your
laptop or on the runner. The secret values, `open-sesame` and `hunter2`, are dummies. Never put a real password or
token in this lab, and never echo a real secret: masking is a safety net, not a guarantee.

## What you need

- Your fork of `datsabk/course-labs`, cloned, with Actions enabled (see the labs README in the folder above).
- The GitHub CLI, `gh`, logged in (`gh auth status`).
- No other lab workflow in `.github/workflows/`. If `docker-build.yml` from `02-docker-build` is still there,
  remove it first with `git rm .github/workflows/docker-build.yml`, then commit and push.

In the commands below, replace `your-name` with your GitHub user name. Your clone has two remotes, your fork
(`origin`) and `datsabk/course-labs` (`upstream`), so `--repo` tells `gh` which one gets the secret.

## Start

1. Create the environment. On github.com, open your fork, then **Settings**, **Environments**,
   **New environment**. Type `staging` and click **Configure environment**.
2. Store the two dummy secrets, the second one in the `staging` environment:

   ```sh
   gh secret set DEMO_REPO_SECRET --body 'open-sesame' --repo your-name/course-labs
   gh secret set DEMO_TOKEN --env staging --body 'hunter2' --repo your-name/course-labs
   ```

   You should see one line per command, such as `✓ Set Actions secret DEMO_TOKEN for your-name/course-labs`.
3. From the top of your clone, the `course-labs` folder, copy the workflow in, commit and push:

   ```sh
   mkdir -p .github/workflows
   cp ci-cd-and-devops-fundamentals/03-secrets-environments/secrets.yml .github/workflows/
   git add .github/workflows/secrets.yml
   git commit -m "add secrets workflow"
   git push
   ```

## Check that it works

1. Open the **Actions** tab of your fork, then **Secrets and environments** in the left sidebar. You should see a
   run titled `add secrets workflow` with two jobs, `repo-secret` and then `staging`.
2. Open `repo-secret`, then **Use the repository secret**. You should see the line
   `The repository secret is ***`. Click the `Run echo …` line above it to unfold it: under `env:` it shows
   `DEMO_REPO_SECRET: ***`.
3. Open `staging`, then **Use the staging secret**. You should see `The staging token is ***` and
   `It has 7 characters`: the value reached the job, seven characters of `hunter2`, but the log never shows it.
4. In either job, expand **Set up job**, then **GITHUB_TOKEN Permissions**. You should see `Contents: read` and
   `Metadata: read`, and nothing with `write`: that is the `permissions:` block at work.

## Make staging wait for a reviewer

1. Open **Settings**, **Environments**, **staging**. Tick **Required reviewers**, add your own user name and click
   **Save protection rules**.
2. Start a new run without changing any file:

   ```sh
   git commit --allow-empty -m "ask for approval"
   git push
   ```

3. Open the new run. You should see `repo-secret` pass at once while `staging` waits. Click
   **Review deployments**, tick `staging` and click **Approve and deploy**. The job runs and prints `***` as before.
   If you click **Reject** instead, the job fails without ever receiving the secret.

## If it goes wrong

- **`gh secret set` fails with `failed to fetch public key` and `HTTP 404`:** the `staging` environment does not
  exist yet, or `--repo` names another repository. Create the environment first and check the user name.
- **`gh secret set` asks which repository to use:** you left out `--repo`. Pick your fork, not `datsabk/course-labs`.
- **A line ends after `is` and the count is 0:** the job could not see the secret. Check that
  `gh secret list --env staging --repo your-name/course-labs` lists `DEMO_TOKEN`, and that the job still says
  `environment: staging`. A misspelt environment name in the workflow quietly creates a new, empty environment.
- **The `staging` job runs without waiting:** the reviewer rule was not saved, or the job names another environment.
- **No run appears:** the file must be in `.github/workflows/` at the top of the repository, and Actions must be
  enabled in your fork. The workflow runs only on pushes to `main`.

## Stop and clean up

Remove the workflow before you start the next lab, then delete the repository secret:

```sh
git rm .github/workflows/secrets.yml
git commit -m "remove secrets workflow"
git push
gh secret delete DEMO_REPO_SECRET --repo your-name/course-labs
```

You should see no new run for the last push. Then open **Settings**, **Environments** and delete `staging`, which
deletes its secret `DEMO_TOKEN` and its reviewer rule too. Old runs stay in the Actions tab as history.
