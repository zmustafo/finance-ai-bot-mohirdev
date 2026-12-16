# README template

In Phase 3 the AI replaces the template intro in `README.md` with this structure.
The reader has never seen the project: Part 1 says what it is and shows it,
Part 2 is for someone who will build or run it. README must describe the current
state, not future plans. Screenshots use demo data and are retaken when the UI changes.

````markdown
<h1 align="center"><Project name></h1>

<p align="center">
  <One sentence: what it is and who it is for.><br>
  <sub>Version <X.Y.Z> · <web / mobile> · <2–4 main technologies></sub>
</p>

<p align="center"><a href="<live URL>"><b>Live demo</b></a> · <a href="#part-2-for-engineers">For engineers</a></p>

---

# Part 1: the product

## <The problem in a few words>

<One paragraph: who has the problem and what goes wrong today, concretely.>

<One paragraph: what this project does about it, in plain words.>

## <What the user can do, e.g. "Find any shop in seconds">

<img src="docs/readme/<screen>.png" alt="<what the screenshot shows>" width="100%">

<Two to four sentences: what this screen shows and why it matters.>

## <Next capability>

<Same pattern. Three to five sections is usual.>

---

# Part 2: for engineers

## How it fits together

- **<Component>** (`<path>`): <what it does>

## Run it locally

```bash
<clone, install, configure .env from .env.example, run>
```

## Deploy

See [docs/DEPLOY.md](docs/DEPLOY.md) (includes rollback).

## Docs

[PRD](docs/PRD.md) · [Architecture](docs/ARCHITECTURE.md) · [Stages](docs/STAGES.md) · [Decisions](docs/decisions.md) · [Changelog](CHANGELOG.md) · [What I learned](PORTFOLIO.md)

<sub>Built with the Mohirdev end-to-end template, see guide/README.md.</sub>
````
