# Lesson 8: Learnings

## what-agno-gives
- kind: concept
- drawing: learning

A model remembers nothing between two runs. An Agno learning machine gives an agent a memory that lasts longer: facts about a user, the goal of a session, or insights that can help with a later task. At the start of each run, Agno looks in this memory for what fits, and adds it to the system message. In this lesson, the notes that you wrote in lessons four and five become learnings.

## see-and-switch
- kind: terminal
- take: mode

First, look at the learnings in the database. The demo has saved each of your notes here, too. The second column is the namespace, a label that groups the notes. Here it is the topic that you rated. Until now, the analysts did not read this table. They got your notes through the digest and through recall. Now switch the mode with make feedback-mode. It changes one setting, and restarts the app. From now on, the analysts get learnings in place of the digest.

## evaluate-again
- kind: terminal
- take: evaluate
- cut: still A few minutes later

Evaluate the company that you rated. The command is the same, and the scorecard looks the same, too. The difference to look for is in the prompt: which of your notes arrive, and where they stand. Recall, the search by sector from lesson five, still works beside the learnings.

## find-the-learnings
- kind: browser
- take: prompt
- mark: 380,552,1150,308 @ Near the end is a block

Open the newest evaluation, and the first model call of the market analyst. Open the whole system message. There is no line of the feedback digest now. Near the end is a block with the name relevant learnings. Your notes are inside, with their context and their tags. Agno wrote the lines around them. They tell the model to use the notes when they fit, and that the current request comes first. Again, this shows that the notes arrived. It does not show that they helped.

## path
- kind: concept
- drawing: path

Here is the path of a learning. You write a note in the feedback form, and your code saves it in the store, with a namespace. Later, the leader gives an analyst a task. Agno uses the text of this task to search, but only in the namespace of this analyst. It takes at most five learnings, the nearest first, and adds them to the system message. Then the model answers. After the run the store is the same as before. In this demo, only a person adds to it.

## how-learnings-get-in
- kind: concept
- drawing: modes

Agno can also collect learnings by itself. In the mode always, an extra model call looks for them in each conversation. In the mode agentic, the model gets two tools, one to search and one to save, and decides itself. In the mode propose, the prompt tells the model to ask the user first. We tried the mode always with our small model. It needed two more minutes for a run, and it saved things that the model had invented. So in this demo a person writes the notes, and the model only reads them.

## the-store-in-python
- kind: code
- sample: m8:src/agno_demo/learning.py#L29-L48
- focus: 41-48 @ This is the store
- focus: 44-44 @ The mode is
- focus: 45-45 @ But this line
- focus: 36-37 @ Agno would still
- focus: 46-46 @ The namespace is

This is the store for learned knowledge. It keeps its texts in a knowledge object, as in lesson five. The mode is agentic. But this line takes the two tools away, so only the search at the start of a run stays. Agno would still tell the model how to use these tools, so the demo replaces that text with an empty one. The namespace is the topic of the analyst. The code sets it, not a model, so it is the same when you save and when you search.

## save-it-in-code
- kind: code
- sample: m8:src/agno_demo/learning.py#L100-L112
- focus: 102-108 @ The store has
- focus: 111-112 @ So the demo looks
- focus: 101-101 @ That is why

You do not need a model to save a learning. The store has a method for it. You give it a title, the text, some tags and the namespace. But do not trust its answer. It can return true, although nothing was written, for example when the embedding model did not answer. So the demo looks for the row in the table, and raises an error when it is missing. It can also keep an old text, when a learning has the same title and the same labels. That is why every title here gets an id of its own.

## use-it-yourself
- kind: concept
- drawing: your-learnings

For your own learnings, remember three things. First, give the agent a database. Without one, Agno writes a warning to the log, and runs the agent without any learnings. Second, check in the trace what arrived. When the search fails, the run goes on, and the answer looks normal. Third, treat a learning like an instruction. Anyone who can save one can change what the agent does. This was the last lesson. Put the mode back to digest, and then take one of these patterns into a project of your own.
