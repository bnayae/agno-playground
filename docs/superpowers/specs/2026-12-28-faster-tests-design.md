# Faster tests: design

Status: approved by the owner on 2026-12-28. Checked once against the code by a
reviewer. The plan is `docs/superpowers/plans/2026-12-28-faster-tests.md`.

## Why

The last run of `verify-m1.sh` to `verify-m8.sh` took 46 minutes. Almost all of it was the real
model on the CPU. The owner wants to waste less time on tests and still trust the result.

## What the owner decided

- Until the end, no test run takes more than 15 minutes.
- Once, at the very end, a full run of about 40 minutes is fine.
- Heavy parts without state, such as the model, serve several branches. Only the light part, the
  app, is separate for each branch.
- Ollama on the Mac's GPU for our own work. Readers choose where the model runs.
- Approach B below, with the app as a local process for each branch.

## Goals

- Test the logic of the app without a model, with the same result each time.
- Prove everything that m3 to m8 prove with three evaluations, not eight. The evals of m7 keep
  their own team run.
- Let two branches test at the same time without seeing each other's data.

## Not goals

- Better or larger models. Changes to the app's prompts, or to its behaviour in the cluster.
- Tests on a remote CI server.

## What would make this a failure

- A run that did not finish, or did not test something, looks like a pass.
- The fast tests pass because the fakes hide a real problem with agno or Postgres.
- A branch run changes the demo database, the demo's settings, or `agno-demo` in the cluster.

## Approaches

- **A. Only share the live runs.** Least work, but each check of the logic still needs the model.
- **B. Scripted model replies, and shared live runs.** Chosen. A small fake Ollama server gives the
  replies. The logic is tested fast, and a few
  live runs test the model. Cost: new tests to write.
- **C. Replay recorded Ollama answers.** Also tests the HTTP calls, but the recordings go out of
  date when a prompt changes. Not chosen.
- **A namespace for each branch** was also considered. It needs an image build for each branch and
  a weaker safety rule in `scripts/preflight.sh`. A local process needs neither.

## The three levels

| Level | Command | When | Needs | Limit |
| --- | --- | --- | --- | --- |
| Fast | `make test-fast` | every change | Postgres only | 3 min |
| Branch | `make test-branch` | end of a branch | Ollama, Postgres, internet | 15 min |
| Full | `make verify` | once, at the very end | the whole cluster | about 40 min |

The limits are targets, not measurements, except where this text says "measured". The plan starts by measuring them.

Measured on 2026-12-28 and 2026-12-29, on a Mac with 10 cores and 11.7 GiB for Docker:

| Command | Time | Note |
| --- | --- | --- |
| `make test-fast` | 39 to 59 s | |
| `make test-branch`, models in the pod | 267 to 362 s | one run took 740 s, because the Mac slept |
| `make test-branch`, models on the GPU | 78 s | one run |
| `make verify` | 872 s | m0 62, m1 40, m2 17, chain 502, m5 2, m6 10, m7 207 |

### Fast

Three jobs run at the same time: `make check`, `scripts/check-docs.sh all`, and the new wiring
tests. The command fails when one of them fails, and it prints the output of the failed job.
Measured on 2026-12-27: `make check` and the docs checks together finish in about a minute.

The wiring tests are in `tests/wiring/`. They have the pytest marker `wiring`, and plain
`make check` leaves them out, so `make check` still needs no cluster. They use:

- **Real:** the whole app as `main.py` builds it, agno, agno's Ollama client, and Postgres with
  pgvector.
- **Fake:** Ollama, Yahoo and web search. The fake Ollama is a small HTTP server that the tests
  start, and `OLLAMA_HOST` points to it. It gives fixed replies, tool calls and vectors, chosen by
  who asks (Classifier, Leader, each Analyst, Writer). An unexpected request fails the test.

This is why the fake is a server and not a scripted model object: `build_app` builds its team and
the Guarded Analyst itself. A test that builds its own team would still pass when the app stops
connecting recall or learnings. The server also gives real `Ollama.invoke` spans, so the trace
queries of the live checks can be tested too. It holds written replies, not recordings, so a
changed prompt does not make it out of date.

agno's tracing is set once for each process, so the wiring tests run in their own pytest process,
with one new database for the whole process. Each test uses its own random word in its notes.

| Test | Replaces the logic part of |
| --- | --- |
| An evaluation pauses, shows on the review page, is saved after approval, and a second approval gives 409 | m6 `review` |
| The trace in Postgres has the workflow, step, team and Analyst spans; the team session is stored | m3 `delegation`, `team_session`, m4 `workflow` |
| In `digest` mode, a note on run 1 is in the Market Analyst's prompt on run 2 | m4 `digest_in_trace` |
| A note reaches another company of the same sector in `<references>`; a note of another sector does not | m5 `recall` |
| In `learning` mode, the note is in `<relevant_learnings>` and there is no digest | m8 `learning_in_trace` |
| The Guarded Analyst pauses before its tool call and finishes after confirmation | m6 `confirm` |

When Postgres cannot be reached, the wiring tests **fail**. They are never skipped without a word.

### Branch

One command starts the app of the branch on this machine and runs two evaluations on
`qwen3:1.7b`. One script, `scripts/verify-chain.sh`, holds the checks:

1. **NVDA:** valid Scorecard, at least one Analyst called, session stored, steps in the trace.
   The run pauses, is approved, and is saved. A second approval gives 409. Then the script saves
   two market notes. It stores a marked copy of the first note under every sector, and moves the
   second one to a sector that does not exist.
2. **AMD:** the first note is in the Market Analyst's digest. The copy for the sector of this run is
   in the `<references>` of at least one Analyst. No copy for another sector, and not the moved
   note, is in any `<references>`.

Before the first evaluation the script calls `/profile` once, because the first Classifier call
after a start often times out.

After 15 minutes the script stops the app. Each check that did not run is printed as
`NOT RUN <name>: <reason>`. The last line says one of three things:

| Result | Exit code | Meaning |
| --- | --- | --- |
| `PASSED` | 0 | every check passed |
| `FAILED` | 1 | at least one check failed |
| `INCOMPLETE` | 3 | nothing failed, but at least one check did not run |

`make` turns every code that is not 0 into 2, so a program that needs the code calls the script
itself. A person may continue after `INCOMPLETE` when the reason is the model's choice (below),
because the wiring tests prove that logic, and the full run must still pass.

An evaluation usually took 2 to 4 minutes on `qwen3:1.7b` (measured on 2026-12-24). The slowest took 22 minutes, on a busy machine. A busy machine can therefore end this run at the limit. That is
"not finished", not a failure of the code. The script prints the load average at the start and at
the end, so the reader can tell the two apart.

**Known variation.** The note needs a `market` score in evaluation 1, and the digest check needs the
Market Analyst in evaluation 2. The model decides both. When it decides otherwise, the check prints
`NOT RUN <name>: <reason>`, not `FAIL`, because the wiring tests already prove the logic. The full
run keeps today's rule and prints `FAIL`.

**Recall does not depend on the Classifier** (changed on 2026-12-29, approved by the owner). The
first version needed NVDA and AMD in one sector. In 8 of 13 live runs the Classifier gave them
different ones, and the full run failed with no fault in the code. Now the note is there for every
sector, so the check works for each choice of the Classifier. Two details keep it honest:

- Each copy names its sector in its text. Recall returns only three notes, so three equal copies
  could hide a filter that does not work. A copy for another sector in a prompt is a `FAIL`.
- The text of both notes is close to the tasks of the Analysts. The four notes of a reader in
  `technology` kept a short test note out of the three nearest in 9 of 45 simulated runs. With the
  longer text it was among them in 45 of 45.

### Full

`make verify` keeps its name. m3 to m8 share one chain of three evaluations in the cluster:

1. and 2. As in the branch run, but in the real pod.
3. **NVDA in `learning` mode:** the note of evaluation 1 is in `<relevant_learnings>` of the Market
   Analyst, and there is no digest. No new note is needed: the app saves each note as a learning in
   both modes (`main.py`).

It also runs m0, m1, m2, `models` of m5, the tool confirmation of m6 and the evals of m7 as today.
The evals took 7 minutes in the last run. In m0, `make up` sets the model of
`deploy/base/app.yaml`, so the script sets `qwen3:1.7b` after m0, and checks the model before each part. This mistake made a whole test run invalid on 2026-12-24. At the end, the
script puts back the settings that it found, also after Ctrl-C. It always runs with
`model-server` set to `cluster`, and then restores the reader's choice.

The chain keeps these details of today's scripts, in the branch run too where they apply:

- `status` is `paused`, the review page answers 200, and there is no saved row before approval.
- The feedback row has the right run, dimension, rating and note, and there is exactly one
  learning for each note.
- The pod uses the demo database, so the full run deletes its own notes from the three tables, as
  `verify-m8.sh` does today.

One thing moves to the fast level only: feedback that is saved while the app is in `learning` mode.

`verify-m0.sh` to `verify-m8.sh` stay, because lessons use them. They still work one by one.

## Several branches at the same time

| Part | Shared or separate |
| --- | --- |
| Ollama | shared, in the cluster or on the machine |
| The Postgres server, the Aspire dashboard | shared, in the cluster |
| The app | separate: a local process, started from the branch's folder |
| Data | separate: one new database for each run |

- **Address of the parts:** the app already reads `OLLAMA_HOST`, `DB_HOST`, `DB_PORT`,
  `POSTGRES_DB` and `OTEL_EXPORTER_OTLP_ENDPOINT`. The script sets `AGNO_TELEMETRY=false` too. The script opens its own port-forwards on free ports. It never uses 5432, 7777 or 11434.
- **Database:** `test_<8 random letters>`, created with the `vector` extension and deleted at the
  end. The script only deletes a database that it created itself in this run. A new database also
  means that notes of earlier runs cannot change the result, so a branch run needs no clean-up SQL.
- **One live run at a time:** Ollama answers one request at a time. A lock file outside the
  repository makes a second branch wait. The wait does not count in the 15 minutes, and the script
  prints that it waits. A lock whose process is gone is ignored.
- **Fast tests need no lock.** They do not use Ollama.
- **Folders:** two branches at the same time need two git worktrees.

## What the branch run does not test

The Docker image, the Kubernetes files, sign-in, and the port-forwards of `make ports`. Only the
full run tests these. A branch that changes `Dockerfile` or `deploy/` also needs `make app` and
`verify-m1.sh`.

## Where the model runs: a choice for each reader

The owner decided (2026-12-28): use Ollama on the Mac's GPU for our own work, and let every reader
of this public repository choose the option that fits the hardware.

| Option | Where Ollama runs | Good for |
| --- | --- | --- |
| `cluster` (default) | In the pod, on the CPU | Every machine with enough memory for Docker. Nothing else to install. The lessons describe this option. |
| `host` | Directly on the reader's machine | A Mac with Apple silicon, or a PC with a GPU that Ollama supports. Also a machine where Docker has little memory, because the pod's 6 GiB are not needed. |

- **One command:** `make model-server M=cluster|host`, in the style of `make feedback-mode`. It
  saves the choice in a file that git ignores, so a later `make up` keeps it. Without the file,
  everything works as it does today.
- **What `host` changes:** the app gets `OLLAMA_HOST=http://host.docker.internal:11434` and the
  model `qwen3:1.7b`. The deployed `qwen3:0.6b` was only chosen because Docker had too little
  memory. The Ollama pod and its pull job are not deployed, and its volume stays.
- **How:** a second kustomize folder, `deploy/host/`, on top of `deploy/base/`. A patch after
  `make up` is not enough, because the next `make up` puts the old values back.
- **The same context length everywhere:** the app sends `num_ctx` 8192 itself. Today only the pod
  sets it. Ollama on a reader's machine picks its own value, often 4096, and the prompts of the
  demo do not fit in that. This is the one change in the app, and the pod behaves as before.
- **What the reader does:** install and start Ollama. The command checks that it answers and tells
  the reader what to do when it does not. It never installs or starts Ollama itself.
- **Models:** the list in `deploy/base/models.env`, with the same short names. The command shows
  the size and asks before it downloads. It never replaces a model that the reader already has
  under the same name: it uses that model and says so.
- **Going back to `cluster`** needs a download only when the pod has no models yet.
- **Security:** Ollama must keep listening on `127.0.0.1` only. The command and the pages never tell
  a reader to use `0.0.0.0`, because that opens the server to the local network.
- **Scripts:** `make up`, `make pull-models`, `make ports`, `verify-m0.sh` and `verify-m5.sh` talk to
  the pod today. They must work with both options. In `host` mode `make ports` does not forward 11434.
- **Test of this option:** `scripts/verify-model-server.sh` checks, in the cluster, that the app's pod
  reaches Ollama on the machine, that the models are there, and that one evaluation finishes. It
  runs when `deploy/` or the model settings change, and has the same 15-minute limit. The branch
  run uses the chosen option, but its app is a local process, so it does not prove this path. The
  full run tests `cluster`, the default for readers.
- **Pages:** `start/setup` gets a table that helps readers choose. `how-to/run-on-a-small-machine`,
  `how-to/switch-a-model`, the README and a new decision record, which extends ADR 0001, explain
  the option. Pages with commands for the Ollama pod get a short note for `host`: lessons 0 and 5,
  `reference/endpoints` and `start/the-whole-run`.

**Measure first.** These points were open. The results are below:

1. How fast one evaluation is on the GPU of the owner's Mac (M1 Pro, 32 GB).
2. That a pod reaches Ollama on `127.0.0.1` of the Mac through `host.docker.internal`. The source
   of Ollama 0.40.25 accepts that host name.
3. That the answers are as good as on the pod: the Leader calls Analysts, and tool calls work.

**Results (2026-12-28, M1 Pro with 32 GB, Ollama 0.40.25).** The app ran as a local process with
`qwen3:1.7b`, one run for each company:

| Ollama | NVDA | AMD | `ollama ps` | Analysts called | Model calls, both runs | Error spans |
| --- | --- | --- | --- | --- | --- | --- |
| On the Mac | 47 s | 23 s | 100% GPU, context 8192 | 3 and 3 | 30 | 0 |
| In the pod | 187 s | 110 s | 100% CPU, context 8192 | 3 and 3 | 30 | 0 |

- The Mac was about 4 times faster. The load average was above the planned 15 at the start of three
  of the four runs: 19 for AMD on the Mac, 25 and 183 in the pod. So the exact factor is not certain.
- The app pod got HTTP 200 from Ollama on `127.0.0.1` of the Mac through `host.docker.internal`.
- Both called the News, Market and Sentiment Analysts. Tool calls worked. Some web searches found
  nothing, on both sides.
- `ollama pull` of three of the four models failed with `http: no Location header in response`.
  Hugging Face now sends small files without a redirect, and Ollama does not accept that
  (ollama issue 20912, open). Fetching these small files by their hash first solves it.

Measured on one Mac only. For Windows and Linux the pages say that we did not test the option,
until someone does. On Linux without Docker Desktop, `host.docker.internal` may not exist.

## Order of work

1. Send `num_ctx` from the app, then measure Ollama on the Mac's GPU.
2. `make model-server`, and its pages.
3. Wiring tests and `make test-fast`.
4. `verify-chain.sh` and `make test-branch`.
5. The chain in `make verify`.
6. `CHANGELOG.md`, `README.md`, `docs/design.md` and the page `reference/make-targets`.

Start after the lesson videos are done, because they use the cluster and the working folder.

## Calls made here, for the owner to check

- The fake is a server, not scripted model objects.
- `INCOMPLETE` lets a person continue when only the model's choice stopped a check.
- The app sends `num_ctx` 8192.
- `host` uses `qwen3:1.7b`, and never replaces a reader's own model.

## Left to the builder

File names inside `tests/wiring/`, the format of the output, how the lock is made, and how the
three jobs of `make test-fast` run at the same time.
