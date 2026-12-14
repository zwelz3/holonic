package SpecificationConcepts {
	private import ScalarValues::*;

	doc /* The concepts of docs/SPEC.md that neither SysML v2 nor the Weft profile defines. Weft's report and validation read none of them; the normative graph carries them. */

	enum def PriorityKind {
		enum MUST;
		enum SHOULD;
	}

	enum def ImplementationKind {
		enum verified;
		enum 'in-progress';
	}

	enum def QuestionStatusKind {
		enum open;
		enum resolved;
		enum deferred;
	}

	metadata def SpecificationRecord {
		doc /* The front matter of the specification. */
		attribute specId : String;
		attribute title : String;
		attribute specBase : String;
		attribute version : String;
		attribute status : String;
		attribute authors : String[1..*];
		attribute created : String;
	}

	metadata def SpecItem {
		doc /* The priority, implementation, constrains, and governs annotations of a requirement, as written. */
		attribute priority : PriorityKind;
		attribute implementation : ImplementationKind;
		attribute constrains : String[0..*];
		attribute governs : String[0..*];
	}

	metadata def Labels {
		doc /* The prefLabel and altLabel annotations of a persona or an agent. */
		attribute prefLabel : String;
		attribute altLabel : String[0..*];
	}

	metadata def QuestionRecord {
		doc /* The status annotation of an open question. */
		attribute status : QuestionStatusKind;
	}

	part def Persona {
		doc /* Who a user story is about. */
	}

	part def Agent {
		doc /* Who is accountable for an item. */
	}

	item def DesignConsideration;
	item def SpecificationComment;

	item def OpenQuestion {
		ref part owner : Agent[0..1];
	}
}

package <'holonic-001'> HolonicSpecification {
	private import ScalarValues::*;
	private import SpecificationConcepts::*;

	@SpecificationRecord {
		specId = "holonic-001";
		title = "Holonic Library — Graph-Native Holonic RDF Systems";
		specBase = "https://zwelz3.github.io/holonic/spec.ttl#";
		version = "0.9.0";
		status = "prototype";
		authors = "zwelz3";
		created = "2026-08-12";
	}
	comment specBaseNote /* The namespace every item in this spec is identified under. Permanent: R1.1 is https://zwelz3.github.io/holonic/spec.ttl#R1.1 and stays that way. The '.ttl' is load-bearing rather than untidy — GitHub Pages serves that extension as text/turtle, so the IRI dereferences to this spec's graph in one request (a hash namespace drops the fragment on the wire). An extensionless '.../spec#' would not be served as Turtle and the identifier would resolve to nothing. `spec-publish` stages the graph to that path. */
	comment createdNote /* `created` above is a declared constant, not a timestamp. specl 1.0 stopped stamping translation time on purpose: it made the Turtle differ on every run, and the value recorded when the translator last executed rather than anything about this document. Nothing regenerates that line — do not wire it to a clock, a git date, or a release step. If it ever needs to change, it is because the recorded fact was wrong, not because time passed. It sits in a specl comment block rather than the YAML frontmatter because that is the only place specl reads it from; the frontmatter is parsed as YAML and has no `created` key. `test_spec_records_creation_date` guards the value against silent loss — it went missing once already, in the 0.2.0 to 1.0 migration, because the 0.2.0 translator had been supplying it invisibly. */

	doc Intent /* Provide a Python library that implements Cagel's four-graph holon model on top of RDF named graphs, enabling distributed knowledge systems to expose genuine inside/outside distinction, governed traversal, and event-level provenance without inventing new query languages or wire protocols. The library is a client-side coordination layer in front of any quad-aware graph store (rdflib, Apache Jena Fuseki, Oxigraph, GraphDB) — not a graph database itself. */
	doc Purpose /* Make it practical to build holarchies for digital engineering, enterprise knowledge graphs, and agentic memory systems. A holon is a named IRI whose four layers (interior, boundary, projection, context) live as named graphs in the quad store; portals are RDF entities carrying SPARQL CONSTRUCT queries; membranes are SHACL shapes. All state lives in the graph. Python is a thin convenience layer over SPARQL and PROV-O. */

	package 'User Stories' {
		use case <'US1'> {
			doc /* As a knowledge engineer, I create a holon, add interior data from multiple sources into named sub-graphs, declare boundary shapes, and validate the membrane — all from a single `HolonicDataset` instance against in-memory rdflib. */
			actor role : Personas::'P1';
			comment benefit /* I can enforce structural contracts on holon interior data without standing up external infrastructure */
			comment acceptance1 /* Given HolonicDataset() with an in-memory backend, when I create a holon with two interiors and a boundary shape and call validate_membrane, then I receive a MembraneResult with health and violation details. */
		}

		use case <'US2'> {
			doc /* As a systems integrator, I register a portal between two holons with a CONSTRUCT query that translates one vocabulary to another, traverse it, and see the target interior populated only when the membrane validates. */
			actor role : Personas::'P2';
			comment benefit /* vocabulary translation between holons is governed rather than ad-hoc */
			comment acceptance1 /* Given a source holon with CCO-shaped data and a target holon with Schema.org boundary shapes, when I register a CONSTRUCT portal and call traverse(source, target, validate=True), then Schema.org triples appear in the target only if validation passes. */
		}

		use case <'US3'> {
			doc /* As an operator-tool builder, I use `list_holons_summary()`, `holon_neighborhood(iri, depth=2)`, and `to_graphology()` to render a sigma.js graph of the holarchy in a web console without any custom SPARQL. */
			actor role : Personas::'P3';
			comment benefit /* I can ship a working web console without writing SPARQL in my frontend code */
			comment acceptance1 /* Given a populated holarchy, when I call list_holons_summary() and holon_neighborhood(iri, depth=2).to_graphology(), then the returned dicts deserialize to JSON suitable for direct sigma.js consumption. */
		}

		use case <'US4'> {
			doc /* As a platform engineer, I deploy against Fuseki with bearer-token auth by passing `extra_headers={"Authorization": "Bearer ..."}` to `FusekiBackend` and the library transparently authenticates every SPARQL request. */
			actor role : Personas::'P4';
			comment benefit /* secrets-based authentication flows through to the SPARQL endpoint without library modifications */
			comment acceptance1 /* Given FusekiBackend(url, dataset=ds, extra_headers={"Authorization": "Bearer x"}), when any SPARQL request is issued, then the Authorization header reaches the server unchanged. */
		}

		use case <'US5'> {
			doc /* As an agent author, I use portal traversal as an agentic memory write path: each agent turn runs through a portal with SHACL shape validation, and every turn produces a PROV-O record linking agent, input, output, and activity time. */
			actor role : Personas::'P5';
			comment benefit /* agent memory writes are validated and auditable end-to-end */
			comment acceptance1 /* Given an agent iterating through a governed portal with validate=True, when a turn completes, then the context graph contains a prov:Activity with prov:wasAssociatedWith the agent, prov:used the input, prov:generated the output, and prov:startedAtTime the turn timestamp. */
		}

		use case <'US6'> {
			doc /* As a data steward, I query the context graph across all holons in a holarchy and receive an audit trail of traversals with membrane health, agent attribution, and timestamps. */
			actor role : Personas::'P6';
			comment benefit /* I can produce a complete activity record for compliance review */
			comment acceptance1 /* Given a holarchy with traversal history, when I run a SPARQL query over the union of context graphs, then I receive activity, agent, input, output, timestamp, and membrane health for every governed operation. */
		}

		use case <'US7'> {
			doc /* As a spec author, I translate this SPEC to Turtle via `specl-translate`, validate it against the shipped SHACL shapes, and publish a maturity badge in the README. */
			actor role : Personas::'P7';
			comment benefit /* spec quality is machine-measurable and visible to external consumers */
			comment acceptance1 /* Given docs/SPEC.md, when specl-translate and specl-validate score are run, then a maturity percentage and SVG badge artifact are produced and the spec's structural integrity is asserted by SHACL. */
		}
	}

	package Personas {
		doc /* Who the user stories are about. Declared once and referenced by identifier so that two stories about the same person share a node rather than a spelling — `role:` takes `P3`, never "operator-tool builder", because minting from the surface string would make "operator-tool builder" and "Operator-Tool Builder" two personas with nothing reporting it. */

		part def <'P1'> :> Persona {
			doc /* Knowledge engineer */
			@Labels { prefLabel = "knowledge engineer"; altLabel = "ontologist"; }
		}

		part def <'P2'> :> Persona {
			doc /* Systems integrator */
			@Labels { prefLabel = "systems integrator"; }
		}

		part def <'P3'> :> Persona {
			doc /* Operator-tool builder */
			@Labels { prefLabel = "operator-tool builder"; altLabel = "console developer"; }
		}

		part def <'P4'> :> Persona {
			doc /* Platform engineer */
			@Labels { prefLabel = "platform engineer"; }
		}

		part def <'P5'> :> Persona {
			doc /* Agent author */
			@Labels { prefLabel = "agent author"; altLabel = "agent developer"; }
		}

		part def <'P6'> :> Persona {
			doc /* Data steward */
			@Labels { prefLabel = "data steward"; }
		}

		part def <'P7'> :> Persona {
			doc /* Spec author */
			@Labels { prefLabel = "spec author"; }
		}
	}

	package Agents {
		doc /* Who is accountable for an item. `owner:` takes an identifier for the same reason `role:` does: held as a literal it was a spelling repeated across items and joinable only by string equality. */

		part def <'AG1'> :> Agent {
			doc /* Zach Welz */
			@Labels { prefLabel = "zwelz3"; }
		}
	}

	package 'Design Considerations' {
		item <'DN1'> : DesignConsideration {
			doc /* The dataset is the holarchy. Python methods are convenience over SPARQL, not a separate object model. Dataclasses returned from queries are ephemeral views, not persistent state. */
		}

		item <'DN2'> : DesignConsideration {
			doc /* Named graphs are hypergraphs. Recognizing this subsumes the RDF-vs-LPG distinction and makes the four-graph model a natural consequence of standard RDF 1.1 semantics. */
		}

		item <'DN3'> : DesignConsideration {
			doc /* SPARQL is the primary control surface. Python handles only what SPARQL cannot express (Dijkstra path ranking, template rendering, pipeline orchestration). */
		}

		item <'DN4'> : DesignConsideration {
			doc /* Minimal dependencies. The hard deps are rdflib and pyshacl. Optional extras add jupyter, aiohttp (Fuseki), owlrl (entailment), and visualization widgets. pydantic was removed in 0.6.0; the library uses plain dataclasses with `_DictMixin.to_dict()` for serialization. */
		}

		item <'DN5'> : DesignConsideration {
			doc /* PROV-O for activity-level provenance. Graph-to-graph derivation via `prov:wasDerivedFrom`. Holon-to-holon structural dependency via `cga:derivedFrom`. These are distinct concepts and both exist. */
		}

		item <'DN6'> : DesignConsideration {
			doc /* SHACL shapes, not OWL axioms, for constraint checking. Reasoner-free by design; entailment is optional via the `owlrl` extra. */
		}

		item <'DN7'> : DesignConsideration {
			doc /* Nested Turtle notation everywhere the library emits RDF. Predicates grouped with `;`, object lists with `,`. No verbose explicit-triple form in examples, fixtures, or docs. */
		}
	}

	package Comments {
		item <'C1'> : SpecificationComment {
			doc /* The four layers (interior, boundary, projection, context) are explicit in the ontology as `cga:LayerRole` individuals (`cga:InteriorRole`, `cga:BoundaryRole`, `cga:ProjectionRole`, `cga:ContextRole`) and as bridging properties (`cga:hasInterior` etc. as sub-properties of `cga:hasLayer`). The model accommodates multiple graphs per role. */
		}

		item <'C2'> : SpecificationComment {
			doc /* The registry graph (`urn:holarchy:registry`) in R9 proposals refers to a cross-cutting catalog graph for holarchy-level declarations. It is distinct from per-holon layer graphs and is declared at the holarchy level, not the holon level. */
		}

		item <'C3'> : SpecificationComment {
			doc /* `holonic-console` is the primary downstream consumer driving the 0.3.1 API additions. Its stage 2 work (sigma.js neighborhood view, portal browser, provenance feed) is the functional proof for R6. */
		}

		item <'C4'> : SpecificationComment {
			doc /* `specl` provides the SHACL validation of this SPEC itself. The spec is dogfood: the library under development is specified using a tool whose ontology was co-designed with it. */
		}

		item <'C5'> : SpecificationComment {
			doc /* Cagle's "The Graph as State Machine" (*The Inference Engineer*, April 2026) frames a holonic graph as a graph-level state machine where the four layers map to Scene / Boundary / Event / Projection and `sh:SPARQLRule` is the transition function driven by a clock-triggered tick. The library today implements the four layers structurally but operates event-triggered (portal traversals invoked by callers) rather than clock-triggered. Whether to add a tick primitive is captured as OQ8. */
		}

		item <'C6'> : SpecificationComment {
			doc /* Provisional clauses in 0.9.0. A requirement whose first nested bullet begins "Provisional (C6)" shipped in 0.9.0 without the maintainer's first-hand confirmation, which rule 6 of `AGENTS.md` requires for a MUST or SHOULD clause and for a change to the ontology. The bullet names the parts of the requirement that 0.9.0 added or changed and that are not confirmed. The library implements and tests a Provisional clause as it does any other clause. Each Provisional clause is to be confirmed in 0.10.0, and the 0.9.0 section of `CHANGELOG.md` lists each one under Known issues (holonic#110). */
		}
	}

	package 'Open Questions and Gaps (flag for follow-up)' {
		item <'OQ1'> : OpenQuestion {
			doc /* Registry-graph typing vs holon-graph-as-holon. If typed graphs (R9.1) are adopted, should the registry graph itself be typed as `cga:RegistryGraph`, and should it be modeled as the interior of a `RegistryHolon`? Bootstrapping implications unresolved. */
			ref part :>> owner : Agents::'AG1';
			comment recommendation /* Type the registry graph explicitly as cga:RegistryRole (shipped in 0.3.4); defer the registry-as-holon question until after R9.1 ships. */
			@QuestionRecord { status = QuestionStatusKind::resolved; }
		}

		item <'OQ2'> : OpenQuestion {
			doc /* Subclass vs flat+roles for graph categories. `cga:InteriorGraph rdfs:subClassOf cga:HolonicGraph` versus `?g a cga:HolonicGraph ; cga:graphRole cga:InteriorRole`. Subclass is terser in queries; flat+roles supports multi-role graphs cleanly (e.g. a graph that is both an interior and a provenance aggregate). */
			ref part :>> owner : Agents::'AG1';
			comment recommendation /* Adopt flat+roles because the dual-role case is real (see cga:AggregateHolon); cost is one extra triple pattern per query. Shipped in 0.3.4 via D-0.3.4-1. */
			@QuestionRecord { status = QuestionStatusKind::resolved; }
		}

		item <'OQ3'> : OpenQuestion {
			doc /* Scope resolution ordering configurability. The proposed order (self → portal neighbors → siblings → parent → wider) serves network-proximity queries. Containment-first ordering serves governance queries. Reverse portal distance serves debugging queries. */
			ref part :>> owner : Agents::'AG1';
			comment recommendation /* Default to network-proximity; accept an order= parameter on resolve() taking a strategy enum. Shipped in 0.3.4 with three modes: network, reverse-network, containment. */
			@QuestionRecord { status = QuestionStatusKind::resolved; }
		}

		item <'OQ4'> : OpenQuestion {
			doc /* Class-inventory staleness strategy. Materialized inventory in the registry needs a refresh policy: synchronous (slow writes), asynchronous (fast writes, stale reads), on-demand (explicit refresh), or TTL-based (configurable staleness). */
			ref part :>> owner : Agents::'AG1';
			comment recommendation /* Per-HolonicDataset strategy at construction time. Shipped in 0.3.3 with eager and off modes; lazy mode deferred to R9.12 gated on usage evidence. Resolved: that evidence never arrived, and the absence of usage was itself the determining criterion, so the gate answered the question rather than deferring it. Eager and off remain the shipped modes; reopen only if a consumer produces the usage R9.12 was waiting on. */
			@QuestionRecord { status = QuestionStatusKind::resolved; }
		}

		item <'OQ5'> : OpenQuestion {
			doc /* Graph-level metadata write amplification. If every portal traversal updates `cga:interiorTripleCount` and last-modified in the registry, write amplification dominates in high-throughput pipelines. */
			ref part :>> owner : Agents::'AG1';
			comment recommendation /* Make metadata updates opt-in via a constructor kwarg. Shipped in 0.3.3 as metadata_updates="eager"|"off" on HolonicDataset. */
			@QuestionRecord { status = QuestionStatusKind::resolved; }
		}

		item <'OQ6'> : OpenQuestion {
			doc /* Protocol rename (`GraphBackend` to `HolonicStore`). Resolved in 0.4.0 via R9.8, R9.9. Deprecated alias removed in 0.5.0 via R9.18. */
			ref part :>> owner : Agents::'AG1';
			comment recommendation /* Renamed in 0.4.0 via R9.8 and R9.9; the deprecated GraphBackend alias was removed in 0.5.0 via R9.18. No further action. */
			@QuestionRecord { status = QuestionStatusKind::resolved; }
		}

		item <'OQ7'> : OpenQuestion {
			doc /* Federation semantics across multiple registries are out of scope for 0.3.x. Open question preserved because the typed-graph design (R9.1) should not close the door on registry-to-registry declarations like `cga:federatesWith`. */
			ref part :>> owner : Agents::'AG1';
			comment recommendation /* Defer to 0.5.0 design session; ensure R9.3's typed-graph vocabulary leaves room for a future federation property without schema migration. */
			@QuestionRecord { status = QuestionStatusKind::deferred; }
		}

		item <'OQ8'> : OpenQuestion {
			doc /* Graph-level tick semantics and transition rules. Cagle's "The Graph as State Machine" (*The Inference Engineer*, April 2026) frames a holonic graph as a graph-level state machine in the Game-of-Life sense: Scene Graph (interior state), Boundary Graph (SHACL rules including `sh:SPARQLRule` transition functions), Event Graph (PROV-O transition history), and Projection Graph (external observation). The library implements all four layers structurally but does not implement a tick — portal traversals are event-triggered rather than clock-triggered, and SHACL is used for validation rather than for `$this`-based transformation rules. A future `HolonicDataset.tick()` primitive could fire SHACL transition rules across the whole holarchy, either accumulating PROV-O activities into the Event Graph or mutating the Scene Graph directly via SPARQL UPDATE. Whether to add this is a distinct architectural question from anything currently in the roadmap; adopting it would extend the library from a read-heavy, portal-triggered coordination layer into a living-system model with continuous dynamics. */
			ref part :>> owner : Agents::'AG1';
			comment recommendation /* Wait for Part 2 of the Cagle series (Active Inference / Free Energy Principle) to land before committing to a tick API. Evaluate whether a tick is the right primitive or whether something finer-grained (an active-inference step, an energy-minimization iteration) is more apt. If pursued at all, target a `holonic.contrib` experimental module first to test the pattern without committing the core ontology. No release slot assigned; this may or may not be implemented. */
			@QuestionRecord { status = QuestionStatusKind::deferred; }
		}

		item <'OQ9'> : OpenQuestion {
			doc /* DOM-style event propagation as a coordination model. Cagle proposes (LinkedIn thread, April 2026) that plural-orchestrator coordination can be resolved by treating the holarchy as a structure over which events propagate in the W3C Document Object Model's capture/target/bubble pattern. Under this framing: the containing holon makes no expectations on child interiors (opacity is first-class); external events arrive at a holon and are either consumed, delegated to children via portals, or ignored after propagation completes; "eventually ignored" is a legitimate outcome rather than a failure mode. This is distinct from OQ8's tick proposal — event propagation is structural (who receives an event depends on the containment topology) rather than clock-triggered. The library today implements something DOM-adjacent via portal traversal and multi-hop path finding, but does not expose explicit event-dispatch semantics. Open questions surface immediately when mapping DOM to holons: DOM events are synchronous and the DOM is a strict tree, whereas a federated holarchy is asynchronous and a containment graph may have multiple portal paths between two holons. Whether to adopt the DOM framing as library architecture, as a mental model for explaining existing capabilities, or neither, remains open. */
			ref part :>> owner : Agents::'AG1';
			comment recommendation /* Before any implementation, verify whether the existing portal-traversal API strains under real use cases that DOM-style event dispatch would address more naturally. If strain emerges, the design question becomes: extend existing portal semantics with explicit event-phase hooks (capture/target/bubble), add a dedicated `dispatch_event` API parallel to `traverse`, or adopt the DOM model as framing while keeping the current API unchanged. The documentation at `docs/source/dom-comparison.md` establishes the mental-model mapping without committing to implementation. No release slot assigned; this may or may not be implemented. */
			@QuestionRecord { status = QuestionStatusKind::deferred; }
		}

		item <'OQ10'> : OpenQuestion {
			doc /* Upper-ontology alignment (BFO/CCO, gist). The CGA ontology's structural core (Holon, Portal, LayerGraph) is genuinely novel and does not reduce cleanly to existing upper-ontology categories. A holon is not a BFO Continuant, not an Occurrent, not a gist Content — it is a structural container with an inside/outside distinction, layer-scoped named graphs, and a membrane. Forcing it into an upper-ontology branch would misrepresent what it is. The governance vocabulary (DataDomain, BusinessProcess, ExternalSystem, Capability) maps more naturally to established categories (CCO Agent, CCO InformationBearingEntity, gist Organization). The recommended approach is alignment-not-import: ship optional alignment modules (`cga-bfo-alignment.ttl`, `cga-gist-alignment.ttl`) that downstream consumers load when interoperability with a specific upper ontology is required. The core ontology stays standalone, reasoner-free, and philosophically uncommitted. BFO/CCO alignment supports consumers in regulated industries (ISO 21838-2); gist alignment supports commercial enterprise consumers. Both can be developed in parallel without affecting the core. */
			ref part :>> owner : Agents::'AG1';
			comment recommendation /* Develop alignment modules as separate Turtle files under `src/holonic/ontology/`. Use `skos:broadMatch` / `skos:closeMatch` in the core ontology for lightweight cross-referencing without owl:imports. Document the alignment rationale in `docs/source/ontology.md`. Gated on a concrete downstream consumer requesting BFO or gist compatibility. */
			@QuestionRecord { status = QuestionStatusKind::open; }
		}

		item <'OQ11'> : OpenQuestion {
			doc /* SHACL target-class validation gap for fail-on-breach. Standard SHACL `sh:targetClass` validates only instances of the target class; when no instances exist, validation reports conformant. This means `fail_on_breach=True` cannot detect the case where a portal injects data of the WRONG type (e.g. `bad:Wrong` instead of `good:Required`). The membrane reports INTACT because there are no `good:Required` instances to validate against. The `fail_on_breach` mechanism (R9.28) is correctly implemented for cases where SHACL does report violations. Closing this gap requires one of: (a) non-standard SHACL interpretation where boundary shapes assert minimum cardinality on target-class instances, not just properties; (b) a pre-validation check that verifies at least one instance of each `sh:targetClass` exists in the interior after injection; (c) custom SPARQL-based validation in addition to SHACL. Two tests in `test_verified_gaps.py` are marked `xfail` pending resolution. This is a critical design decision because it affects whether `fail_on_breach` provides meaningful protection against schema-mismatch errors, not just constraint violations within the correct schema. */
			ref part :>> owner : Agents::'AG1';
			comment recommendation /* Resolved in 0.9.0 by R3.7 (D-0.9.0-2) with a variant of approach (c) rather than (b). Option (b) fails a valid interior that has no instances of some class yet. Instead, membrane validation reports each typed node that no shape targets; a fail-closed traversal treats the nodes it injected as violations unless the holon permits their type, and the two tests in `test_verified_gaps.py` pass without `xfail`. */
			@QuestionRecord { status = QuestionStatusKind::resolved; }
		}
	}

	package <'Appendix A'> 'Suggested Namespaces' {
		attribute cga : String = "urn:holonic:ontology:";
		attribute prov : String = "http://www.w3.org/ns/prov#";
		attribute sh : String = "http://www.w3.org/ns/shacl#";
		attribute owl : String = "http://www.w3.org/2002/07/owl#";
		attribute rdfs : String = "http://www.w3.org/2000/01/rdf-schema#";
		attribute dcterms : String = "http://purl.org/dc/terms/";
		attribute schema : String = "https://schema.org/";
		attribute skos : String = "http://www.w3.org/2004/02/skos/core#";
	}

	package <'Appendix B'> 'Module Map (0.9.0)' {
		comment moduleMap /*
		 * src/holonic/
		 * ├── __init__.py            re-exports HolonicDataset, models, ontology loaders
		 * ├── client.py              HolonicDataset — the primary API surface
		 * ├── model.py               HolonInfo, PortalInfo, PortalTemplateInfo, MembraneResult, ShapeViolation, AuditTrail, SurfaceReport
		 * ├── console_model.py       HolonSummary, HolonDetail, NeighborhoodGraph, PortalSummary, ...
		 * ├── sparql.py              SPARQL templates as named string constants
		 * ├── projections.py         CONSTRUCT_STRIP_TYPES, project_to_lpg, ProjectionPipeline
		 * ├── backends/
		 * │   ├── store.py           HolonicStore protocol + AbstractHolonicStore ABC
		 * │   ├── rdflib_backend.py  in-memory rdflib.Dataset backend
		 * │   ├── fuseki_backend.py  Apache Jena Fuseki HTTP backend
		 * │   └── _fuseki_client.py  low-level HTTP helpers
		 * ├── ontology/
		 * │   ├── cga.ttl            CGA ontology (holons, portals, layers, governance)
		 * │   └── cga-shapes.ttl     SHACL shapes (membrane validation scaffolding)
		 * ├── viz/
		 * │   ├── graph_builder.py   build visualization-ready graph structures
		 * │   ├── formatters.py      text/table formatters
		 * │   ├── provenance.py      provenance visualization helpers
		 * │   ├── styles.py          color/shape palettes
		 * │   └── widgets.py         ipywidgets composite displays
		 * └── test/                  pytest suite (all run against RdflibBackend)
		 */
	}
}
