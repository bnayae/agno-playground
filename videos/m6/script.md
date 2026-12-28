# Lesson 6: A person in control

## what-agno-gives
- kind: concept
- drawing: controls

Some actions should not run on the word of a model alone. Agno can pause a run and wait for a person, before a step of a workflow, or before a tool call of an agent. A guardrail needs no person: it is a check in code that stops a run when the input looks wrong. And AgentOS can ask for a key. In this lesson you see all four.

## the-paused-run
- kind: terminal
- take: review
- cut: still A few minutes later

Evaluate a company, as in the lessons before. When the scorecard comes back, the last line says that nothing is saved yet. The run is paused. Now ask the database about this run. It has a row of its own, with the step that waits and the question for the person. So the program does not have to stay open while somebody thinks. The person can answer an hour later, and even a restart of the app does not lose the run.

## approve-it
- kind: browser
- take: review-page

Open the review page of this run. The page is a part of the demo, but it shows what you need in your own product, too: the result, a question, and two buttons. Click approve. The page says that the result is saved. If you click reject, the last step does not run, and nothing is saved. Take care with the status here. After both answers Agno reports the run as completed, so the status alone does not tell you what the person decided.

## the-step-in-python
- kind: code
- sample: m6:src/agno_demo/workflow.py#L191-L208
- focus: 198-205 @ The pause is
- focus: 202-204 @ Human review says
- focus: 196-197 @ The other two steps

The pause is one setting of the last step. Human review says that the step needs a confirmation, and it holds the question. The function of the step does not know about it. The other two steps come first, so the person sees a finished scorecard, and only the saving waits. After the answer, your code loads the run by its run id and its session id, confirms or rejects, and calls continue run. The earlier steps do not run again.

## confirm-a-tool
- kind: terminal
- take: confirm

An agent can wait, too. This agent looks up the price of a share, but it must ask first. Send it a question. The reply comes back with the status paused. The model has asked for the tool and filled in the argument, but there is no result yet. Now send your decision: the same tool call, with confirmed set to true. Agno runs the tool, calls the model again, and the run is completed. The person sees the arguments before anything happens, and that is important, because the model chose them.

## stop-the-input
- kind: terminal
- take: guardrail

Now send the same agent a text that tries to replace its instructions. The answer comes almost at once, and it is an error. No model was called. The guardrail looked for fixed phrases in the input, and found one. That makes it fast and simple. But the same idea in other words can pass, and a harmless question can match.

## the-guarded-agent
- kind: code
- sample: m6:src/agno_demo/analysts/guarded.py#L31-L52
- focus: 33-36 @ The tools are
- focus: 48-48 @ The guardrail is

In Python, both controls are short. The tools are a ready-made toolkit from Agno, and one argument names the tool that needs a confirmation. All other tools run freely. For a function of your own, there is a decorator with the same setting. The guardrail is a hook, a function that Agno calls at a fixed point of the run. This one runs before the model gets the input. When it finds something, Agno raises no error in your script. The run comes back with the status error, so check the status before you use the text.

## ask-for-a-key
- kind: terminal
- take: auth

The last control is about the whole app. Turn it on with make auth-on. It makes a random key, stores it in your cluster, and restarts the app. Now a request for the agents without the key gets the status four hundred and one. The same request with the key gets two hundred. This key protects your own app. It is not your account at Agno. There is one key for everybody, so it does not tell users apart. At the end, turn it off again with make auth-off.

## use-it-yourself
- kind: concept
- drawing: your-control

For your own controls, remember three things. First, put the confirmation on the action itself: the tool that pays, sends or deletes. A guardrail alone does not protect it. Second, give the agent or the workflow a database. Without one, a later request cannot load the paused run. Third, after a decision, look for the step in the results, because the status does not tell you if the person said yes. Now open lesson six, and reject a run, too.
