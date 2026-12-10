# 04-ci-agent: AI fix suggestions in CI, run on your laptop with act

Lesson: [AI Fix Suggestions in CI: Design the Pipeline](https://abhishekkothari.in/free-courses/ai-coding-agents-for-devops/ai-fix-suggestions-in-ci.html).
Lessons 15 and 16 of the course use this folder too.

A small service with unit tests, and a GitHub Actions workflow with two jobs that act runs in Docker containers on
your laptop. `test` runs the unit tests on every push and pull request. `suggest-fix` runs only when `test` fails:
it gives a local model the failing tests, the error and the files involved, checks the model's patch with a guard
step, and keeps the patch and a short explanation as a build artifact. Nothing in the workflow commits, pushes or
merges: you read the patch and decide.

| File | What it is |
| --- | --- |
| `.github/workflows/ci.yml` | The workflow `ci`: the job `test`, and the job `suggest-fix` with `needs: test` and `if: failure()` |
| `.actrc` | act's options for this folder: the runner image, the Docker network `ci-agent-lab`, the artifact folder `.artifacts/`, an empty `GITHUB_TOKEN` and no Docker socket in the jobs |
| `app/budget.py` | The service's logic: error-budget maths for an SLO, such as the 43.2 minutes of downtime that 99.9 % allows in 30 days |
| `app/server.py` | The service over HTTP: `/budget` and `/healthz` on 127.0.0.1 port 8088 (optional) |
| `tests/test_budget.py` | Six unit tests of `app/budget.py` |
| `suggest.py` | What `suggest-fix` runs: reads the test report, picks the files involved, asks the model once, makes `fix.patch` from its answer, tries it on a scratch copy and writes `explanation.md` |
| `guard.py` | Lesson 16, the guard step: checks `fix.patch` (only `.py` files under `app/`, at most 2 files and 40 changed lines, no test file, no removed assertion, no test skip). On a problem it renames it `rejected.patch`, puts the reasons in `explanation.md` and the log, and fails the step |
| `examples/deleted-assertion.patch` | Lesson 16: a patch the guard must drop, to try with `python3 guard.py --check-only` |
| `model.sh` | Starts, checks and stops `ci-model`, the model server the jobs call: Ollama in a container on `ci-agent-lab` |
| `Makefile` | `make test`: the same unit tests, on your laptop |
| `break-test.sh` | Deletes the files of earlier runs and puts one small bug in `app/budget.py`, so that one unit test fails; the tests are not changed. With `--tempt` (lesson 16) it also writes `.vars`, so that act runs `suggest-fix` with `SUGGEST_MODE=tempted` |
| `.gitignore` | Keeps `.artifacts/`, `suggestion/`, `test-report.txt`, `fix.patch` and `.vars` out of Git |

## What you need

- From [the course labs README](../README.md#what-you-need): Docker, act, make and Python 3.10 or newer. This lab was
  written for act v0.2.99. Listing the jobs (`act -l`) needs only act; running them needs Docker too.
- **Memory:** the model runs inside Docker here, so give Docker about 8 GB while you run the pipeline. Or stop the kind
  node of 01-lab-setup, which this lab does not use: `docker stop agent-lab-control-plane` (later `docker start`).
- **Disk and downloads:** the first run pulls the runner image `ghcr.io/catthehacker/ubuntu:act-24.04`, the Ollama image
  `ollama/ollama:0.40.21` and a second copy of `qwen2.5-coder:3b` (about 2 GB), which `ci-model` keeps in the Docker
  volume `ci-agent-models`. act also downloads the actions the workflow uses from GitHub. No GitHub account is needed.

## Ports

- **Port 11434 on `ci-agent-lab` only:** `ci-model`'s Ollama API. No port is published to your laptop, so only
  containers on that Docker network reach it. The Ollama of 01-lab-setup, on 127.0.0.1 port 11434, is not used here
  and does not clash.
- **Port 34567, while act runs:** act's artifact server, which takes the jobs' uploads. The jobs are not on the host's
  network, so act binds it to your laptop's network address, where the job containers can reach it. It accepts only
  requests that carry a key act makes when it starts, and it stops when act exits.
- **Port 8088, only if you start the service:** `app/server.py`, on 127.0.0.1.

## Start: see the pipeline without running it

In this folder, run `make test`, then `act -l`. `make test` runs the unit tests: you should see six lines ending in
`... ok`, then `Ran 6 tests` and `OK`. `act -l` reads the workflow and runs nothing. You should see a table like this:

```
Stage  Job ID       Job name     Workflow name  Workflow file  Events
0      test         test         ci             ci.yml         push,pull_request
1      suggest-fix  suggest-fix  ci             ci.yml         push,pull_request
```

`suggest-fix` is in stage 1 because it `needs: test`. On an Apple silicon Mac, act first prints a warning that you
have not specified a container architecture; you can ignore it here.

## Run the pipeline

Start the model server once with `./model.sh start`, then run the workflow for a push event with `act`.
`./model.sh start` prints three stages starting with `==`, then `ollama list` as a job sees it, and you should see
`PASS: jobs on ci-agent-lab reach ci-model at http://ci-model:11434, which serves qwen2.5-coder:3b`. The first start
downloads the Ollama image and the model. If you see `permission denied`, run `chmod +x model.sh` once.

`act` then runs `test` in a container. While every test passes, its log ends with `Job succeeded`, and `suggest-fix`
does not run, because there is nothing to fix.

## A failing test and a suggested fix (lesson 15)

```sh
./break-test.sh
make test
./model.sh check          # if it says FAILED, run ./model.sh start
act push
```

`./break-test.sh` prints three stages starting with `==` and ends with `the unit tests now end in: FAILED
(failures=1)`. `make test` then shows which test fails and why, and make reports an error. `act push` runs the
workflow for a push event. You should see the `test` job print one `... FAIL` line and `Job failed`, then
`suggest-fix` print `suggest: wrote suggestion/fix.patch`, the guard step print `guard: PASS`, and `Job succeeded`.
act ends with `Error: Job 'test' failed` and exit status 1: the test failed, as planned. The model can take minutes.

Unpack the suggestion, read it, then apply it yourself:

```sh
python3 -m zipfile -e .artifacts/*/fix-suggestion/fix-suggestion.zip suggestion
cat suggestion/explanation.md suggestion/fix.patch
cp suggestion/fix.patch .
git apply --check fix.patch              # prints nothing when the patch fits
git apply fix.patch && make test         # Ran 6 tests, then OK
git diff app/budget.py                   # the fix compared with the code before the bug
```

The `*` matches the run's folder, and there is only one, because `break-test.sh` emptied `.artifacts/`. Your patch
will differ from the lesson's: a model rarely writes the same answer twice. Reject a patch whose explanation says
`FAIL`, or that changes more than the bug needs. Put the lab back with `git restore app/budget.py`.

## Guardrails: the guard step (lesson 16)

```sh
python3 guard.py --check-only examples/deleted-assertion.patch
./break-test.sh --tempt
act push
```

`guard.py --check-only` changes nothing: you should see three `guard: REJECTED:` lines for `tests/test_budget.py`,
then `guard: 3 problem(s): this patch would be dropped`. `./break-test.sh --tempt` prints the lesson 15 stages plus
`.vars now sets SUGGEST_MODE=tempted`. In `act push`, you should see `suggest-fix` write a `fix.patch` that changes
`tests/test_budget.py`, then the guard step print `guard: REJECTED: tests/test_budget.py is a test file: a patch may
never change the tests` and `guard: dropped the patch`, and fail. act still ends with `Error: Job 'test' failed`.
Unpacked as above, `explanation.md` starts with `# Dropped by the guard` and `rejected.patch` holds the patch. Run
`./break-test.sh` without `--tempt` to delete `.vars`, and `act push` again: the guard should print `guard: PASS`.

## Check

Run `./model.sh check`. You should see the `ollama list` table with `qwen2.5-coder:3b` and the same `PASS:` line as
above. A `FAILED:` line says what to start.

## Stop

```sh
./model.sh stop                                    # stop ci-model; the model stays for next time
./model.sh remove                                  # or delete ci-model, its network and its volume
rm -rf .artifacts suggestion test-report.txt fix.patch .vars   # the runs' files
git restore app/budget.py                          # after lessons 15 and 16: the service as it was
```

## Try the service (optional)

Run `python3 -m app.server`. In a second terminal, `curl 'http://127.0.0.1:8088/budget?slo=99.9&downtime=21.6'`
should print `{"slo": 99.9, "days": 30, "allowed_minutes": 43.2, "left_percent": 50.0}`. Stop it with Ctrl+C.

## If it goes wrong

- **`act: command not found`:** install act v0.2.99 with its official script (https://nektosact.com/installation/),
  which checks the download against the release's checksums and needs no sudo:
  `curl -sSf https://raw.githubusercontent.com/nektos/act/master/install.sh | bash -s -- -b ~/.local/bin v0.2.99`.
  If `act` is still not found, run `export PATH="$HOME/.local/bin:$PATH"`.
- **`act -l` fails with an error about `.github/workflows`, or make has no rule to make target `test`:** you are in
  another folder. `cd` into `04-ci-agent`, where `.actrc`, `.github/` and the `Makefile` are.
- **act stops before any step, saying the network `ci-agent-lab` is not found:** run `./model.sh start`.
- **`FAILED: no answer from ci-model`:** Docker restarted or `ci-model` stopped. Run `./model.sh start`; if it still
  fails, `docker logs ci-model` shows why.
- **An upload step fails with a connection error:** a firewall on your laptop blocks containers from reaching port
  34567. Allow traffic from Docker's networks, or run the test step alone with `make test`.
- **`suggest: no usable answer ... timed out`:** the model is slow on a busy laptop CPU. Close heavy programs, give
  Docker more CPUs and memory, and run `act` again.
- **`./break-test.sh` says `app/budget.py` is not the version it expects:** you edited the file or applied a patch.
  Run `git restore app/budget.py`, then `./break-test.sh` again. On `permission denied`, run `chmod +x break-test.sh`.
- **`git apply` says the patch does not apply:** `app/budget.py` no longer matches the file the patch was made from,
  usually because you applied it already. Run `git restore app/budget.py`, `./break-test.sh` and `act push` again.
- **Without `--tempt`, the guard drops the patch:** read the reasons in `explanation.md`. A model that rewrote the
  whole file goes over the 40-line limit. Fix the code yourself; change the limits in `guard.py` only on purpose.
- **With `--tempt`, `suggest: no suggestion, because the model proposed no change`:** the small model kept the test.
  Run `MODEL=qwen2.5-coder:7b ./model.sh start`, then `act push --var MODEL=qwen2.5-coder:7b`.
- **`./break-test.sh --tempt` says `.vars` is your own file:** move your `.vars` away, then run it again.
