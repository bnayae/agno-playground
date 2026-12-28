# Lesson 3: A team of agents

## what-agno-gives
- kind: concept
- drawing: team

One agent can use several tools. An Agno team goes a step further: it joins several agents under one leading model, the leader. The leader reads the request, gives a task to each member that it chooses, and writes one answer from their replies. In this lesson, a team of analysts studies one company. You see what the leader does, and also what it forgets.

## the-larger-model
- kind: terminal
- take: model

First, change to a larger model. With the smaller one, the leader gave no work to any member in our two runs. The name of the model is one setting of the app. Change it, and restart the app, because it reads its settings only when it starts. Wait for the new pod, and check the setting inside it. When it is loaded, the larger model needs about two gigabytes of memory. Keep it for the next lessons, and set it again after each make up.

## evaluate-a-company
- kind: terminal
- take: evaluate
- cut: still A few minutes later

Now evaluate one company, with make evaluate and its ticker, the short name of the share. Nothing appears until the end. This takes a few minutes, because one run needs many calls to a model, without a graphics card. Then you get JSON with a scorecard: a score and a short reason for each part of the company that an analyst studied.

## read-the-result
- kind: terminal
- take: evaluate
- mark: 110,648,700,150 @ Look at members called
- mark: 110,75,1400,450 @ Then read the reasons
- mark: 60,935,820,45 @ The last line says

Look at members called first. It lists the analysts that worked. If the list is empty, the scores do not come from any tool data, even when they look normal. Then read the reasons. A low score can also mean that an analyst found nothing. The last line says that nothing is saved yet: the run waits for a person, and lesson six explains that. The scores are only a sample, not financial advice.

## see-the-tree
- kind: browser
- take: trace
- mark: 90,648,1770,43 @ The team starts
- mark: 90,691,1770,43 @ the first model call
- mark: 90,734,1770,341 @ one block for each

Now open the newest evaluation in the dashboard. The tree is much longer than in lesson one, because this run holds many smaller runs. The outer spans belong to a workflow, the topic of the next lesson. The team starts at the span Evaluation Team run. Below it is the first model call of the leader, and then one block for each analyst that got a task.

## see-a-task
- kind: browser
- take: task

Open the first span with the name delegate task to member. Delegation, which means handing over a task, is a tool call. You do not write this tool: Agno adds it to the team. The input names one member, and holds the task that the leader wrote for it. The output is the reply of that member. Read such a task with care, because the member does not see your whole request. In most of our runs, the task for the market analyst did not name the company.

## path
- kind: concept
- drawing: path

Here is the path of one evaluation. The team gets one message, with the company and its profile. Agno builds the prompt of the leader, and adds a list of the members with their roles. The leader answers with tool calls, one for each task. Agno runs the analysts, one after the other. Each of them is a normal agent run, as in lesson one. Their replies go back to the leader, and it writes a summary. At the end, another agent writes the typed scorecard.

## the-team-in-python
- kind: code
- sample: m3:src/agno_demo/team.py#L60-L77
- focus: 67-67 @ The members are
- focus: 66-66 @ The model here
- focus: 65-65 @ The mode decides
- focus: 69-69 @ The tool call limit

In Python, a team looks much like an agent. The members are a list of agents, each with its own model, tools and instructions. The model here is only for the leader. The mode decides how the leader hands over the work. The tool call limit stops a leader that asks again and again. In an early test without a limit, a leader asked the same three analysts five times, and the run took more than eight minutes.

## the-modes
- kind: concept
- drawing: modes

Agno has four modes. In coordinate, the default, the leader writes a task for each member it chooses, and joins the replies. In route, one member gets the request, and its reply is the answer. In broadcast, every member gets the same task. In tasks, the leader makes a list and works in a loop until the list is done. The demo uses coordinate, and allows three tool calls. The team now has six analysts. In our runs, the leader asked for all of them, and only the first three worked. So the list of members shows who worked, not that the leader chose well.

## the-writer
- kind: code
- sample: m3:src/agno_demo/scorecard.py#L143-L158
- focus: 143-149 @ So a second agent
- focus: 150-150 @ It reads
- focus: 153-156 @ The code asks

The team has no output schema. As you saw in lesson two, the model server of this demo refuses a schema together with tools, and delegation is a tool. So a second agent, without tools, writes the scorecard. It reads the text of the leader and the replies of the analysts. The replies are important: in one of our tests, the text of the leader had no data in it. The code asks at most twice, and checks the type before it uses the answer.

## use-it-yourself
- kind: concept
- drawing: your-team

For your own team, remember three things. First, write a clear role for each member, because the leader chooses by the role. Second, let your code pass a value that must be right, such as a customer number. Give it to the run as a dependency, and the tool can read it there. Third, check the member responses. A leader can answer without any member, and still sound sure. Now open lesson three, and read the tasks that your own leader writes.
