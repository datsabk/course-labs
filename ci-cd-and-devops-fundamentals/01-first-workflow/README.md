# 01-first-workflow: your first GitHub Actions workflow

This lab goes with lesson 12 of the course,
[GitHub Actions Basics: Your First Workflow, Hands-On](https://abhishekkothari.in/courses/ci-cd-and-devops-fundamentals/github-actions-basics.html).

`hello.yml` is a workflow with one job, `say-hello`. On every push to your fork, GitHub starts a fresh Ubuntu
virtual machine (a runner), checks out your repository on it, prints a message and lists the repository's files.

This lab uses no port and runs nothing on your laptop except git: the workflow runs on GitHub's runners, and you
read the result in your browser.

## What you need

- Your own fork of `datsabk/course-labs`, cloned to your laptop. The labs README in the folder above shows how
  (`gh repo fork datsabk/course-labs --clone`).
- GitHub Actions enabled in your fork: open the **Actions** tab of your fork on github.com, and if GitHub shows a
  button to enable workflows, click it.
- A terminal with git: macOS, Linux, or Git Bash or WSL 2 on Windows.

## Start

GitHub only runs workflow files that sit in `.github/workflows/` at the top of the repository, so copy `hello.yml`
there. Run these from the top of your clone, the `course-labs` folder:

```sh
mkdir -p .github/workflows
cp ci-cd-and-devops-fundamentals/01-first-workflow/hello.yml .github/workflows/
git add .github/workflows/hello.yml
git commit -m "add workflow"
git push
```

## Check that it works

1. Open your fork on github.com and click the **Actions** tab.
2. In the left sidebar, click **Hello workflow**. You should see a run titled `add workflow` (a push run is named
   after its commit message). After a few seconds it gets a green tick.
3. Open the run, then click the `say-hello` job. You should see these steps, each with a green tick: Set up job,
   Check out the code, Say hello, List the files, Post Check out the code, Complete job.
4. Click **Say hello**. You should see the line `Hello from GitHub Actions` under `Run echo "Hello from GitHub Actions"`.
5. Click **List the files**. You should see the top-level files and folders of your repository, such as
   `README.md` and `ci-cd-and-devops-fundamentals`. They are there only because the checkout step copied them.

## Change it and run it again

Edit `.github/workflows/hello.yml` (the copy, not the original in this folder): change the message in the
`Say hello` step, and add this step at the end, indented like the others:

```yaml
      - name: Print the date
        run: date -u '+%Y-%m-%d %H:%M UTC'
```

Then commit and push:

```sh
git commit -am "change message, print the date"
git push
```

You should see a second run, titled `change message, print the date`. Its Say hello step prints your new message,
and its Print the date step prints the date and time in UTC, such as `2026-11-30 14:05 UTC`.

## If it goes wrong

- **No run appears:** Actions is not enabled in your fork, or the file is not in `.github/workflows/` at the top of
  the repository (check with `git ls-files .github`). The folder name is plural, and the file must end in `.yml`
  or `.yaml`.
- **A red run appears at once, with no job:** GitHub could not read the file. Open the run: it says the run likely
  failed because of a workflow file issue, then names the problem, such as
  `You have an error in your yaml syntax on line 13` (indent with spaces, never tabs) or
  ``No event triggers defined in `on` `` (the `on: push` line is missing).
- **`git push` is rejected with a message ending in ``without `workflow` scope``:** your GitHub login may not
  change workflow files. Run `gh auth refresh --scopes workflow`, then `gh auth setup-git`, and push again.

## Stop and clean up

Remove the workflow before you start the next lab, so each push runs only one workflow:

```sh
git rm .github/workflows/hello.yml
git commit -m "remove hello workflow"
git push
```

You should see no new run for that push: the workflow file is gone, so nothing tells GitHub to run it. Old runs stay
in the Actions tab as history.
