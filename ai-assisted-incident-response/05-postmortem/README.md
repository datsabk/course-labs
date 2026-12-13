# 05-postmortem: draft an incident timeline and postmortem with AI, then review them

Lesson: [AI Incident Timeline and Postmortem Drafts, Reviewed](https://abhishekkothari.in/free-courses/ai-assisted-incident-response/ai-incident-timeline-and-postmortem.html)

After an incident, the record is spread over several places: the alert summaries in `../04-alerts/summaries.log`,
your notes, and the cluster's events. `draft.sh` gathers them into one event list, asks the local model for a
timeline and a postmortem draft, and flags the lines you must check. It changes nothing in the cluster: its only
kubectl command is `get events`.

| File | What it does |
| --- | --- |
| `draft.sh` | `./draft.sh`: runs the four steps below; `./draft.sh --sample` uses the sample incident instead |
| `collect.py` | builds the event list, `out/events.txt`: one line per event, oldest first, with an ID (`E01`, `E02` ...), the UTC time, its source and the redacted text |
| `draft.py` | sends `prompts/timeline.md` or `prompts/postmortem.md` (with `template.md`) and the event list to Ollama, and writes `timeline.md` or `postmortem.md` |
| `review.py` | flags draft lines for your review: times and numbers the event list does not hold, and words that blame a person |
| `note.sh` | `./note.sh "text"`: adds a line to `notes.txt`, stamped with the time now in UTC |
| `template.md` | the postmortem template: Summary, Impact, Causes, Actions |
| `prompts/` | the timeline and postmortem prompts, in the structure of lesson 6's triage prompt |
| `sample/` | an illustrative incident record (the `errors` fault, written in the formats the lab's scripts produce, not recorded from a real run) |

The four steps:

1. **Collect.** `collect.py` takes the newest `FIRING` entry in `../04-alerts/summaries.log` as the incident. It
   keeps what happened from 15 minutes before that alert started firing to 10 minutes after it stopped (or until
   now, if it still fires), from these sources:
   - `alert`: when each alert started and stopped firing (the `startsAt` and `endsAt` of the raw alert)
   - `ai-summary`: the summariser's three lines, a model's guess
   - `ai-triage`: each `../03-triage/triage.sh` run (when it collected evidence, and the model's H1), a guess too.
     `--sample` skips this source, so the sample shows no `ai-triage` count, but a real incident can have one.
   - `note`: the lines of `notes.txt` in this folder that start with a UTC time
   - `k8s`: the Kubernetes events of namespace `shop` that `draft.sh` saves to `out/k8s-events.json`: every
     `Warning`, and every `ScalingReplicaSet`, the event a Deployment writes each time it rolls out a change.
     Other `Normal` events, such as `Killing` (the kubelet stopping a container), are left out on purpose, so the
     `k8s` count can be lower than the number of items in the file: the sample's `sample/k8s-events.json` holds 7,
     and 6 are kept. The API server keeps events for one hour by default, so draft soon after the incident.

   Every text is redacted with `../03-triage/redact.py` (lesson 7) before it is written.
2. **Timeline.** `draft.py timeline` asks the model for one line per event that matters, each with the exact
   time and the event IDs it rests on, and writes `timeline.md`.
3. **Postmortem.** `draft.py postmortem` asks the model to fill in `template.md` from the same event list, and
   writes `postmortem.md`.
4. **Flag.** `review.py` checks both drafts against `out/events.txt` and lists what to look at.

`out/prompt-timeline.txt` and `out/prompt-postmortem.txt` hold exactly what the model read. If `timeline.md` or
`postmortem.md` is already there, perhaps one you reviewed, `draft.py` moves it to `out/old/` before it writes the
new one. Only the last old copy is kept.

## Ports

This lab opens no port of its own. It uses two that the lab setup already runs, both on 127.0.0.1 only: Ollama's
API on port 11434, and the kind cluster's API server on the random port kind chose (for `kubectl get events`).
With `--sample` it needs only Ollama.

## Before you start

You need the lab from `01-lab-setup` (`../01-lab-setup/check.sh` ends with `All checks passed`) and at least one
AI summary in `../04-alerts/summaries.log`, from lesson 13's try-it: `./break.sh errors` in `../04-alerts` with the
summariser running, then `../01-lab-setup/reset.sh` once the summary is in. Without one, use `--sample`.

While an incident runs, write down what you see, run and decide, quoted:

```sh
./note.sh "ran kubectl logs deployment/payment -n shop --tail=20: half the lines are POST /pay 500"
```

You should see `noted: 2026-12-13T14:06:41Z ran kubectl logs ...` with the time now. For something you did
earlier, add the line to `notes.txt` yourself, starting with its UTC time, such as `14:09Z ran ../01-lab-setup/reset.sh`;
a time without a date counts as the alert's day. Lines that do not start with a time are skipped, with a message.

## Start: draft the timeline and postmortem

```sh
cd course-labs/ai-assisted-incident-response/05-postmortem
./draft.sh              # or: ./draft.sh --sample
```

If you see `permission denied`, the script lost its execute bit: run `bash draft.sh` (or `chmod +x *.sh` once).
To use another model, run `MODEL=<name> ./draft.sh` after pulling it with `ollama pull <name>`.

## Check: what you should see

Four steps, each starting with `== step`. For the sample (your times, counts and the model's wording differ; the
model's time is illustrative, and output after step 4 is trimmed):

```text
== step 1/4: collect alerts, summaries, commands and notes into one event list
incident: CheckoutHighErrorRate, firing from 14:04:47Z to 14:11:47Z
events: 18 in out/events.txt (1 ai-summary, 2 alert, 6 k8s, 9 note), 0 values redacted
== step 2/4: ask llama3.2:3b for the timeline (a small model can take a minute)
timeline.md written (llama3.2:3b, 31 s)
== step 3/4: ask llama3.2:3b for the postmortem draft, from template.md
postmortem.md written (llama3.2:3b, 74 s)
== step 4/4: flag lines to review
== review: timeline.md and postmortem.md, against out/events.txt (18 events)
...
```

Then open the files:

- `timeline.md`: a `DRAFT` line, then one line per event, such as `- 14:04:47Z CheckoutHighErrorRate started
  firing: checkout fails 49.62% of orders [E04]`.
- `postmortem.md`: a `DRAFT` line, then the sections `## Summary`, `## Impact`, `## Causes` and `## Actions`, and a
  `## Timeline` line that points to `timeline.md`.
- `out/review.txt`: the flags, each under the draft line it belongs to:

| Flag | What it means | What you do |
| --- | --- | --- |
| `NO SOURCE` | a time, but no event ID in the line | find the event, add its ID, or remove the time |
| `UNKNOWN ID` | an ID that is not in `out/events.txt` | the model invented it: find the right event |
| `TIME DIFFERS` | the time is not the time of the cited event | copy the time from the event |
| `NOT IN RECORD` | a number the event list never holds | find where it came from; a worked-out duration you check by hand |
| `NOT CITED` | events no timeline line cites | add the ones that matter |
| `NO SECTION` | a template heading missing from `postmortem.md` | add the section |
| `BLAME?` | a word that judges a person, such as `forgot` | rewrite the sentence around the system |
| `PERSON?` | a person as the subject, such as `someone` | keep it if it only records a fact; otherwise rewrite it |

A flag is a question, not a verdict, and no flag does not mean correct: read every line against `out/events.txt`.
After each edit, run `python3 review.py` again. When both drafts are right and blameless, delete their `DRAFT` lines.

`FAILED:` lines name the problem: `no ../04-alerts/summaries.log` or `no FIRING entry` means there is no alert
summary yet (do lesson 13's try-it, or use `--sample`); `Ollama is not answering on port 11434` means Ollama is not
running; `Ollama answered 404` means the model is not pulled (`ollama list`). `no Kubernetes events: the cluster did
not answer` is only a warning: the list is made without them. An empty or cut-off draft (the message says
`stopped at num_predict`): run `./draft.sh` again; your reviewed copy waits in `out/old/`.

## Stop: clean up

Nothing keeps running. To remove what the lab wrote:

```sh
rm -rf out timeline.md postmortem.md notes.txt
```

Keep `notes.txt` if you want to add to it during the next incident: `collect.py` only reads the lines inside each
incident's time window. The cluster, the summariser in `../04-alerts` and `summaries.log` are not touched.
