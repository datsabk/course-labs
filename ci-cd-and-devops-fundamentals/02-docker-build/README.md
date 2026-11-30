# 02-docker-build: test, then build a Docker image

This lab goes with lesson 13 of the course,
[Test and Build a Docker Image with GitHub Actions](https://abhishekkothari.in/courses/ci-cd-and-devops-fundamentals/docker-image-with-github-actions.html).

It holds a small sample app and a workflow that checks it before packing it:

| File | What it is |
| --- | --- |
| `app/greeting.py` | The app: prints the greeting stored in `app/message.txt`, then exits |
| `app/message.txt` | The greeting, one line: `Hello from the sample app` |
| `tests/test_greeting.py` | Three unit tests, run with Python's built-in `unittest` (nothing to install) |
| `Dockerfile` | Builds the image `sample-app` on `python:3.12-slim` |
| `docker-build.yml` | The workflow: a `test` job, then a `build` job that waits for it with `needs: test` |

The `build` job sets up Docker Buildx, builds the image with `docker/build-push-action`, tags it with the commit
SHA (`sample-app:<sha>`), caches its layers in the GitHub Actions cache, and runs it once as a smoke test. It
pushes nothing (`push: false`): the image stays on the runner and is thrown away when the job ends. Publishing to
a registry comes in `04-deploy`.

This lab uses no port: the app prints one line and exits, so nothing listens on your laptop or on the runner.

## What you need

- Your fork of `datsabk/course-labs`, cloned, with Actions enabled (see the labs README in the folder above).
- No other lab workflow in `.github/workflows/`. If `hello.yml` from `01-first-workflow` is still there, remove it
  first with `git rm .github/workflows/hello.yml`.
- Docker, for the part on your laptop: `docker info` should print details of the running daemon.

## Start

From the top of your clone, the `course-labs` folder, copy the workflow in, commit and push:

```sh
mkdir -p .github/workflows
cp ci-cd-and-devops-fundamentals/02-docker-build/docker-build.yml .github/workflows/
git add .github/workflows/docker-build.yml
git commit -m "add test and build workflow"
git push
```

## Check that it works

1. Open your fork on github.com, click the **Actions** tab, then **Test and build** in the left sidebar. You
   should see a run titled `add test and build workflow`.
2. Open it. The graph shows two jobs, `test` and `build`, joined by a line: `build` starts only after `test`
   passes. After a minute or two both have a green tick.
3. Click `test`, then the **Run the tests** step. You should see three lines ending in `... ok`, then
   `Ran 3 tests in` a fraction of a second, and `OK`.
4. Click `build`, then **Build the image**. You should see the Dockerfile's steps, `[1/4] FROM` to
   `[4/4] COPY app/ app/`.
5. Click **Smoke test the image**. You should see `Running sample-app:` followed by the 40-character commit SHA,
   then `Hello from the sample app`.

## See the gate hold

Open `app/message.txt` in your editor and add a second line, any text. Save, then commit and push:

```sh
git commit -am "break the one-line rule"
git push
```

You should see the new run's `test` job fail: its log shows `FAIL: test_shipped_message_is_one_line`, then
`FAILED (failures=1)`. The `build` job never starts; GitHub marks it skipped, so no image is built from code that
failed its tests. Undo the change and push again:

```sh
git revert --no-edit HEAD
git push
```

## See the layer cache

Change the text in `app/message.txt` (keep it to one line), then commit and push:

```sh
git commit -am "change the greeting"
git push
```

In the new run's **Build the image** log you should see `CACHED` under the steps that did not change,
`[2/4] WORKDIR /opt/sample-app` and `[3/4] COPY tests/ tests/`, while `[4/4] COPY app/ app/` runs again. The
smoke test prints your new greeting. The layers come from the GitHub Actions cache: your fork's **Actions** tab
lists them under **Management**, **Caches**.

## Build and run it on your laptop

From the top of your clone, go into this folder, build the image with the same Dockerfile and run it:

```sh
cd ci-cd-and-devops-fundamentals/02-docker-build
docker build -t sample-app:local .
docker run --rm sample-app:local
```

You should see the same greeting the smoke test printed in the Actions log. Run the tests with the same command
as the `test` job, inside the image, so you need no Python on your laptop:

```sh
docker run --rm sample-app:local python -m unittest discover -s tests -v
```

You should see the same three `... ok` lines and `OK`.

## If it goes wrong

- **No run appears:** the file must be in `.github/workflows/` at the top of the repository, and Actions must be
  enabled in your fork. The workflow runs on pushes to `main` and on pull requests; a push to another branch
  without a pull request starts nothing.
- **The test job fails with `Start directory is not importable: 'tests'` or `No module named 'app'`:** the tests ran
  from the wrong folder.
  Keep the step's `working-directory:` line, and run the tests from `02-docker-build` on your laptop.
- **The build step fails saying a path or the Dockerfile was not found:** the `context:` path must match this
  folder's path in your fork, `ci-cd-and-devops-fundamentals/02-docker-build`.
- **`docker build` on your laptop says it `requires exactly 1 argument`:** you left out the final dot, the build
  context.
- **`Cannot connect to the Docker daemon`:** start Docker Desktop or the Docker service, then try again.

## Stop and clean up

Remove the workflow before you start the next lab, and delete the image on your laptop:

```sh
git rm .github/workflows/docker-build.yml
git commit -m "remove test and build workflow"
git push
docker image rm sample-app:local
```

You should see no new run for the last push. The cache entries stay until GitHub removes them after 7 days unused;
to delete them now, click the trash icon beside each one under **Actions**, **Management**, **Caches**.
