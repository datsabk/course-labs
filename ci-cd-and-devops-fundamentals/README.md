# CI/CD & DevOps Fundamentals: labs

These are the hands-on labs for the free course
[CI/CD & DevOps Fundamentals](https://abhishekkothari.in/courses/ci-cd-and-devops-fundamentals/index.html).
They go with the course's last section, GitHub Actions Lab. Step by step, you build a real pipeline in your own
copy of this repository. You start with a one-step workflow, then test a small sample app and build its Docker
image, use secrets and a protected environment, push the image to GitHub Container Registry and deploy it behind a
manual approval. To finish, you follow one change of your own from your laptop all the way to a running container.
Each folder belongs to one lesson, and that lesson tells you which folder to open and what to try.

The pipelines run on GitHub's own runners, and the "server" you deploy to is a Docker Compose file on your laptop.
You need a free GitHub account, but no cloud account, no credit card and no paid service. Keep your fork public:
GitHub Actions minutes are free for public repositories, public packages on GitHub Container Registry are free, and
environment protection rules (required reviewers) work on public repositories on the Free plan.

## What you need

| Tool | Why | Check that it is installed |
| --- | --- | --- |
| A terminal and git | To get the labs, commit and push | `git --version` |
| A free GitHub account | Your fork of this repository is where the workflows run | Sign in at https://github.com |
| GitHub CLI (`gh`) | To fork the repository, set secrets (`gh secret set`) and open pull requests (`gh pr create`) | `gh --version`, then `gh auth status` to check you are logged in |
| Docker (Docker Desktop on macOS or Windows, Docker Engine on Linux) | To build and run the sample app's image on your laptop, the same way the pipeline does | `docker --version`, then `docker info` to check the daemon is running |
| Docker Compose v2 (the `docker compose` plugin, included with Docker Desktop) | To run the deployed image in `04-deploy` and `05-capstone` | `docker compose version` |
| curl | To check that the running app answers | `curl --version` |
| A text editor | To edit the workflow YAML files | Any editor works; one that shows YAML indentation helps |

Install the GitHub CLI from https://cli.github.com and run `gh auth login` once. Install Docker from
https://docs.docker.com/get-started/get-docker/. Both are free, and package managers such as Homebrew, winget,
Chocolatey or apt have them.

The commands in these labs are written for a bash-style shell, such as Terminal on macOS or Linux. On Windows, use
Git Bash (`git-bash.exe`, which comes with Git for Windows) or a Linux terminal in WSL 2. In WSL 2, install git and
`gh` inside Linux, and turn on Docker Desktop's **Settings > Resources > WSL Integration** for your distribution.
PowerShell is different: it has no `export` (it sets a variable with `$env:NAME = "value"`), and Windows PowerShell
5.1 cannot chain commands with `&&` (PowerShell 7 can), so run them one by one. `04-deploy` and `05-capstone` are the
labs that set variables, and their READMEs give the PowerShell commands for that part.

You do not need to install the sample app's programming language. Its tests run on GitHub's runners in the pipeline,
and on your laptop they run inside Docker. If a lab needs anything else, its own README says so.

## Getting the labs

To read the labs, or to run the local Docker steps, clone the repository:

```sh
git clone https://github.com/datsabk/course-labs.git
cd course-labs/ci-cd-and-devops-fundamentals
ls
```

You should see the numbered lab folders listed below. You can also browse them on GitHub:
https://github.com/datsabk/course-labs/tree/main/ci-cd-and-devops-fundamentals

Workflows only run in a repository you own, so for the GitHub Actions labs, work in your own fork. Fork it once and
clone the fork instead:

```sh
gh repo fork datsabk/course-labs --clone
cd course-labs/ci-cd-and-devops-fundamentals
```

GitHub turns off Actions in a new fork. Open the **Actions** tab of your fork on github.com and click the button that
enables workflows, or your pushes will not start any runs.

## The lab folders

Do them in order. Each lab builds on the one before it, and `05-capstone` uses everything from `01` to `04`.

| Folder | What you build there | Lessons that use it |
| --- | --- | --- |
| `01-first-workflow/` | Your first workflow, `hello.yml`: copied into your fork's `.github/workflows/` folder, run on every push, and read step by step in the Actions tab. Then you change its message and add a step that prints the date | 12. GitHub Actions Basics: Your First Workflow, Hands-On |
| `02-docker-build/` | A small sample app (`app/greeting.py` prints the line in `app/message.txt`) with tests and a Dockerfile, plus `docker-build.yml`, a workflow with a test job and a build job that waits for it (`needs:`). The build job builds the image with Buildx, tags it with the commit SHA, caches layers and runs a smoke test; it pushes nothing (`push: false`), so pull requests never publish. Then you build and run the same image on your laptop | 13. Test and Build a Docker Image with GitHub Actions |
| `03-secrets-environments/` | `secrets.yml`, a workflow that uses a repository secret and a secret from an environment named `staging`, shows them masked as `***` in the log, and grants the `GITHUB_TOKEN` only the access it needs with a `permissions:` block. Then you add yourself as a required reviewer of `staging` and approve the job before it gets its secret | 14. GitHub Actions Secrets and Environments, Hands-On |
| `04-deploy/` | The full pipeline: test, build, push the image to GitHub Container Registry (ghcr.io) with `GITHUB_TOKEN`, deploy to staging, wait for a reviewer, then deploy to production. It has a `concurrency:` group and a smoke test. A Docker Compose file stands in for the server, pulls the image and runs it on your laptop | 15. Deploy with GitHub Actions: Continuous Delivery Lab |
| `05-capstone/` | One change, end to end: a branch, a one-line edit to `app/message.txt`, a pull request with CI checks, a review, a merge, an approval and a deployed container that answers with your new message | 16. From Laptop to Production: The Life of a Code Change |

The lessons are at https://abhishekkothari.in/courses/ci-cd-and-devops-fundamentals/index.html. Lessons 1 to 11
explain DevOps, environments, CI/CD, testing, versioning, registries and safe releases. They need no lab folder:
their try-its are short exercises you can do with git, Docker or a browser.

## How the labs work

Every lab folder has its own `README.md`. It tells you how to start the lab, what you should see when it works, and
how to stop it and clean up. Most labs run on GitHub, so starting one usually means copying its workflow file into
the `.github/workflows/` folder at the top of your fork and pushing:

```sh
cd 01-first-workflow                     # the folder the lesson names
mkdir -p ../../.github/workflows         # workflows live at the top of the repository
cp hello.yml ../../.github/workflows/    # the lab's README names the file to copy
git add ../../.github/workflows/hello.yml
git commit -m "add workflow"
git push                                 # then watch the run in the Actions tab
```

To clean up a GitHub lab, delete the workflow file from `.github/workflows/`, commit and push. The lab's README lists
any secret or environment it asked you to create, so you can delete them under **Settings** in your fork.

The labs that run the app on your laptop use Docker Compose. Start and stop them from the lab's folder:

```sh
docker compose up -d       # start the app in the background
docker compose ps          # check that it is running
curl localhost:8080        # the app answers on port 8080
docker compose down -v     # stop it and remove its containers, network and volumes
```

Some things to know:

- **Localhost only.** Every published port listens on 127.0.0.1 only. The Compose files map ports as
  `"127.0.0.1:8080:8080"`, so the app answers on your laptop but not to other machines on your network. Open it as
  `http://localhost:8080`.
- **Dummy secrets only.** Every password and secret value in these labs is a dummy, such as `hunter2` in
  `03-secrets-environments`. The point is to see GitHub store a secret and mask it in the log, not to protect
  anything real. Never put a real password, token or key in a lab file, a commit or a secret in your fork.
- **No personal access tokens.** The workflows use the `GITHUB_TOKEN` that GitHub creates for every run and throws
  away when the run ends. You do not create a token of your own, and none is stored in this repository.
- **One fork, one lab at a time.** Remove the previous lab's workflow before you copy in the next one. Otherwise
  every push starts several workflows and the Actions tab gets hard to read.
- **Pinned versions.** The workflows pin each action to a version (the `@v…` after its name, as in
  `uses: actions/checkout@v…`), and the Compose files pin image tags. Keep them as they are unless the lab asks you to change one, so what you see matches
  the lesson.

## Troubleshooting

- **Nothing appears in the Actions tab after a push:** check that Actions is enabled for your fork (see "Getting the
  labs"). Check also that the workflow file sits in `.github/workflows/` at the top of the repository, not inside the
  lab folder, and that it has an `on:` trigger.
- **The run fails with a YAML error:** YAML cares about indentation. Use spaces, not tabs, and compare your file with
  the lab's original line by line. The Actions tab shows the line it could not read.
- **`docker info` fails or `docker compose` is not found:** start Docker Desktop (or the Docker service on Linux).
  If `docker compose version` fails but `docker-compose` works, you have the old Compose v1; install Compose v2.
- **`docker compose pull` says the image is denied or not found:** check that the image name Compose pulls uses
  your own GitHub user name in lowercase (`docker compose config --images` prints it; the lab's README shows how to
  set it). If the package page on GitHub shows it as private, the lab's README shows how to make it public.
- **Port 8080 is already in use:** another program is using it. Stop that program, or change the host side of the
  port mapping to `"127.0.0.1:8081:8080"` and open `http://localhost:8081`.
- **The deploy job waits and never runs:** that is the approval gate working. Open the run, click **Review
  deployments**, choose the environment and approve it. You must be listed as a required reviewer of that
  environment under **Settings > Environments**.
