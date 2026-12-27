# Lesson 1: An agent, its tools and its model

## what-agno-gives
- kind: concept
- drawing: agent

An Agno agent joins three things: a model, instructions, and tools. The instructions tell the model how to work. A tool is a function that the model can ask for. On each run, Agno builds the message for the model, runs the tools that the model asks for, and returns the answer to you. In this video you ask one question, and you follow its run step by step.

## ports-and-smoke
- kind: terminal
- take: smoke

The demo already runs in your local Kubernetes: that was lesson zero. In a second terminal, make ports is running. It opens the app on your machine, and a dashboard for later. Now send one test question to the agent with make smoke. The model runs without a graphics card, so on your machine this can take up to three minutes. The word PASS tells you two things. The model called a tool, and it gave an answer that is not empty.

## ask-the-agent
- kind: terminal
- take: ask

Now ask the agent yourself. This is a normal web request to AgentOS, the server that comes with Agno. The address holds the id of the agent. The question asks for the price trend of one company over the last year. A few lines of Python print the parts of the reply that matter. You see the id of the run and the name of the model. Then you normally see a tool call, with its arguments and its result. The answer comes last.

## check-the-answer
- kind: terminal
- take: ask

Compare the answer with the tool result. The numbers in the result come from Yahoo Finance. The sentences come from a very small model, and it can misread those numbers. If there is no tool line at all, the model did not look anything up, and its numbers do not come from real prices. To find out what happened inside a run, open its trace.

## open-the-trace
- kind: browser
- take: trace
- mark: 96,181,1810,172 @ Here you see four

A trace is the record of one run. This demo sends its traces to the Aspire dashboard. Open the Traces page and choose the newest row for the market analyst. Each line in the trace is a span, which is one timed step of the run. Here you see four: the agent, a first model call, the tool, and a second model call.

## first-model-call
- kind: browser
- take: model-call
- mark: 1020,342,885,118 @ The first is
- mark: 1020,460,885,118 @ The second is
- mark: 1020,579,885,59 @ list of tool
- mark: 1020,460,885,118 @ Now look at the output

Open the first model call. Agno sent three things. The first is a system message, which Agno built from the settings of the agent, such as its role and its instructions. The second is your question, unchanged. The third is the list of tool definitions. The one tool here is price trend, with two parameters: symbol, which is the ticker, and window, the period: week, quarter or year. Now look at the output. There is no answer yet. The model asks for the tool and fills in the arguments. It only asks. It cannot run anything itself.

## tool-call
- kind: browser
- take: tool-call
- mark: 1020,342,885,118 @ The span shows

Agno runs the tool. It is a normal Python function inside the app. The span shows the arguments that went in and the result that came out. When an answer looks wrong, start here. You can see if the tool got the right arguments, and what data it gave back.

## second-model-call
- kind: browser
- take: second-call
- mark: 1020,402,885,118 @ the system message
- mark: 1020,520,885,118 @ your question
- mark: 1020,637,885,234 @ the tool request
- mark: 1020,871,885,176 @ and the tool result

Then Agno calls the model again. The model remembers nothing between calls, so Agno sends everything once more: the system message, your question, the tool request, and the tool result. In this run the model now writes text, and the run ends. This agent has a database, so Agno also saves the run there.

## path
- kind: concept
- drawing: path

Here is the whole path. Your question goes to the agent. The model asks for a tool. Agno runs the tool. The model reads the result and answers. Other Agno agents with a tool follow the same path. The model may also skip the tool, or call it more than once.

## agent-is-settings
- kind: code
- sample: m1:src/agno_demo/analysts/market.py#L12-L32
- focus: 25-25 @ The id becomes
- focus: 27-27 @ The model is one
- focus: 19-20 @ The tools come from
- focus: 12-16 @ The instructions say
- focus: 30-30 @ The database is

Now the code. This is the first version of the agent, so its tools differ from the trace you saw. An agent is a list of settings. The id becomes part of the web address. The model is one argument, so it is easy to change. The tools come from a toolkit, a ready-made set of functions in Agno, with only two turned on. Fewer tools mean a shorter prompt, and an easier choice for a small model. Later, price trend replaced them, because a full price history was too long for the model. The instructions say: call the tools before you answer. The database is where Agno saves the runs.

## agentos-serves-it
- kind: code
- sample: m1:src/agno_demo/app.py#L11-L19
- focus: 16-16 @ you give AgentOS
- focus: 19-19 @ Its get app
- focus: 17-17 @ With tracing on

To serve the agent, you give AgentOS a list of agents. Its get app method returns a normal FastAPI app, with the web routes for those agents. In this demo it runs as one pod in Kubernetes. With tracing on, AgentOS saves the steps of each run in the database. A little extra code also sends them to Aspire.

## use-it-yourself
- kind: concept
- drawing: your-agent

Use the same pattern for your own work, and remember three things. First, the name, type hints and docstring of your function go to the model, so write them for the model. Second, keep tool results short, because they go back into the prompt. Third, when a tool finds nothing, return a clear sentence that says so. Now open lesson one, and find the spans of your own run.
