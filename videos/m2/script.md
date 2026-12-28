# Lesson 2: Typed answers from a model

## what-agno-gives
- kind: concept
- drawing: typed

A model writes text. Your code needs values: a label, a number, a list. In Agno, you give the agent an output schema, a Python class that lists the fields and their types. The answer comes back as an object of that class, so your code can use its fields directly. In this lesson, a small agent answers four short questions about a company. You also see what a schema does not promise.

## ask-for-a-profile
- kind: terminal
- take: profile
- cut: still A few seconds later

Ask for the profile of one company with make profile. The app first reads facts about the company from Yahoo Finance. Then the agent, called the Classifier, answers four questions. You get four values back: the sector, the stage of the company, how risky it is from one to five, and which period of prices to study. Below them is one entry for each question, with the answer and a confidence.

## look-at-the-values
- kind: terminal
- take: profile

Every value has the right type. The sector is one label from a fixed list, and the risk is a number. But look at the values as a person, too. The model behind this agent is very small, and some of its answers can be wrong, also when the confidence is one. Keep this difference in mind: a typed answer is not the same as a correct answer.

## see-the-schema
- kind: terminal
- take: schema

This is the schema of one question, as the model server gets it. It is JSON schema, a standard way to describe JSON. The answer has an enum, a list of the labels that are allowed. Here it holds three stages: early, growth and mature. The confidence is only a number. There are no limits on it, and you will soon see why.

## see-the-trace
- kind: browser
- take: trace
- mark: 1020,461,885,118 @ already in the message
- mark: 1020,637,885,118 @ The model answers

Now open the newest trace of the Classifier. The run is short: the agent, and one call to the model. Open the model call. The agent has no tools, so the facts about the company are already in the message, and the question comes after them. The model answers with a short piece of JSON text. One thing is missing here. Agno sends the schema in a separate field of the request, and the trace does not record it.

## path
- kind: concept
- drawing: path

Here is the path of one question. Your code collects the facts. Agno sends the facts, the question and the schema to the model server. The model server uses the schema to guide what the model writes, but it does not enforce every rule. Then Agno checks the text with your class, and gives you the object. The demo does this four times, once for each question. So a bad answer costs one more short call, and not a new start.

## the-schema-in-python
- kind: code
- sample: m2:src/agno_demo/decision/gemma.py#L29-L46
- focus: 29-31 @ In Python
- focus: 39-45 @ This function
- focus: 45-45 @ The labels go

In Python, a schema is a small class with two fields: the answer and the confidence. The labels are different for each question, so the class cannot hold them. This function builds a new class for each question. The labels go into the enum. If you know your labels when you write the code, there is an easier way: use the Literal type of Python.

## the-agent
- kind: code
- sample: m2:src/agno_demo/decision/gemma.py#L77-L95
- focus: 82-82 @ The schema goes
- focus: 88-89 @ The code asks
- focus: 90-90 @ Before it uses

The schema goes to the agent as one argument. This agent has no tools, and that matters. The model server of this demo refuses a request that has both tools and a schema. The code asks at most twice, because a small model sometimes gives an answer that does not fit. Before it uses the answer, it checks the type. This check is needed. When the text does not fit your class, Agno raises no error. It gives you the plain text instead.

## what-is-enforced
- kind: concept
- drawing: enforced

What does the schema really control? The list of labels works well: in our tests, every answer was one of the labels. Limits on a decimal number do not work here. The model wrote a confidence far above one, although one was the limit. With the limit in the class, that whole answer is lost, and the good label with it. So the demo puts no limits in the schema, and corrects the number in its own code.

## use-it-yourself
- kind: concept
- drawing: your-schema

For your own typed answers, remember three things. First, use a Literal when the answer is one of a known list. Then your class checks the label, too. Second, always check the type of the result before you use a field. Third, do not trust the confidence. It is one more number that the model writes, not a measured probability. Lesson seven shows how to measure the answers. Now open lesson two and ask for a company that you know well.
