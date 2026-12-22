# Company Evaluation

A learning demo in which agents evaluate a public company from its ticker, and a person's feedback tunes later evaluations.

## Thinking styles

**System 1**:
Fast, narrow judgement. Answers fixed questions with labels or numbers, never with prose or reasoning.
_Avoid_: fast model, small model

**System 2**:
Slow, deliberate work. Reasons, calls tools and writes explanations.
_Avoid_: big model, smart model

**Decision Model**:
A System 1 model, seen through its contract: evidence and Decision Questions go in, Decisions come out.
_Avoid_: classifier model, JEV (Jev is one product of this kind, not the concept)

**Decision Question**:
A typed question for a Decision Model: either a Choice (one label from a fixed set) or a Score (a number in a range).
_Avoid_: prompt, query

**Decision**:
The answer to one Decision Question, with a confidence between 0 and 1.
_Avoid_: prediction, label

## Evaluation

**Ticker**:
The stock symbol a person gives to start an evaluation, such as `NVDA`.
_Avoid_: company name, symbol

**Company Profile**:
The set of Decisions about a company: sector, stage, risk tier and Trend Window.
_Avoid_: category, classification

**Trend Window**:
The period of price history that matters for this company: week, quarter or year.
_Avoid_: timeframe, horizon

**Classifier**:
The System 1 agent that produces the Company Profile.
_Avoid_: categorizer, router

**Analyst**:
A System 2 agent that studies one Dimension of a company with its tools.
_Avoid_: worker, sub-agent, member agent

**Leader**:
The System 2 agent that decides which Analysts to use and sums up their findings. The Scorecard Writer turns that summary into the Scorecard.
_Avoid_: manager, orchestrator, supervisor

**Evaluation Team**:
The Leader together with its Analysts.
_Avoid_: crew, swarm

**Scorecard Writer**:
The System 2 agent without tools that turns the Leader's summary and the Analysts' replies into a typed Scorecard.
_Avoid_: parser, formatter

**Dimension**:
One aspect of a company that an Analyst scores: news, market, sentiment, fundamentals, risk or peer.
_Avoid_: phase, area, factor

**Scorecard**:
The result of one evaluation: a score and short rationale per Dimension, plus an overall Verdict and confidence.
_Avoid_: report, assessment

**Verdict**:
The overall judgement on the Scorecard: Attractive, Neutral or Concerning.
_Avoid_: recommendation, rating, buy/sell

**Evaluation Run**:
One full pass from Ticker to stored Scorecard.
_Avoid_: job, execution, session

**Evaluation Workflow**:
The fixed sequence of an Evaluation Run: classify, evaluate with the Evaluation Team, store.
_Avoid_: pipeline, flow, chain

**Review**:
A person's decision to approve or reject an Evaluation Run before it is saved. Only approved runs are saved and can get Feedback.
_Avoid_: approval step, check

**Guarded Analyst**:
A chat-only agent that shows agent controls: its price tool waits for a person's confirmation, it can reason step by step, and a guardrail blocks prompt injection.
_Avoid_: safe agent, secure agent

**Eval**:
A measurement of the system against known answers (M7): Classifier accuracy, team reliability, performance. It is not an Evaluation, which scores a company.
_Avoid_: test, benchmark

## Feedback

**Feedback**:
A person's rating (1 to 5) and optional note on one Dimension of one Scorecard.
_Avoid_: review, comment, score

**Recall**:
Feedback notes from companies in the same sector that an Analyst receives before it works, found by vector search.
_Avoid_: memory, retrieval, RAG

**Feedback Digest**:
The short summary of past Feedback that an Analyst receives before it works: its average rating and its latest notes.
_Avoid_: memory, history, context

**Learning**:
A feedback note saved in agno's LearningMachine store for one dimension, recalled by meaning when `FEEDBACK_MODE=learning` (M8).
_Avoid_: memory
