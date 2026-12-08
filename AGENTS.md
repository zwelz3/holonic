# Working rules

Invariants for any session on this repository, person or agent. Read [README.md](README.md), the Intent and Purpose of [docs/SPEC.md](docs/SPEC.md), and [docs/DECISIONS.md](docs/DECISIONS.md) before proposing a change. The open milestone states what the next release holds.

holonic is a general library for holarchies in digital engineering, enterprise knowledge graphs, and agentic memory systems. It has consumers, and [Weft](https://github.com/zwelz3/weft) is one of them. A consumer is an adopter with no special standing: its needs reach holonic through the same rules as anyone's.

## Invariants

1. **The dataset is the holarchy.** All state lives in the graph, and Python is a thin layer over SPARQL and PROV-O (SPEC, Purpose). A feature that needs state held in Python, a new query language, or a wire protocol of its own does not belong here.

2. **Structure is declared in the registry.** Holon typing, layer bindings, and cross-holon structural declarations live in the registry graph (D-0.3.3-1). A change that reads structure from any other graph names the graphs it reads and states why in its decision entry. Which graphs may declare a portal or a template is open in [#108](https://github.com/zwelz3/holonic/issues/108); until it is decided, a new read of portal or template structure from an interior, a projection, or a context is not added.

3. **The membrane fails closed.** Data a shape rejects does not pass (D-0.9.0-1). A portal is never silently widened to the whole dataset (0.8.0, S5). A value holonic does not recognize refuses rather than defaults to a wider reading. One holon's data never changes how another holon's portals, scope, or membrane behave.

4. **The graph contract is a migration surface.** The ontology terms, their domains and ranges, the IRIs holonic mints, and the triples its writers emit change only with an entry under Breaking in [CHANGELOG.md](CHANGELOG.md) and a section in [docs/MIGRATION.md](docs/MIGRATION.md), whatever the version number.

5. **A consumer's request becomes a requirement before it becomes code.** The request is stated as a requirement in `docs/SPEC.md` in terms a holarchy user in any of the three domains above would recognize, without naming the consumer. The release's CHANGELOG records the consumer, the request, and its disposition in a table, as 0.7.0's "Upstream recommendations disposition" does. A request that only one consumer would want is declined, or kept in the consumer, as D-0.7.0-2 and D-0.7.0-3 did.

6. **A MUST clause has the maintainer's confirmation on record.** A pull request that adds or changes a MUST or SHOULD clause in `docs/SPEC.md`, or changes the ontology, merges only after the maintainer confirms the clause first-hand, in an approving review or a comment of their own. An agent's summary of what the maintainer decided is not that record. A clause shipped without it is marked Provisional in SPEC.md and listed under Known issues.

7. **Decisions are append-only.** An entry in `docs/DECISIONS.md` states the context, the decision, the alternatives, and the reasons. A later decision that overturns it is a new entry that names the one it supersedes, and the original stays as written. Measurements, query counts, and test results belong in the pull request description, not in the entry.

8. **A release's scope is its milestone.** Work found while fixing an issue in the milestone goes to an issue in the next milestone unless the maintainer adds it to this one. A release whose behavior or graph contract changed carries a Breaking section.

9. **No network access at validation time.** The ontology and shapes load from the installed package, and tests run without fetching.

10. **Pull requests are reviewed, then merged by request.** Work reaches `main` through a pull request. It merges when CI is green on its head and the maintainer has asked for the merge. An agent never approves a pull request.

## Findings that are easy to rediscover

- Several files use CRLF line endings, and `.gitattributes` pins LF only for notebooks and the generated specification files. An edit keeps the line endings of the file it changes.
- Claude Code reads `AGENTS.md` when no `CLAUDE.md` exists in the working directory or above it. Adding a `CLAUDE.md` stops that unless the new file imports `@AGENTS.md`.
