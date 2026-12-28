# Lesson 4: A workflow, and your own data

## what-agno-gives
- kind: concept
- drawing: workflow

In a team, a model chooses what happens next. A workflow is different: your code fixes the order of the steps. A step can be an agent, a team, or a Python function. In this lesson you also bring your own data into a prompt. You rate an old result, run the evaluation again, and find your words in the message that a model reads.

## rate-a-result
- kind: browser
- take: rate

Start with an evaluation that you approved, and in which the market analyst worked. The command make feedback, with the id of the run, prints the address of a form. Open it in your browser. The form belongs to the demo, not to Agno. It has one box for each part that an analyst studied. In the box for the market, choose a low rating. Then write a note that asks for the period of the trend. Save the feedback. Now the page shows the text that the next run will read: the average rating, and your newest notes. The demo calls this text the feedback digest.

## evaluate-again
- kind: terminal
- take: evaluate
- cut: still A few minutes later
- mark: 60,935,820,45 @ the last line says

Now evaluate the same company again. You do not restart the app, because it reads the digest from the database on every run. The app runs a workflow with three steps. The first step classifies the company, as in lesson two. The second one runs the team of lesson three. The third one saves the result, but the last line says that nothing is saved yet. That step waits until a person approves the run.

## find-your-note
- kind: browser
- take: prompt
- mark: 350,553,1230,66 @ Near the end is a line

Open the newest evaluation in the dashboard, and find the market analyst. Open its first model call. The first message is the system message. Agno built it from the role and the instructions of this analyst. Open the whole text. Near the end is a line that starts with feedback digest, and your note is in it. So your note reached the model. This does not prove that the model used it. A trace shows what went in and what came out, not the reason for an answer.

## path
- kind: concept
- drawing: path

Here is the path of the workflow. It gets one input, the ticker. The first step returns facts and a profile of the company. Agno gives this result to the second step. That step calls the team, and then the agent that writes the scorecard. The leader reads the digest of every topic, and each analyst reads only its own. Then the run pauses. After your approval, the last step saves the scorecard, in a small trace of its own.

## the-workflow-in-python
- kind: code
- sample: m4:src/agno_demo/workflow.py#L163-L173
- focus: 167-171 @ The steps are
- focus: 168-168 @ Each step
- focus: 166-166 @ The database

In Python, a workflow is short. This is an earlier version, without the pause for a person, which lesson six adds. The steps are a list, and Agno runs them from top to bottom. Each step has a name and an executor. Here the executor is a Python function. It gets the input of the workflow and the results of the earlier steps, and it returns a step output. You can also give a step an agent or a team directly. The database keeps the run of the workflow, with its status.

## a-failed-step
- kind: concept
- drawing: failed-step

One thing can surprise you. When a step raises an error, Agno does not stop by default. It tries the step three more times. Then it writes the error down, runs the next step, and reports the run as completed. In this demo, a failed evaluation would then still go on to the step that saves results. So each step function catches its own errors. It returns a result that says two things: this step has failed, and the workflow must stop. The code also sets the number of retries to zero, because one more try can take minutes.

## instructions-as-a-function
- kind: code
- sample: m4:src/agno_demo/analysts/common.py#L28-L37
- focus: 33-35 @ The inner function
- focus: 34-34 @ It reads the digest
- focus: 37-37 @ The code gives

How did your note get into the prompt? The instructions of an agent can be a list, but they can also be a function. The inner function here returns the list. Agno calls it on every run. It reads the digest from the database, and adds it as the last instruction. The code gives the function itself to the agent, not its result. With the result, the text would never change again. No model takes part in this. The digest is two database queries and a short template, so you know exactly what the analyst will read.

## use-it-yourself
- kind: concept
- drawing: your-workflow

For your own workflows, remember three things. First, do not trust the status completed. Check that each step was a success. Second, keep the text that you add short, because it takes room in every call to the model. Third, be careful with notes from people. The model reads them as instructions, so anyone who can write a note can change what the agent does. Now open lesson four, write your own note, and look for it in the trace.
