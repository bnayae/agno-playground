# Learn Agno by running it

## what-agno-is
- kind: concept
- drawing: agno

Agno is a Python framework for building agents. An agent is a model with instructions and tools. Agno sits between your code and the model. It builds the message for the model, runs the tools that the model asks for, and gives you the answer. The model is one argument, so it can also run on your own machine.

## what-it-gives
- kind: concept
- drawing: capabilities

A single agent is only the start. Agno can return typed objects instead of text. A team shares work between several agents. A workflow runs steps in an order that you choose. Knowledge finds your own texts by their meaning. A run can wait for a person. Evals measure the results. And a server, AgentOS, puts all of this behind a web address and keeps a record of each run.

## one-run
- kind: concept
- drawing: run

You learn all this with one demo. It evaluates a company, but that is only a sample. A workflow holds the run together. First, a small agent answers four typed questions about the company. Then a team goes to work. Its leader is a model, and it chooses which analysts to ask. Another agent turns their findings into scores. Then the run stops and waits for you. If you approve, the result is saved. You can rate it, and the next run reads your notes.

## where-it-runs
- kind: concept
- drawing: cluster

Everything runs in Kubernetes on your own machine: the app with your agents, the model server, the database, and a page that shows the traces. A trace is the record of one run. You need no account and no graphics card. Without a graphics card the models are slow, and because they are small, they are often wrong. That is useful here: you see what the framework does, and what it cannot do for you.

## the-lessons
- kind: concept
- drawing: lessons

There are nine lessons. Lesson zero starts the demo. Lessons one to three build an agent, typed answers and a team. Lessons four and five add a workflow and your own data. Lesson six puts a person in control. Lesson seven measures, and lesson eight reuses the notes that you wrote. From lesson one on, you run something, follow its trace, and read the few lines of Agno behind it. Start with the setup page, then open lesson zero.
