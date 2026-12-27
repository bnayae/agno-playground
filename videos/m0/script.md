# Lesson 0: Agno on a local Kubernetes

## what-agno-gives
- kind: concept
- drawing: agentos

An agent can run in a small script, but to share it you need a server. Agno gives you AgentOS, a web server for your agents. It is a normal FastAPI app, so it runs wherever Python runs. AgentOS does not bring a model or a database. It calls a model server that you choose, and it keeps sessions, runs and traces in your own database. In this lesson you start all these parts on your own machine, in Kubernetes. No step needs an account.

## start-it
- kind: terminal
- take: up

One command starts everything: make up. It checks first that it talks to the cluster on your own machine, and stops if it does not. Then it builds the image of the app and sends all parts to the cluster. The first time, it also downloads several gigabytes of images and models, so it can take more than twenty minutes. Here everything was already on the disk. At the end you see that the model job is complete and that the app is rolled out.

## see-the-parts
- kind: terminal
- take: status

Now look at the parts with make status. A pod is one running copy of a part. Four pods keep running: the app, the model server, the database and the trace viewer. The fifth one is different. It is a job, a task that runs once and ends. It downloaded the models, so its status is completed. Below the pods you see the disk space that stays when a pod goes away. The models and the database each have their own.

## see-the-models
- kind: terminal
- take: models

Which models can your agents use? Ask the model server for its list. The same model can appear twice: once with its long name from Hugging Face, and once with a short alias. The agents use only the short one. Two of these models can write text for the agents, and a setting chooses which one. A smaller one gives short typed answers. The embedding model does not write at all. It turns a text into numbers, so that you can search by meaning.

## see-the-traces
- kind: browser
- take: dashboard

The last part shows what your agents do. This is the Aspire dashboard. The command make ports opens it on your own machine, without a login. The Traces page lists what your agents did, with one row for each trace, the record of a run. On your first visit this page is empty, and lesson one fills it. Here you see some earlier runs. The dashboard keeps its traces only in memory. When it stops, they are gone, but the copies in the database stay.

## how-it-fits
- kind: concept
- drawing: path

This is what make up did. Docker built the image of the app on your machine. The cluster cannot see that image, so it went to a small registry, a local store for images. From there, the cluster pulled it and started the app. Next to it, a job asked the model server to download each model. The app finds the other parts by name: ollama for the models, postgres for the data, and the dashboard for the traces.

## the-model-job
- kind: code
- sample: m0:deploy/base/ollama-pull-job.yaml#L10-L31
- focus: 19-19 @ The job talks
- focus: 24-24 @ It waits until
- focus: 28-28 @ Then it pulls
- focus: 29-29 @ and gives it a short

A model server starts empty, so something must fill it. That is the work of this job. The job talks to the model server by its name in the cluster. It waits until the server answers. Then it pulls each model from a list, and gives it a short alias. The list is one small file. To use another model, you change that file, run make pull-models, and put the new alias in the settings of the app.

## all-parts-in-one-list
- kind: code
- sample: m0:deploy/base/kustomization.yaml#L3-L10
- focus: 5-10 @ One file lists
- focus: 3-3 @ They all go

Agno also has a ready-made package for Kubernetes, a Helm chart. This demo uses plain files instead, so that you can read every part. One file lists them all. The app itself joined this list in lesson one. They all go into one namespace, a separate area of the cluster. So the demo stays apart from everything else that you run.

## settings-not-code
- kind: concept
- drawing: settings

How does the app know where the other parts are? Every address can be changed with a setting, without a new line of code. One setting holds the address of the model server. One holds the name of the model. One says where the traces go. Agno also sends usage events to its makers by default. This demo turns that off, with a setting and in the code. When you move the app to another cluster, you change the settings, and the code stays the same.

## use-it-yourself
- kind: concept
- drawing: your-cluster

For your own Agno app, remember three things. First, keep the models and the database on a disk that stays. If you do not, a new pod starts empty. Second, check if the app is ready, but do not restart it when it is slow. A model without a graphics card can keep the app busy for minutes. Third, this demo has no login, and its database password is public. That is fine only because nothing is open beyond your own machine. Now open lesson zero and start the demo.
