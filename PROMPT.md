# Prompts used for Task-1 (Gemma-3-1B)

Every prompt is sent to `google/gemma-3-1b-it` as a single user message. `{DOCUMENT_TEXT}` is replaced with a chunk of
12 CIS recommendations, one per line, formatted as `<id> <title>: <short description>`.
The model's `KDE: <name> | REQUIREMENTS: <req>; <req>` lines are parsed into the YAML files.

## zero-shot

```text
You are a security analyst reading a CIS Docker Benchmark.
A key data element (KDE) is a configuration object or component that security requirements talk about, for example "Docker daemon", "container user" or "Dockerfile HEALTHCHECK". One KDE can map to several requirements.
Identify the key data elements in the requirements below and list the requirements that belong to each.

Answer with one line per key data element, exactly in this format and nothing else:
KDE: <element name> | REQUIREMENTS: <requirement id and title>; <requirement id and title>

REQUIREMENTS:
{DOCUMENT_TEXT}
```

## few-shot

```text
You are a security analyst reading a CIS Docker Benchmark.
A key data element (KDE) is a configuration object or component that security requirements talk about. One KDE can map to several requirements.

Answer with one line per key data element, exactly in this format and nothing else:
KDE: <element name> | REQUIREMENTS: <requirement id and title>; <requirement id and title>

Example requirements:
4.1 Ensure that a user for the container has been created: Containers should run as a non-root user.
4.6 Ensure that HEALTHCHECK instructions have been added to container images: Add HEALTHCHECK to images.
4.9 Ensure that COPY is used instead of ADD in Dockerfiles: Use COPY, not ADD.
4.2 Ensure that containers use only trusted base images: Use verified base images only.
Example answer:
KDE: Container user | REQUIREMENTS: 4.1 Ensure that a user for the container has been created
KDE: Image health check | REQUIREMENTS: 4.6 Ensure that HEALTHCHECK instructions have been added to container images
KDE: Dockerfile instructions | REQUIREMENTS: 4.9 Ensure that COPY is used instead of ADD in Dockerfiles
KDE: Base image | REQUIREMENTS: 4.2 Ensure that containers use only trusted base images

Now do the same for these requirements.
REQUIREMENTS:
{DOCUMENT_TEXT}
Answer:
```

## chain-of-thought

```text
You are a security analyst reading a CIS Docker Benchmark.
A key data element (KDE) is a configuration object or component that security requirements talk about. One KDE can map to several requirements.
Think step by step:
Step 1: For each requirement, decide which object or component it is about.
Step 2: Give that object a short name.
Step 3: Group requirements that are about the same object under one KDE.
Step 4: Write the final answer after the words FINAL ANSWER:, one line per KDE.

Answer with one line per key data element, exactly in this format and nothing else:
KDE: <element name> | REQUIREMENTS: <requirement id and title>; <requirement id and title>

REQUIREMENTS:
{DOCUMENT_TEXT}
Let's think step by step.
```
