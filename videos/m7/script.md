# Lesson 7: Evals

## what-agno-gives
- kind: concept
- drawing: evals

How do you know that an agent works well? One good answer proves little. An Agno eval measures an agent or a team against something that you know: the right answer, the right tool calls, or a time. Take care with two words in this demo. An evaluation gives scores to a company. An eval measures the system itself. This lesson is about evals.

## run-the-evals
- kind: terminal
- take: evals
- cut: 3.2-365.7 A few minutes later

Start all evals of the demo with make evals. This takes several minutes, because the models answer many questions. Then you get a report with four parts. A word like wrong or failed in it does not mean that the command broke. It is a result: the report shows what the models did.

## read-the-report
- kind: terminal
- take: evals
- mark: 60,66,1080,274 @ the larger model does
- mark: 60,356,1080,208 @ The next part compares
- mark: 60,580,1080,176 @ Then the team ran
- mark: 60,772,1080,202 @ The last part shows

Two models answered the same question for eight companies: which sector is this? The very small model often picks a wrong one, and the larger model does much better. The next part compares the confidence with the answers. In our runs, most wrong answers came with full confidence. Then the team ran once, and two checks looked at its tool calls. The last part shows the times. Your own numbers will be different, and eight questions are only a few.

## the-stored-runs
- kind: terminal
- take: eval-runs

The report is only text on the screen. But Agno also stored each eval as a row in the database, and AgentOS gives you the list. Here are the newest ones. An accuracy eval holds the expected answer, the answer of the model, and a score. A reliability eval holds a status, and lists of the tool calls that it checked. The row of an accuracy eval in this demo does not say which model answered, so write that down yourself, for example in the name of the eval.

## the-judge
- kind: browser
- take: judge

Where does the score come from? From one more model call, the judge. In this demo the larger model is the judge, so it also judges its own answers. We ran one case again with tracing on, and this is the trace of its judge. The judge is a normal agent run, with one call to a model. It gets the question, the expected answer and the given answer. It is asked for a score from one to ten, with a reason. So a judge is a model, too, and it can be wrong. Read some of its reasons before you trust an average.

## path
- kind: concept
- drawing: path

Here is the path of one case. The model under test gets a question, with facts from a file. The facts never change, so two evals ask exactly the same. Your code compares the answer with the expected one. This needs no model. Then Agno asks the judge for a score, and stores the result. Use a check without a judge where you can. A judge is useful when many different answers can be right, such as a free text.

## accuracy-in-python
- kind: code
- sample: m7:src/agno_demo/evals/classifier.py#L92-L108
- focus: 95-96 @ You give it
- focus: 97-97 @ The model here
- focus: 100-100 @ Telemetry is

This is an accuracy eval in Python. You give it the question and the expected answer. The model here is the judge, not the model under test. Always set it. If you leave it out, Agno uses a model from OpenAI, and your data leaves your machine. Telemetry is on by default for every eval, so the demo turns it off here, and for the judge as well. The usual call runs your agent and then judges the answer. The demo already has the answer, so it only asks for the score.

## reliability-in-python
- kind: code
- sample: m7:src/agno_demo/evals/team_check.py#L82-L94
- focus: 86-86 @ It reads
- focus: 87-87 @ You name
- focus: 88-88 @ Other tools
- focus: 89-89 @ The last check

A reliability eval needs no judge. It reads a finished run, and looks at the tool calls in it. You name the tools that must have worked. Other tools are allowed here, because the analysts have tools of their own. The last check is about an argument: one task must go to the market analyst. In the report that you saw, this eval passed, while a check in the code of the demo failed, because the analyst read prices for the wrong period. Both were right. An eval tells you only about the things that you check.

## use-it-yourself
- kind: concept
- drawing: your-evals

For your own evals, remember three things. First, keep the input the same. If it changes between two runs, you cannot compare the scores. Second, repeat before you compare. With small models, the same eval can give a different score each time. Third, choose a judge that is not the model under test, a stronger one if you can. And look for a missing score: when the judge gives no valid answer, Agno writes it to the log and raises no error. Now open lesson seven, and read the reasons of your own judge.
