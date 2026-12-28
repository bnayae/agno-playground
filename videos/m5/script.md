# Lesson 5: Knowledge

## what-agno-gives
- kind: concept
- drawing: knowledge

Agno knowledge stores your texts and searches them by meaning. So a text can match a question, even when it uses other words. An agent can search with a tool, or Agno can search before the model call and add the best matches to the message. In this lesson you leave a note about one company, evaluate another one, and look for the note in the prompt.

## leave-a-note
- kind: browser
- take: note

Open the feedback form for an evaluation of the first company, as in lesson four. Choose one in which the news analyst worked. Now use the box for the news. Choose a rating, and write a note that asks for the date of each news story. Save the feedback. You see a line that begins with recall. It says that your note is indexed. Below it is the digest that you know from the last lesson. Agno stored the text together with a vector, a list of numbers that stands for its meaning. The note also keeps the sector of this evaluation.

## evaluate-another-company
- kind: terminal
- take: evaluate
- cut: still A few minutes later

Now evaluate a different company from the same sector. In this demo, the search returns only notes with the sector of the current run. That sector comes from the very small model of lesson two, and it often picks a wrong one. So look for the sector in the result, near the top, and compare it with the sectors of your notes. If no note has this sector, the search finds nothing. That is not an error: the filter did its work.

## find-the-note
- kind: browser
- take: prompt

Open the newest evaluation, and then the first model call of one of the analysts. This time look at the second message, the user message. Open the whole text. The task from the leader comes first. After it is a block with the name references, and the notes are inside. Each note has a score that says how near it is to the task. The analyst did not ask for these notes. Agno searched before the model call, and added what it found.

## path
- kind: concept
- drawing: path

Here is the path of one search. The leader gives an analyst a task. Agno sends the text of this task to an embedding model. That model writes no text: it turns the task into numbers. Texts with a similar meaning get similar numbers. Then Postgres looks for the nearest notes, but only in the sector of this run. Agno adds at most three of them to the user message. Now the model answers. It is free to ignore the notes, so the trace shows only that they arrived.

## the-store-in-python
- kind: code
- sample: m5:src/agno_demo/recall.py#L116-L135
- focus: 118-125 @ This demo uses
- focus: 122-124 @ The embedder is
- focus: 131-135 @ The knowledge object
- focus: 133-133 @ The largest number

Knowledge needs a vector database, a place that keeps vectors and finds the nearest ones. This demo uses PG vector, a normal table in the Postgres that is already there. The embedder is the model that makes the numbers. Always name it. Without this argument, Agno uses the embedder of OpenAI, and your texts leave your machine. The knowledge object puts all this together. The largest number of results is set here, too.

## the-agent
- kind: code
- sample: m5:src/agno_demo/analysts/market.py#L41-L55
- focus: 48-48 @ The first gives
- focus: 49-49 @ The second turns
- focus: 50-50 @ The third takes

In the agent, three arguments do the work. The first gives the agent its knowledge. The second turns on one search at the start of each run, before the first model call. The third takes the search tool away, because by default the model gets a tool and decides itself when to search. The documentation of Agno recommends that way for most uses. The demo searches first, so that a small model does not have to choose the right tool.

## digest-or-knowledge
- kind: concept
- drawing: compare

Your notes now reach an analyst in two ways. The digest of lesson four takes the five newest notes of one topic, from all companies. It goes into the system message, and it costs only two database queries. Knowledge takes the notes that are nearest to the task, in one sector. It goes into the user message, and it costs a call to the embedding model and a search. The digest is easy to predict. Knowledge can also find an old note, when it fits the task.

## use-it-yourself
- kind: concept
- drawing: your-knowledge

For your own knowledge, remember three things. First, check that the texts arrived. When a search fails, the agent still answers, only without them. Second, take the values for a filter from your own data, not from a model. A filter makes the results better, but it is not a lock that protects private data. Third, set a limit for what counts as near. Without one, you always get the nearest texts, even bad matches. Now open lesson five, and leave a note of your own.
