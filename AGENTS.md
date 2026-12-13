# Working rules

Invariants for any session on this repository, person or agent. Read [README.md](README.md), the Intent and Purpose of the specification ([model/specification.sysml](model/specification.sysml), restated in [docs/SPEC.md](docs/SPEC.md)), and [docs/DECISIONS.md](docs/DECISIONS.md) before proposing a change. The open milestone states what the next release holds.

holonic is a general library for holarchies in digital engineering, enterprise knowledge graphs, and agentic memory systems. Its consumers include `holonic-console` (SPEC C3) and [Weft](https://github.com/zwelz3/weft). A consumer is an adopter with no special standing: its needs reach holonic through the same rules as anyone's.

## Invariants

1. **The dataset is the holarchy.** All state lives in the graph, and Python is a thin layer over SPARQL and PROV-O (SPEC, Purpose). A feature that needs state held in Python, a new query language, or a wire protocol of its own does not belong here.

2. **Structure has a declared home.** Holon typing, layer bindings, and graph metadata live in the registry graph (D-0.3.3-1). Portals and portal templates are declared in boundary graphs and mirrored to the registry (R4.1). A change that reads structure from any other graph names the graphs it reads and states why in its decision entry. R4.8 (D-0.9.0-17) states which graphs declare a portal or a template: the registry and the graphs the registry binds as boundaries to its owners. A new read of portal or template structure from any other graph amends R4.8 first. The reads that still take portal or layer structure from any graph are tracked in [#116](https://github.com/zwelz3/holonic/issues/116).

3. **The membrane fails closed.** Data a shape rejects does not pass (D-0.9.0-1). A portal is never silently widened to the whole dataset (0.8.0, S5). A value holonic does not recognize refuses rather than defaults to a wider reading. One holon's data does not change how another holon's portals, scope, or membrane behave; the open exceptions are tracked as defects ([#109](https://github.com/zwelz3/holonic/issues/109), [#112](https://github.com/zwelz3/holonic/issues/112), [#116](https://github.com/zwelz3/holonic/issues/116), [#121](https://github.com/zwelz3/holonic/issues/121), [#131](https://github.com/zwelz3/holonic/issues/131)), and a change does not add one.

4. **The graph contract is a migration surface.** The ontology terms, their domains and ranges, the IRIs holonic mints, and the triples its writers emit are a migration for every user when they change, whatever the version number. A change to an existing term, IRI, or emitted triple has an entry under Breaking in [CHANGELOG.md](CHANGELOG.md) and a section in [docs/MIGRATION.md](docs/MIGRATION.md). An added term is listed under Added.

5. **A consumer's request becomes a requirement before it becomes code.** The request is stated as a requirement in the model (`model/requirements.sysml`), and in `docs/SPEC.md` while that document remains (D-0.10.0-1), in terms a holarchy user in any of the three domains above would recognize, without naming the consumer. The release's CHANGELOG records the consumer, the request, and its disposition in a table, as 0.7.0's "Upstream recommendations disposition" does. A request that only one consumer would want, or that couples the library to one consumer's presentation, is declined or kept in the consumer; D-0.7.0-2 and D-0.7.0-3 declined requests on that second ground.

6. **A MUST clause has the maintainer's confirmation on record.** A pull request that adds or changes a MUST or SHOULD clause in the model (`model/requirements.sysml`) or in `docs/SPEC.md`, or changes the ontology, merges only after the maintainer confirms the clause first-hand, in a comment of their own on the pull request or its issue. Agents post under the maintainer's account, so every comment or review an agent posts ends with the link to its session, and a comment without one is the maintainer's. An agent's summary of what the maintainer decided is not that record. A clause shipped without it is marked Provisional in the model and in SPEC.md and listed under Known issues.

7. **Decisions are append-only.** An entry in `docs/DECISIONS.md` follows the form of the entries around it (context and decision, with the reasons). A later decision that overturns or amends it is a new entry that names the one it changes; the original keeps its text, and gains at most an "Amended by" pointer to the new entry. Measurements, query counts, and test results belong in the pull request description, not in the entry.

8. **A release's scope is its milestone.** From 0.10.0, each issue and pull request a release carries is in its milestone, and the maintainer adds items to a milestone. Work found while fixing an issue in the milestone goes to an issue in the next milestone unless the maintainer adds it to this one. A release whose behavior or graph contract changed carries a Breaking section.

9. **No network access at validation time.** The ontology and shapes load from the installed package, and the unit tests run without fetching. The Fuseki integration suite reaches the server CI starts for it, and nothing else.

10. **Pull requests are reviewed, then merged by request.** Work reaches `main` through a pull request. It merges with a merge commit pinned to the head it was reviewed at, when CI is green on that head and the maintainer has asked for the merge. An agent never posts an approving review.

## Findings that are easy to rediscover

- 60 of 139 tracked files use CRLF line endings, including `CHANGELOG.md` and `docs/MIGRATION.md`, and `.gitattributes` pins LF only for notebooks and the generated specification files. An edit keeps the line endings of the file it changes.
- Claude Code (2.1.339 checked) reads `AGENTS.md` when no `CLAUDE.md` exists in the working directory or above it. Adding a `CLAUDE.md` stops that unless the new file imports `@AGENTS.md`.
