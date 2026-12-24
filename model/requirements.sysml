package HolonicRequirements {
	private import ModelingMetadata::*;
	private import VerificationCases::*;
	private import WeftProfile::*;
	private import SpecificationConcepts::*;

	package <'R1'> 'Four-Graph Model' {
		requirement <'R1.1'> {
			doc /* Each holon MUST have an IRI that threads through four named-graph layers: interior, boundary, projection, and context. */
			comment acceptance1 /* Given a fresh HolonicDataset, when add_holon(iri, label) is called, then the holon's IRI is registered as cga:Holon and its four layer graphs resolve via cga:hasInterior, cga:hasBoundary, cga:hasProjection, and cga:hasContext. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "HolonicDataset";
				governs = "cga:Holon";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_deprecation_and_dispatch.py::test_add_holon_without_holon_type";
			}
		}

		requirement <'R1.2'> {
			doc /* A holon MAY have multiple named graphs in any one layer role (e.g. `urn:holon:x/interior/radar` and `urn:holon:x/interior/fusion`); operations that read a layer MUST treat the set as a union. */
			comment acceptance1 /* Given a holon with two interior graphs added with different graph_iri values, when a SPARQL union query ranges over GRAPH ?g patterns, then triples from both graphs match. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "HolonicDataset";
				governs = "cga:LayerRole";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_client_projections.py::TestProjectHolon::test_multiple_interiors_are_merged";
			}
		}

		requirement <'R1.3'> {
			doc /* Layer membership MUST be declared via `cga:hasInterior`, `cga:hasBoundary`, `cga:hasProjection`, `cga:hasContext`. Layer graph IRIs MUST be discoverable by SPARQL from the holon IRI; discovery by IRI suffix convention is forbidden as a correctness mechanism. */
			comment acceptance1 /* Given a holon with all four layers populated, when the registry is queried with SPARQL following cga:hasInterior et al., then every layer graph IRI is returned without relying on string patterns. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset", "cga.ttl");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_holon.py::TestAllLayers::test_all_four_layers_on_one_holon";
			}
		}

		requirement <'R1.4'> {
			doc /* The library MUST NOT flatten named graphs to a single default graph at any layer in the stack. Every triple belongs to a named graph. */
			comment acceptance1 /* Given any library-mediated write, when inspecting the backend's default graph, then no triples produced by the library appear there. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset", "HolonicStore");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_backend.py::TestNoDefaultGraphFlattening::test_full_lifecycle_writes_nothing_to_the_default_graph";
			}
		}
	}

	package <'R2'> 'Store Protocol' {
		requirement <'R2.1'> {
			doc /* A `HolonicStore` protocol MUST provide quad-aware named-graph CRUD (`graph_exists`, `get_graph`, `put_graph`, `post_graph`, `delete_graph`, `parse_into`, `list_named_graphs`) and SPARQL dispatch (`query`, `construct`, `ask`, `update`). */
			comment acceptance1 /* Given an RdflibBackend instance, when isinstance checked against HolonicStore, then the check passes; every listed method exists and accepts the declared signature. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicStore", "RdflibBackend", "FusekiBackend");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_backend.py::TestProtocolConformance::test_rdflib_backend_implements_protocol";
			}
		}

		requirement <'R2.2'> {
			doc /* An in-memory backend (`RdflibBackend`) MUST be shipped so the library is usable with no running server. */
			comment acceptance1 /* Given only the base `pip install holonic`, when HolonicDataset() is called without arguments, then a working instance is returned with RdflibBackend bound as the default. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "RdflibBackend";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_backend.py::TestRdflibBackend";
			}
		}

		requirement <'R2.3'> {
			doc /* An HTTP backend (`FusekiBackend`) MUST be shipped for Apache Jena Fuseki via SPARQL 1.1 and the W3C Graph Store Protocol. */
			comment acceptance1 /* Given a running Fuseki server, when FusekiBackend(url, dataset=ds) is instantiated and used with HolonicDataset, then CRUD and SPARQL operations round-trip through HTTP against the server. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "FusekiBackend";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_fuseki_integration.py::TestFusekiRoundTrip";
			}
		}

		requirement <'R2.4'> {
			doc /* `FusekiBackend` MUST accept `extra_headers` at construction so external orchestrators can pass bearer tokens, mTLS hints, or tenant identifiers through to Fuseki. */
			comment acceptance1 /* Given FusekiBackend(url, dataset=ds, extra_headers={"Authorization": "Bearer x"}), when any HTTP request is issued, then the header is present on the outbound request. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("FusekiBackend", "_fuseki_client");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_methods.py::TestFusekiBackendExtraHeaders::test_fuseki_client_stores_extra_headers";
			}
		}

		requirement <'R2.5'> {
			doc /* The protocol MUST remain synchronous. Async consumers wrap calls in their own thread-pool bridge; an async variant, if added, MUST be a separate protocol and not replace the sync one. */
			comment acceptance1 /* Given the HolonicStore protocol definition, when method signatures are inspected, then none are declared with async def and no awaitables are returned. */
			comment verifiedBy1 /* src/holonic/backends/store.py (structural, enforced by type system) */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "HolonicStore";
			}
			@VerificationMethod { kind = VerificationMethodKind::inspect; }
		}

		requirement <'R2.6'> {
			doc /* Backend method return types MUST use `rdflib.Graph` for CONSTRUCT and graph-fetch operations to preserve rdflib's serialization, iteration, and SPARQL evaluation surface. */
			comment acceptance1 /* Given store.get_graph() or store.construct() is called, when the return value is inspected, then it is an rdflib.Graph instance supporting serialize(), iteration, and further SPARQL queries. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicStore", "RdflibBackend", "FusekiBackend");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_client_projections.py::TestRawSparqlPassthrough::test_construct_returns_graph";
			}
		}
	}

	package <'R3'> 'CGA Ontology and Membrane Validation' {
		requirement <'R3.1'> {
			doc /* The package MUST ship the Context-Graph Architecture (CGA) ontology (`cga.ttl`) and SHACL shapes (`cga-shapes.ttl`) as package data. */
			comment acceptance1 /* Given `pip install holonic`, when the package is introspected, then both TTL files are present as resources under holonic.ontology and parse cleanly with rdflib. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("cga.ttl", "cga-shapes.ttl", "package-data declaration");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_ontology.py::TestOntologyFilesExist";
			}
		}

		requirement <'R3.2'> {
			doc /* The ontology MUST define `cga:Holon` and its functional subclasses (`cga:DataHolon`, `cga:AlignmentHolon`, `cga:AgentHolon`, `cga:GovernanceHolon`, `cga:AggregateHolon`, `cga:IndexHolon`), `cga:Portal` and its subclasses (`cga:TransformPortal`, `cga:IconPortal`, `cga:SealedPortal`), `cga:LayerGraph`, and `cga:LayerRole`. Portal subtype semantics MUST be enforced by SHACL shapes in `cga-shapes.ttl`: `cga:TransformPortal` requires exactly one `cga:constructQuery`; `cga:IconPortal` and `cga:SealedPortal` must not carry `cga:constructQuery` (carrying one is semantically incoherent because an IconPortal is purely referential and a SealedPortal blocks traversal). */
			comment acceptance1 /* Given cga.ttl, when SPARQL queries every declared class, then all listed class IRIs are returned with their subclass relationships intact. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "cga.ttl";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_ontology.py::TestOntologyAutoLoaded";
				decidedBy = "decision:D-0.4.2-4";
			}
		}

		requirement <'R3.3'> {
			doc /* The ontology MUST use RDFS plus minimal OWL (class hierarchy, domain/range). The library MUST NOT depend on an OWL reasoner for correctness of any method. */
			comment acceptance1 /* Given an rdflib-backed HolonicDataset, when the entailment extra is not installed, then every library method produces correct results without a reasoner. */
			comment verifiedBy1 /* src/holonic/test/ (entire suite runs without owlrl installed) */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("cga.ttl", "HolonicDataset");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
		}

		requirement <'R3.4'> {
			doc /* `validate_membrane(holon_iri)` MUST run pyshacl against the union of the holon's interior graphs using the union of its boundary graphs and MUST return a `MembraneResult` with one of `Intact` / `Weakened` / `Compromised`. pyshacl MUST run with SHACL Advanced Features, so that a shape whose focus nodes a SPARQL-based target selects (`sh:target` with an `sh:SPARQLTarget`, or with an instance of an `sh:SPARQLTargetType`) is applied. Membrane validation MUST NOT run SHACL rules: the `sh:rule` triples of the boundary MUST be left out of the shapes graph pyshacl receives, a warning that gives their number and names the shapes that declare them MUST be logged when the boundary declares one, and the interior MUST NOT be written. `dry_run()` MUST apply the same rule. */
			comment note1 /* Provisional (C6): the requirements, which 0.9.0 added, that pyshacl run with SHACL Advanced Features; that membrane validation leave out the boundary's `sh:rule` triples with no option to run them, log a warning that gives their number and names the shapes that declare them, and not write the interior; and that `dry_run()` apply the same rule. */
			comment acceptance1 /* Given a holon whose interior violates a boundary shape, when validate_membrane is called, then result.health is MembraneHealth.Compromised and result.violations lists the specific SHACL failures. */
			comment acceptance2 /* Given a boundary shape whose `sh:SPARQLTarget` selects an interior node that violates the shape, when validate_membrane or dry_run is called, then result.health is MembraneHealth.Compromised. */
			comment acceptance3 /* Given that shape with an `sh:rule` that would add the value the node lacks, when validate_membrane is called, then result.health is MembraneHealth.Compromised, a warning gives the number of ignored rules and names the shape, and the interior graph is unchanged. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset.validate_membrane", "HolonicDataset.dry_run", "holonic._membrane.run_shacl", "MembraneResult");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:137";
				validatedBy = ("test:src/holonic/test/test_membrane.py::TestMembraneValidation::test_compromised_membrane", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_violation_of_the_shape_compromises_the_membrane", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_dry_run_applies_the_shape_to_the_projection", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_rules_do_not_run", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_run_shacl_leaves_the_shapes_graph_its_rules");
				decidedBy = "decision:D-0.9.0-14";
			}
		}

		requirement <'R3.5'> {
			doc /* Membrane health MUST be recordable in the context graph as `cga:membraneHealth` on a `prov:Activity`. */
			comment acceptance1 /* Given a governed traversal with validate=True, when the activity is read from the context graph, then cga:membraneHealth is present and matches the MembraneResult.health value. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset.record_validation", "cga.ttl");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_audit.py::TestCollectAuditTrail::test_validation_recorded_in_trail";
			}
		}

		requirement <'R3.6'> {
			doc /* Membrane validation MUST fail closed on SHACL result severity. A result whose `sh:resultSeverity` is `sh:Violation`, or is absent, or is any term other than `sh:Warning` and `sh:Info`, MUST be counted as a violation; `sh:Warning` results MUST lower health to `Weakened`; `sh:Info` results MUST be reported in `MembraneResult.infos` and MUST NOT lower health. `MembraneResult.conforms` MUST be false exactly when the SHACL report holds a result above `sh:Info`. `validate_membrane()` and `dry_run()` MUST apply the same rule. */
			comment note1 /* Provisional (C6): the whole requirement, which 0.9.0 added. */
			comment acceptance1 /* Given a boundary shape that declares a custom severity and an interior that violates it, when `traverse()` is called with `fail_on_breach=True`, then `MembraneBreachError` is raised. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("holonic.client._parse_shacl_report", "holonic.client._health_from_report", "MembraneResult");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:137";
				validatedBy = ("test:src/holonic/test/test_membrane.py::TestSeverityFailsClosed", "test:src/holonic/test/test_membrane.py::TestConformsAgreesAcrossCallers");
				decidedBy = ("decision:D-0.9.0-1", "decision:D-0.9.0-20");
			}
		}

		requirement <'R3.7'> {
			doc /* Membrane validation MUST report each typed interior node that no boundary shape targets as an `UntargetedNode` in `MembraneResult.untargeted`. A node is targeted when it is a focus node that pyshacl with SHACL Advanced Features selects for some boundary shape: through SHACL Core targets (`sh:targetClass` with `rdfs:subClassOf*` in the data graph, implicit class targets, `sh:targetNode`, `sh:targetSubjectsOf`, `sh:targetObjectsOf`) or through SPARQL-based targets, whose `sh:select` query is evaluated over the interior. A shape with `sh:deactivated true` targets no node, and its targets MUST NOT be evaluated. When the targets of a shape cannot be evaluated, membrane validation MUST raise `ShapeTargetError` naming the shape, and MUST NOT treat the shape as targeting no node. The targets cannot be evaluated when an `sh:target` value has no type, or no type that names a SPARQL target type (an `sh:JSTargetType` instance included); when it is an `sh:JSTarget`, since SHACL-JS is not enabled; or when an `sh:select` does not parse, fails to evaluate, does not project `?this` whether or not it returns a row, or calls a SHACL function that the boundary declares (a subject typed `sh:Function`, `sh:SPARQLFunction`, or `sh:JSFunction`). A call is a function call anywhere in the parsed query, inside `EXISTS` and `NOT EXISTS` patterns included, not a mention of the function's IRI in another position. A class named by `cga:permitsType` in the holon's boundary, and its subclasses, MUST be exempt. The severity MUST be the holon's `cga:untargetedTypeSeverity` when declared, resolved as R3.6 resolves SHACL severities; otherwise Info for `validate_membrane()` and `dry_run()`, and Violation for the nodes `traverse(fail_on_breach=True)` injects. When the holon's boundary graphs state two or more distinct values of `cga:untargetedTypeSeverity` for the holon, membrane validation MUST raise `ValueError` and MUST NOT choose one of the values. */
			comment note1 /* Provisional (C6): the whole requirement, which 0.9.0 added, including the conditions under which `ShapeTargetError` is raised and the ontology terms `cga:permitsType` and `cga:untargetedTypeSeverity`. */
			comment acceptance1 /* Given a portal that injects a node whose type no boundary shape targets, when `traverse()` is called with `fail_on_breach=True`, then `MembraneBreachError` is raised and the target interior is unchanged. */
			comment acceptance2 /* Given a boundary whose only shape has an `sh:SPARQLTarget` that selects one of two typed interior nodes, when validate_membrane is called, then result.untargeted lists the other node. */
			comment acceptance3 /* Given a boundary shape whose `sh:SPARQLTarget` query does not project `?this` and selects no row, when validate_membrane is called, then `ShapeTargetError` is raised naming the shape. */
			comment acceptance4 /* Given a boundary shape whose `sh:target` value has no type, has a type that is not a SPARQL target type, or is an `sh:JSTarget`, when validate_membrane or dry_run is called, then `ShapeTargetError` is raised naming the shape. */
			comment acceptance5 /* Given a boundary that declares a SHACL function and a shape whose `sh:SPARQLTarget` query calls it, by IRI or by a prefixed name under any declared prefix, when validate_membrane is called, then `ShapeTargetError` is raised naming the function; given a query that uses the function's IRI only as a predicate, then no error is raised. */
			comment acceptance6 /* Given a boundary whose only shape has `sh:deactivated true` and an `sh:SPARQLTarget` that would select an injected node, when `traverse()` is called with `fail_on_breach=True`, then `MembraneBreachError` is raised for the untargeted node; when the injection also holds a node of another type that no shape selects, naming only the first node's type with `cga:permitsType` still raises, and naming both types lets the traversal succeed with health Intact. */
			comment acceptance7 /* Given a boundary that states `sh:Info` and `sh:Violation` as the holon's `cga:untargetedTypeSeverity`, in one boundary graph or in two, when `traverse()` is called with `fail_on_breach=True`, then `ValueError` is raised and the target interior is unchanged, whatever the order of the graphs and the process's hash seed. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("holonic._membrane.find_untargeted", "holonic._membrane.target_focus_nodes", "holonic._membrane.untargeted_policy", "UntargetedNode", "MembraneResult", "ShapeTargetError");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:137";
				validatedBy = ("test:src/holonic/test/test_membrane.py::TestUntargetedTypes", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_node_the_target_does_not_select_is_untargeted", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_that_fails_to_evaluate_raises", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_without_this_raises_when_it_selects_no_row", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_that_calls_a_declared_shacl_function_raises", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_type_that_calls_a_declared_shacl_function_raises", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_that_names_a_declared_function_as_a_predicate_is_allowed", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_call_inside_an_exists_pattern_raises", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_call_in_any_target_of_a_shape_raises", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_every_target_query_of_a_shape_is_checked_in_order", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_target_focus_nodes_binds_no_prefix_in_the_data_graph", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_may_use_a_prefix_the_data_graph_binds", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_of_no_evaluable_kind_raises", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_deactivated_shape_selects_nothing_and_is_not_evaluated", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_fail_on_breach_rejects_a_node_only_a_deactivated_shape_selects", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_permitting_the_selected_type_leaves_other_types_untargeted", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_permitting_every_untargeted_type_restores_the_outcome_of_a_deactivated_shape", "test:src/holonic/test/test_ontology.py::TestShapesAsBoundary::test_the_shipped_shapes_validate_an_interior_without_raising");
				decidedBy = ("decision:D-0.9.0-2", "decision:D-0.9.0-14", "decision:D-0.9.0-20");
			}
		}

		requirement <'R3.8'> {
			doc /* `MembraneResult.focus_node_counts` MUST give each boundary node shape that is named by an IRI and has a target, under the shape's IRI, the number of focus nodes its targets select in the validated data, as R3.7 determines them, and `0` when they select none. A shape has a target when it has a value of `sh:targetClass`, `sh:targetNode`, `sh:targetSubjectsOf`, `sh:targetObjectsOf`, or `sh:target`, or when it is also an `rdfs:Class` or an `owl:Class` and so an implicit class target. A shape with `sh:deactivated true`, a property shape, a shape that is a blank node, and a shape without a target MUST NOT have an entry. `validate_membrane()` and `dry_run()` MUST fill it, `dry_run()` over the interior merged with the projection. */
			comment acceptance1 /* Given a boundary with a node shape whose `sh:SPARQLTarget` selects two interior nodes and a node shape whose target selects none, when validate_membrane is called, then result.focus_node_counts gives the first 2 and the second 0, gives a node shape that is an implicit class target the number of instances of its class, and gives no entry to a deactivated shape, a property shape, or a blank-node shape. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("MembraneResult", "holonic._membrane.node_shape_counts", "HolonicDataset.validate_membrane", "HolonicDataset.dry_run");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = ("test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_counts_give_each_node_shape_its_focus_nodes", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_dry_run_counts_the_merged_interior", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_type_parameterized_query_selects_focus_nodes");
				decidedBy = "decision:D-0.9.0-14";
			}
		}
	}

	package <'R4'> 'Portal and Traversal Semantics' {
		requirement <'R4.1'> {
			doc /* Portals MUST be first-class RDF entities stored in boundary graphs with `cga:sourceHolon`, `cga:targetHolon`, and (for `cga:TransformPortal`) `cga:constructQuery`. `add_portal` MUST raise `ValueError` and write nothing when the graph it would write the declaration to is the registry graph, whether that graph is `graph_iri` or, when `graph_iri` is omitted, `<source_iri>/boundary`. `add_portal_template` MUST do the same when the graph is `graph_iri` or, when `graph_iri` is omitted, `<holon_iri>/boundary`. Each method MUST compare the string forms of the two IRIs and MUST make the check before it reads the store. */
			comment note1 /* Provisional (C6): the refusal of the registry graph by `add_portal` and `add_portal_template`, which 0.9.0 added. */
			comment acceptance1 /* Given add_portal(iri, source, target, construct_query, label), when the registry is queried, then the portal is found with cga:sourceHolon, cga:targetHolon, and cga:constructQuery as RDF triples. Given `add_portal` or `add_portal_template` called with `graph_iri` set to the registry graph's IRI as a `str`, a `URIRef`, or a `Literal`, or with a registry IRI given as a `URIRef`, then `ValueError` is raised before the store is read, no graph changes, and no portal or template is found. Given a dataset whose registry graph's IRI is the default graph of `add_portal` or `add_portal_template`, when either is called without `graph_iri`, then `ValueError` is raised before the store is read, no graph changes, and no portal or template is found. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset.add_portal", "HolonicDataset.add_portal_template");
				governs = ("cga:Portal", "cga:TransformPortal");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:137";
				validatedBy = ("test:src/holonic/test/test_console_methods.py::TestGetPortal::test_returns_construct_query", "test:src/holonic/test/test_portal.py::TestDeclarationWrittenToTheRegistryGraph::test_the_registry_as_graph_iri_is_refused", "test:src/holonic/test/test_portal.py::TestDeclarationWrittenToTheRegistryGraph::test_the_registry_as_the_default_graph_is_refused");
				decidedBy = ("decision:D-0.9.0-12", "decision:D-0.9.0-13");
			}
		}

		requirement <'R4.2'> {
			doc /* Portal discovery MUST be SPARQL-driven (`find_portals_from`, `find_portals_to`, `find_portal`, `find_path`). Python-side iteration over cached portal objects is forbidden. `find_portals_from`, `iter_portals_from`, `find_portals_to`, and `iter_portals_to` MUST return one `PortalInfo` per portal and endpoint, ordered by portal IRI with every blank-node portal after every IRI portal, and MUST apply `limit` and `offset` to those portals rather than to query rows. Every method that returns a `PortalInfo` MUST report as `portal_type` the smallest type IRI, other than `cga:Portal`, for which the registry graph or the ontology graph `urn:holonic:ontology:cga` states an `rdfs:subClassOf` chain to `cga:Portal` within that one graph; else the smallest type IRI other than `cga:Portal`; and None when `cga:Portal` is the only type. Where a portal has several values, it MUST report as `label` the smallest value, and every such method other than `find_path`, which reports no `construct_query`, MUST report as `construct_query` the smallest value. */
			comment acceptance1 /* Given portals in the registry, when find_portals_from(iri) is called, then results come from a SPARQL SELECT executed against the store, not from a Python cache. Given two portals from one holon, one of them typed with two classes, when `find_portals_from(source, limit=1, offset=n)` is called for n = 0, 1, 2, then the pages hold the first portal, the second portal, and nothing. Given portals declared out of IRI order, when `find_portals_from` or `find_portals_to` is called, then the portals are returned in IRI order. Given a portal typed `cga:Portal` and `cga:SealedPortal` with two labels, when it is discovered, then `portal_type` is `cga:SealedPortal` and `label` is the smaller label. Given a portal added with `portal_type="cga:Portal"`, when `find_portals_from`, `find_portals_to`, `find_portal`, or `find_path` returns it, then `portal_type` is None. Given a portal typed `cga:SealedPortal` and `owl:NamedIndividual`, when it is discovered, then `portal_type` is `cga:SealedPortal`. Given an IRI portal and a blank-node portal from one holon to another, when `find_portals_from(source, limit=1, offset=n)` is called for n = 0, 1, then the pages hold the IRI portal and then the blank-node portal, and `find_portal` returns the IRI portal. Given a portal template carrying `cga:targetHolon` whose IRI sorts before a portal's, when `find_portals_from(source, limit=1)` is called, then the page holds the portal. Given a portal typed with an IRI and with a blank node, when it is discovered, then `portal_type` is the IRI. Given one portal declared toward several targets in reverse order, when `find_portals_from(source, limit=1, offset=n)` is called for each n, then the pages hold the targets in IRI order. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset discovery methods", "sparql.py templates");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = ("test:src/holonic/test/test_portal.py::TestPortalDiscovery::test_find_portals_from", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_portals_from_a_holon_page_by_portal", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_portals_to_a_holon_page_by_portal", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_discovery_orders_portals_by_iri", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_folded_portals_are_sorted_whatever_the_row_order", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_folded_fields_do_not_depend_on_the_row_order", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_a_portal_typed_portal_and_sealed_reports_sealed", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_a_portal_typed_only_portal_has_no_portal_type", "test:src/holonic/test/test_portal.py::TestPortalTypeOfDiscoveredPortals", "test:src/holonic/test/test_portal.py::TestDiscoveryOrderDoesNotFollowInsertion", "test:src/holonic/test/test_portal.py::TestBlankNodePortalsFollowIris", "test:src/holonic/test/test_portal.py::TestATemplateTakesNoPlaceInAPage", "test:src/holonic/test/test_portal.py::test_a_blank_node_type_is_not_reported", "test:src/holonic/test/test_portal.py::test_pages_follow_the_order_of_one_portals_targets", "test:src/holonic/test/test_declaring_graph.py::TestPortalTypeAxioms");
				decidedBy = ("decision:D-0.9.0-3", "decision:D-0.9.0-10", "decision:D-0.9.0-17");
			}
		}

		requirement <'R4.3'> {
			doc /* `traverse_portal(portal_iri)` MUST execute the portal's CONSTRUCT query against the quad store and MAY inject the result into a target named graph. */
			comment acceptance1 /* Given a registered portal and inject_into=target_graph, when traverse_portal is called, then the CONSTRUCT's triples appear in the target graph and the CONSTRUCT result Graph is returned. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "HolonicDataset.traverse_portal";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_portal.py::TestPortalTraversal::test_traverse_portal_injects_into_target";
			}
		}

		requirement <'R4.4'> {
			doc /* `traverse(source, target, validate=True)` MUST compose discovery, traversal, membrane validation, and provenance recording as one governed operation. Validation failure MUST NOT inject data into the target interior. */
			comment acceptance1 /* Given a boundary shape that rejects the source data, when traverse(source, target, validate=True) is called, then the target interior contains no new triples and the returned membrane result is Compromised. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "HolonicDataset.traverse";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = ("test:src/holonic/test/test_verified_gaps.py::TestFailClosedTraversal::test_fail_on_breach_leaves_interior_byte_identical", "test:src/holonic/test/test_verified_gaps.py::TestTraversalArgumentsAreCheckedBeforeAnyWrite");
			}
		}

		requirement <'R4.5'> {
			doc /* Multi-hop path finding (`find_path`) MUST discover a portal route from source to target. The route MUST NOT cross a portal typed `cga:SealedPortal` or a subclass of it, or a portal declaring a `cga:isTraversable` value other than the `xsd:boolean` `true` (R9.24), unless the caller passes `include_blocked=True`. A subclass MUST be recognized when the registry graph or the ontology graph `urn:holonic:ontology:cga` states its `rdfs:subClassOf` chain to `cga:SealedPortal` within that one graph, without an inference regime on the store (D-0.9.0-7, D-0.9.0-17). Each `PortalInfo` that `find_path`, `find_portal`, `find_portals_from`, and `find_portals_to` return MUST carry `is_traversable`, false exactly when `traverse_portal` raises `SealedPortalError` for that portal or rejects its IRI, or when the portal is a blank node. The current implementation fetches the portal adjacency list via `Q.ALL_PORTALS`, removes the portals that are not traversable unless the caller passes `include_blocked=True`, and runs Python BFS. It reads the blocked portals with `Q.BLOCKED_AMONG_TEMPLATE`, which lists the portals, when the portals it read, restricted to those serving `capability` when one is given, include at most ten a query can name, and with `Q.BLOCKED_PORTALS` otherwise (D-0.9.0-9). Whether to replace the Python BFS with a SPARQL property-path query or to cache the adjacency list across calls is investigated in holonic#127. */
			comment acceptance1 /* Given a chain of three holons linked by portals, when find_path(source, target) is called, then a list of PortalInfo objects representing the path is returned. Given a shorter route through a sealed portal and another through a portal declaring `cga:isTraversable false`, when find_path(source, target) is called, then the open route is returned. Given a portal typed `cga:TransformPortal` and the axiom `cga:TransformPortal rdfs:subClassOf cga:SealedPortal` stated only in a holon's interior or in a graph other than the registry and the ontology graph, when find_path(source, target) or traverse(source, target) is called, then the portal is used. Given a portal typed with a direct or an indirect subclass of `cga:SealedPortal` whose axioms the registry states, when find_path(source, target) is called, then the route does not use that portal, and the sealed portals `Q.BLOCKED_PORTALS` selects are those `cga:SealedPortalShape` targets in a registry that holds the axioms. Given a sealed portal, or a portal typed with a subclass of `cga:SealedPortal`, when `find_path(source, target, include_blocked=True)` or `find_portals_from(source)` returns it, then its `is_traversable` is false. Given a portal stored with an IRI containing `|`, `^`, or a backtick beside an open portal from the same source, when `find_portals_from(source)` is called, then both are returned and only the open portal's `is_traversable` is true. Given such a portal from the source to the target and an open route of two hops, when `find_path(source, target)` is called, then the route of two hops is returned. Given a portal that is a blank node beside an open portal from the same source, on rdflib or on Fuseki, when `find_portals_from(source)` is called with or without a `limit`, then both are returned and only the open portal's `is_traversable` is true, and `find_path(source, target)` does not cross the blank node. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'in-progress';
				constrains = ("HolonicDataset.find_path", "holonic/model.py (PortalInfo)", "sparql.py");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:127";
				validatedBy = ("test:src/holonic/test/test_portal.py::TestPathFinding::test_multi_hop_path", "test:src/holonic/test/test_portal.py::TestPortalTraversability", "test:src/holonic/test/test_portal.py::TestPortalInfoTraversability", "test:src/holonic/test/test_portal.py::TestPortalSubclassTraversability", "test:src/holonic/test/test_portal.py::TestPortalQueriesAgreeWithRegistryShapes", "test:src/holonic/test/test_portal.py::TestSealedSubclassBesideAnOpenPortal", "test:src/holonic/test/test_portal.py::TestTraversabilityOfAPage", "test:src/holonic/test/test_portal.py::TestTraversalFailsClosedOnAValueOtherThanTrue", "test:src/holonic/test/test_portal.py::TestTraversabilityWithTextualBindings", "test:src/holonic/test/test_portal.py::TestIriThatSparqlCannotName", "test:src/holonic/test/test_portal.py::TestBlockedPortalQueries", "test:src/holonic/test/test_portal.py::TestBlankNodePortal", "test:src/holonic/test/test_portal.py::TestIriSpelledAsABlankNode", "test:src/holonic/test/test_fuseki_integration.py::TestFusekiPortalTraversability::test_a_blank_node_portal_is_not_traversable", "test:src/holonic/test/test_declaring_graph.py::TestSealingBySubclassAxioms");
				decidedBy = ("decision:D-0.9.0-3", "decision:D-0.9.0-7", "decision:D-0.9.0-9", "decision:D-0.9.0-13", "decision:D-0.9.0-17");
			}
		}

		requirement <'R4.6'> {
			doc /* The ontology MUST declare `cga:servesCapability`, an object property with domain `cga:TraversalSpecification` (R4.7) and range `cga:Capability`, linking a portal or portal template to each capability whose input it carries. `cga-shapes.ttl` MUST report a Violation when a value of `cga:servesCapability` is not an IRI, and a Warning when the value is not typed `cga:Capability` in the validated graph. `add_portal` and `add_portal_template` MUST accept `capabilities`, an iterable of IRIs, and write each as a `cga:servesCapability` value. Both MUST raise `ValueError` and write nothing when a capability, or a `cga:servesCapability` value stated in `extra_ttl`, is a literal or a blank node. `add_portal` MUST raise `ValueError` and write nothing when a graph already declares the portal IRI, or `extra_ttl` states it, with a `cga:sourceHolon` or `cga:targetHolon` other than the ones passed. `add_portal` and `add_portal_template` MUST raise `ValueError` and write nothing when `extra_ttl` states, for a subject other than the portal or template IRI, more than one `cga:sourceHolon` or `cga:targetHolon`, one that is not an IRI, or one other than a graph already declares for that subject. A portal IRI that either method writes therefore names one source and target. `find_path`, `find_portals_from`, and `iter_portals_from` MUST accept a `capability` IRI and then use only portals that declare `cga:servesCapability` with that value. A portal declares the value when the triple is in a graph that also states the portal's `cga:sourceHolon` and `cga:targetHolon`, and declares it only between that source and target. Because `add_portal` and `add_portal_template` refuse a second pair, this per-declaration rule decides only for declarations that neither method wrote. `PortalInfo.capabilities` MUST list the IRI values a portal declares, by that rule, between the source and target the `PortalInfo` names. `find_portal_templates` MUST accept a `capability` IRI and then return only templates that declare the value. A portal template declares the value when the triple is in a graph that also types the template `cga:PortalTemplate` and states its `cga:sourceHolon`. */
			comment note1 /* Provisional (C6): the whole requirement, which 0.9.0 added, including the ontology term `cga:servesCapability`, `cga:ServesCapabilityShape`, the checks of `extra_ttl`, one source and target per portal IRI, and matching a capability per declaration. */
			comment acceptance1 /* Given two capabilities whose portals leave one source holon, when `find_path(source, target, capability=c)` is called, then every portal on the returned path declares `cga:servesCapability c`. Given a `cga:servesCapability c` triple stated only in a graph that does not state the portal's `cga:sourceHolon` and `cga:targetHolon`, when `find_path`, `find_portals_from`, or `iter_portals_from` is called with `capability=c`, then that portal is not used. Given a `cga:servesCapability c` triple about a template stated only in a graph that does not declare the template, when `find_portal_templates(capability=c)` is called, then that template is not returned. Given a portal whose `cga:servesCapability` value is a literal, when the registry is validated against `cga-shapes.ttl`, then a Violation is reported. Given `extra_ttl` that states a literal `cga:servesCapability` value, when `add_portal` or `add_portal_template` is called, then `ValueError` is raised and no graph holds a triple about the portal. Given one portal declared from `s` to `a` with `cga:servesCapability c` in one graph and from `s` to `b` without it in another, when `find_path(s, b, capability=c)` is called, then None is returned. Given `add_portal(p, s, a, capabilities=[c], graph_iri=g1)`, when `add_portal(p, s, b, graph_iri=g2)` is called, then `ValueError` is raised and no graph states `p cga:targetHolon b`. Given `extra_ttl` that states `p cga:targetHolon b`, when `add_portal(p, s, a, extra_ttl=...)` is called, with or without an earlier `add_portal(p, s, a)`, then `ValueError` is raised and no graph states `p cga:targetHolon b`. Given `add_portal(p2, s, a, capabilities=[c])`, when `add_portal(p1, s, x)` or `add_portal_template` is called with `extra_ttl` that states `p2 cga:sourceHolon s ; cga:targetHolon b`, then `ValueError` is raised, no graph states `p2 cga:targetHolon b`, and `find_path(s, b, capability=c)` returns None. Given a portal declared in its graph and a `cga:servesCapability` triple about it stated in another graph, when it is discovered, then `capabilities` does not list that value. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset.add_portal", "HolonicDataset.add_portal_template", "HolonicDataset.find_path", "HolonicDataset.find_portals_from", "HolonicDataset.iter_portals_from", "HolonicDataset.find_portal_templates", "holonic/model.py (PortalInfo)", "holonic/ontology/cga.ttl (cga:servesCapability)", "holonic/ontology/cga-shapes.ttl (cga:ServesCapabilityShape)");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:137";
				validatedBy = ("test:src/holonic/test/test_portal.py::TestCapabilityPortals", "test:src/holonic/test/test_portal.py::TestOnePortalIriOnePair", "test:src/holonic/test/test_portal.py::TestCapabilitiesComeFromTheDeclaringGraph", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_capability_stated_outside_the_declaring_graph_is_ignored", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_capability_stated_later_matches_only_in_a_declaring_graph", "test:src/holonic/test/test_ontology.py::TestServesCapabilityShape");
				decidedBy = ("decision:D-0.9.0-4", "decision:D-0.9.0-5", "decision:D-0.9.0-10", "decision:D-0.9.0-17");
			}
		}

		requirement <'R4.7'> {
			doc /* The ontology MUST declare `cga:TraversalSpecification`, a subclass of `prov:Plan`, as the superclass of `cga:Portal` (target bound at declaration) and of `cga:PortalTemplate` (target bound per traversal), and MUST give `cga:sourceHolon`, `cga:sourceLayer`, `cga:servesCapability`, and `cga:isTraversable` the domain `cga:TraversalSpecification`. `cga:PortalTemplate` MUST NOT be a subclass of `cga:Portal`, and the ontology MUST declare `cga:Portal owl:disjointWith cga:PortalTemplate`. `add_portal_template` MUST write to the boundary graph of the holon the caller names a `cga:PortalTemplate` whose `cga:sourceHolon` is the `source_iri` argument and whose `cga:constructQuery` is the `construct_query` argument, MUST write no `cga:targetHolon` for it other than one stated in `extra_ttl`, MUST NOT register that graph as a layer of that holon, and MUST write `<holon> cga:offersTemplate <template>` to the registry. `add_portal_template` does not check the triples `extra_ttl` states about the template other than its `cga:servesCapability` values (R4.6) and its `cga:isTraversable` values (R9.24), so a second `cga:constructQuery` or `cga:sourceHolon`, or a `cga:targetHolon`, stated there is written with the template. The ontology MUST declare `cga:offersTemplate` as an object property with domain `cga:Holon` and range `cga:PortalTemplate`, and `cga-shapes.ttl` MUST report a Violation for a value of it that is not an IRI typed `cga:PortalTemplate`. `remove_portal_template` MUST delete the `cga:offersTemplate` triples naming the template. `add_portal_template` MUST raise `ValueError` and write nothing when any graph already types the template IRI `cga:PortalTemplate`, or states it with `cga:sourceHolon` and `cga:targetHolon`. `add_portal` MUST raise `ValueError` and write nothing when any graph types the portal IRI `cga:PortalTemplate`. `traverse_template(template, target)` MUST run the template's CONSTRUCT against its source holon, scoped as `traverse_portal` scopes a portal's, inject the result into the target, validate and fail closed as `traverse` does, and write nothing to the source holon's graphs. `traverse_template` MUST raise `SealedPortalError` for a template that a graph declaring it (R4.8) types `cga:SealedPortal` or marks with a `cga:isTraversable` value other than the `xsd:boolean` `true` (R9.24), as `traverse_portal` does for a portal, with a message that names a portal template and does not advise reclassifying it as `cga:TransformPortal`, and MUST raise `ValueError` for a template that a graph declaring it types `cga:IconPortal`. In each case it MUST inject and record nothing. `find_path`, `find_portal`, `find_portals_from`, and `find_portals_to` MUST NOT return a template, and the portal count of `holarchy_summary` and the portal walks of `resolve` MUST NOT include one. `traverse_portal` MUST raise `ValueError` for a resource that any graph types `cga:PortalTemplate`, and `remove_portal` MUST return `False` and remove nothing for it. `remove_portal_template` MUST return `False` and remove nothing for a resource that no graph types `cga:PortalTemplate`. `cga-shapes.ttl` MUST report a Violation for a template that carries a `cga:targetHolon`, does not carry exactly one `cga:constructQuery`, does not carry exactly one `cga:sourceHolon` IRI, names a source that is not typed `cga:Holon`, is typed `cga:Portal`, `cga:TransformPortal`, `cga:IconPortal`, or `cga:SealedPortal`, or is typed a class whose `rdfs:subClassOf` chain to `cga:SealedPortal` or `cga:IconPortal` the validated graph states. `cga:PortalTemplateShape` MUST NOT report a template typed a class whose `rdfs:subClassOf` chain the validated graph states to `cga:Portal` or `cga:TransformPortal` and not to `cga:SealedPortal` or `cga:IconPortal`. `cga-shapes.ttl` MUST report a Violation for a template whose `cga:sourceLayer` is not an IRI, is not one of `cga:ProjectionRole`, `cga:InteriorRole`, and `cga:DatasetRole`, or has more than one value. */
			comment acceptance1 /* Given a template traversed into two different target holons, when both traversals complete, then each target's interior holds the projection and the source holon's boundary graph is unchanged. Given a template that carries a `cga:targetHolon`, when `find_path` is called from its source, then the template is not on the path, and when the registry is validated against `cga-shapes.ttl`, then a Violation is reported. Given a template, when `traverse_portal(template)` is called, then `ValueError` is raised and nothing is injected, and when `remove_portal(template)` is called, then `False` is returned and the template is still found. Given a portal, when `remove_portal_template(portal)` is called, then `False` is returned and the portal is still found. Given a template whose `cga:sourceLayer` is a literal, is `cga:ContextRole`, or has two values, when the registry is validated against `cga-shapes.ttl`, then a Violation is reported. Given a template written by `add_portal_template` with `source_layer` omitted or set to `cga:ProjectionRole`, `cga:InteriorRole`, or `cga:DatasetRole`, when the registry is validated, then no result names the template. Given a declared template, when `add_portal_template` is called again with its IRI, then `ValueError` is raised and the registry and the boundary graph each hold one `cga:constructQuery` for it. Given a portal, when `add_portal_template` is called with its IRI, then `ValueError` is raised, no graph changes, and `find_path` still returns the portal; given a template, when `add_portal` is called with its IRI, then `ValueError` is raised and no graph changes. Given an IRI that another holon's interior states only with a `cga:sourceHolon`, when `add_portal_template` is called with it, then the template is declared and `find_portal_templates` returns it. Given a template typed `cga:SealedPortal` or marked `cga:isTraversable false` in the registry or in the offering holon's boundary that the registry binds, when `traverse_template` is called, then `SealedPortalError` is raised, and given one typed `cga:IconPortal`, then `ValueError` is raised; in each case the target's interior and context graphs are unchanged. Given the same statement only in the boundary `add_portal_template` wrote and the registry does not bind, or in a holon's interior, when `traverse_template` is called, then the template runs. Given a template with two `cga:constructQuery` values, typed one of the four portal classes, or naming a source that is not a holon, when the registry is validated, then a Violation names the template. Given a template typed a class that the registry states, directly or through a second class, to be an `rdfs:subClassOf` `cga:SealedPortal` or `cga:IconPortal`, when the registry is validated, then a Violation of `cga:PortalTemplateShape` names the template. Given a template typed a class that the registry states, directly or through a second class, to be an `rdfs:subClassOf` `cga:Portal` or `cga:TransformPortal`, when the registry is validated, then `cga:PortalTemplateShape` reports no result on the template. Given a template written by `add_portal_template`, then the offering holon's layer bindings are unchanged and its membrane validation reports no boundary shapes. Given a template written to a graph that its source holon does not register, when the source holon is removed, then no graph holds the template's triples or a `cga:offersTemplate` triple naming it, and the graph's recorded triple count equals its triple count. Given a template whose offering holon registers no boundary, when the offering holon is removed, then `find_portal_templates` does not return the template and no graph holds its triples. Given a template, when `remove_portal_template` is called, then no graph holds a `cga:offersTemplate` triple naming it. Given a `cga:offersTemplate` value that is a literal or names no template, when the registry is validated, then a Violation is reported. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset.add_portal_template", "HolonicDataset.add_portal", "HolonicDataset.traverse_template", "HolonicDataset.find_portal_templates", "HolonicDataset.remove_portal_template", "HolonicDataset.traverse_portal", "HolonicDataset.remove_portal", "HolonicDataset.remove_holon", "holonic/ontology/cga.ttl (cga:PortalTemplate)", "holonic/ontology/cga.ttl (cga:isTraversable)", "holonic/ontology/cga.ttl (cga:offersTemplate)", "holonic/ontology/cga-shapes.ttl (cga:PortalTemplateShape)", "holonic/ontology/cga-shapes.ttl (cga:OffersTemplateShape)", "holonic/ontology/cga-shapes.ttl (cga:PortalSourceExistsShape)");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = ("test:src/holonic/test/test_portal.py::TestPortalTemplates", "test:src/holonic/test/test_ontology.py::TestPortalTemplateShape", "test:src/holonic/test/test_ontology.py::TestTraversalSpecificationVocabulary");
				decidedBy = ("decision:D-0.9.0-5", "decision:D-0.9.0-8", "decision:D-0.9.0-12", "decision:D-0.9.0-13", "decision:D-0.9.0-17");
			}
		}

		requirement <'R4.8'> {
			doc /* The library MUST read the statements about a portal or a portal template, namely its `rdf:type` values, `cga:sourceHolon`, `cga:targetHolon`, `cga:sourceLayer`, `cga:constructQuery`, `rdfs:label`, `cga:servesCapability`, and `cga:isTraversable`, only from the graphs that declare it, when it discovers, counts, lists, walks, checks, or traverses the portal or template. The graphs that declare a portal or template are the registry graph and each graph that the registry binds with `cga:hasBoundary` to one of its owners. The owners of a template are the holons that the registry states offer it with `cga:offersTemplate`. The owners of a portal, and of a template that no holon offers, are the holons that the registry states as its `cga:sourceHolon`, or, when the registry states no `cga:sourceHolon` for it, each holon that a graph the registry binds to that holon with `cga:hasBoundary` states as its `cga:sourceHolon`. A graph that the registry binds to a holon with `cga:hasInterior`, `cga:hasProjection`, or `cga:hasContext` MUST NOT declare a portal or template, whatever other binding it has. The library MUST read the statements of all declaring graphs together: a portal or template is blocked when one of them types it `cga:SealedPortal` or a subclass of it or states for it a `cga:isTraversable` value other than the `xsd:boolean` `true`, and is an icon portal when one of them types it `cga:IconPortal` or a subclass of it. Discovery MUST NOT return, and traversal MUST NOT run, a portal or template that no graph declares. `traverse_portal`, `traverse`, `dry_run`, and `traverse_template` MUST raise `ValueError` and run no query when the declaring graphs state more than one `cga:sourceHolon`, more than one IRI value of `cga:sourceLayer`, or, in two of them, different sets of `cga:constructQuery` values. A type MUST count as a subclass of `cga:Portal`, `cga:SealedPortal`, or `cga:IconPortal` only through an `rdfs:subClassOf` chain that the registry graph or the ontology graph `urn:holonic:ontology:cga` states within that one graph. `update_portal` MUST write each new value to the registry and to every graph that states the portal's `cga:sourceHolon` and `cga:targetHolon` and that the registry does not bind to a holon with `cga:hasInterior`, `cga:hasProjection`, or `cga:hasContext`. The reads of the `cga:PortalTemplate` type by which `traverse_portal`, `remove_portal`, `add_portal`, `add_portal_template`, and discovery tell a template from a portal (R4.7), and the layer bindings that scope a traversal (holonic#116), are not governed by this requirement. */
			comment acceptance1 /* Given a portal written by `add_portal` into its source's boundary, which the registry binds to the source, and a holon's interior, projection, or context, another holon's boundary, or a graph that the registry binds to no holon, that states for it `cga:sourceLayer cga:DatasetRole`, a second `cga:sourceHolon` or `cga:targetHolon`, a `cga:constructQuery`, `a cga:SealedPortal`, `cga:isTraversable false`, or `cga:servesCapability c`, when the portal is discovered, walked, or traversed, then that statement has no effect. Given such a graph that states a portal's `cga:sourceHolon`, `cga:targetHolon`, and `cga:constructQuery`, when portals are discovered, counted, listed, or walked by `resolve`, then that portal is not returned, counted, listed, or walked, `get_portal` returns None, and `traverse_portal` raises `ValueError`. Given that portal and `a cga:SealedPortal` or `cga:isTraversable false` stated for it in the registry or in its source's bound boundary, when it is discovered, then it is not traversable, `find_path` does not cross it, and `traverse_portal` raises `SealedPortalError`. Given that portal and a second CONSTRUCT query stated in the registry or in the boundary only, when it is traversed, then `ValueError` is raised and the target is unchanged. Given that portal with its query deleted from the boundary, when it is traversed, then the registry's query runs. Given a portal that only the registry states, or only its source's bound boundary, when portals are discovered, then it is returned and traversable. Given a portal written by `add_portal` into a boundary graph the registry does not bind and `cga:isTraversable false` stated there, when it is traversed, then it runs. Given a template offered by one holon, and `cga:isTraversable false` and `cga:sourceLayer cga:DatasetRole` stated for it in the boundary of its source holon, when it is traversed, then neither has effect. Given another holon's boundary, which the registry binds to that holon, that states the portal with that holon as its `cga:sourceHolon`, alone or with `a cga:SealedPortal`, `cga:isTraversable false`, or a `cga:constructQuery`, when portals are discovered from either holon or the portal is traversed, then that boundary's statements have no effect. Given a graph the registry binds as the source's boundary and also as another holon's interior, projection, or context, when the portal is traversed, then a `cga:sourceLayer` or `cga:isTraversable` stated there has no effect. Given `traverse_portal(p, inject_into=g)` with `g` a graph the registry binds to no holon, when the CONSTRUCT copies a statement that widens another portal, then that portal's scope is unchanged. Given `update_portal(p, construct_query=q)`, when `p` is traversed, then `q` runs, and a holon's interior that states `p`'s source and target holds no `q`. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset.find_portals_from", "HolonicDataset.iter_portals_from", "HolonicDataset.find_portals_to", "HolonicDataset.iter_portals_to", "HolonicDataset.find_portal", "HolonicDataset.find_path", "HolonicDataset.find_portal_templates", "HolonicDataset.get_portal_template", "HolonicDataset.list_portals", "HolonicDataset.get_portal", "HolonicDataset.traverse_portal", "HolonicDataset.traverse", "HolonicDataset.dry_run", "HolonicDataset.traverse_template", "HolonicDataset.update_portal", "HolonicDataset.holarchy_summary", "HolonicDataset.resolve", "holonic/sparql.py");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:116";
				validatedBy = ("test:src/holonic/test/test_declaring_graph.py::TestAGraphThatDoesNotDeclareAPortalDoesNotChangeIt", "test:src/holonic/test/test_declaring_graph.py::TestTheDeclaringGraphsCombine", "test:src/holonic/test/test_declaring_graph.py::TestTraversalOutputDeclaresNothing", "test:src/holonic/test/test_declaring_graph.py::TestAnotherHolonsBoundaryNamingItselfAsSource", "test:src/holonic/test/test_declaring_graph.py::TestABoundaryAlsoBoundAsADataLayer", "test:src/holonic/test/test_declaring_graph.py::TestTemplates", "test:src/holonic/test/test_declaring_graph.py::TestSealingBySubclassAxioms", "test:src/holonic/test/test_declaring_graph.py::TestUpdatePortal", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_a_blocking_statement_outside_the_declaring_graphs_is_not_read", "test:src/holonic/test/test_lifecycle.py::TestRegistryMirrorRule::test_statements_in_an_interior_keep_no_mirror", "test:src/holonic/test/test_register_layer.py::TestRegisterLayerTraversability");
				decidedBy = "decision:D-0.9.0-17";
			}
		}
	}

	package <'R5'> 'Provenance' {
		requirement <'R5.1'> {
			doc /* Every governed traversal and membrane validation MUST emit a `prov:Activity` into the target holon's context graph, including `prov:wasAssociatedWith`, `prov:used`, `prov:generated`, and `prov:startedAtTime`. */
			comment acceptance1 /* Given traverse(source, target, agent_iri="urn:agent:x"), when the context graph is queried, then a prov:Activity exists with all four listed predicates populated. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset.traverse", "HolonicDataset.traverse_template", "HolonicDataset.record_traversal", "HolonicDataset.record_validation");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = ("test:src/holonic/test/test_audit.py::TestCollectAuditTrail::test_traverse_then_collect", "test:src/holonic/test/test_verified_gaps.py::TestTraversalArgumentsAreCheckedBeforeAnyWrite::test_a_retry_with_a_valid_agent_delivers_and_records");
			}
		}

		requirement <'R5.2'> {
			doc /* Graph-to-graph derivation produced by a traversal (target interior derived from source interior) MUST use `prov:wasDerivedFrom` and MUST be distinct from `cga:derivedFrom`. */
			comment acceptance1 /* Given a completed traversal, when the context graph is queried, then the target interior carries prov:wasDerivedFrom pointing to the source interior AND no cga:derivedFrom triple was created as a side effect. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset.traverse", "cga.ttl");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_portal.py::TestTraversalDerivationProvenance::test_traversal_does_not_assert_structural_dependency";
			}
		}

		requirement <'R5.3'> {
			doc /* `cga:derivedFrom` MUST be reserved for persistent holon-to-holon structural dependency independent of any activity. The two properties coexist; neither replaces the other. */
			comment acceptance1 /* Given cga.ttl, when SPARQL queries cga:derivedFrom, then it is declared an owl:ObjectProperty scoped Holon→Holon AND carries no rdfs:subPropertyOf or owl:equivalentProperty axiom relating it to prov:wasDerivedFrom. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "cga.ttl";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = ("test:src/holonic/test/test_ontology.py::TestDerivationVocabulary::test_cga_derived_from_is_declared_holon_to_holon", "test:src/holonic/test/test_ontology.py::TestDerivationVocabulary::test_cga_derived_from_is_not_conflated_with_prov");
			}
		}

		requirement <'R5.4'> {
			doc /* `HolonSplit` and `HolonMerge` MUST be modeled as `prov:Activity` subclasses with `prov:used` (source holon) and `prov:generated` (resulting holons). */
			comment acceptance1 /* Given a HolonSplit instance, when SPARQL queries its rdf:type chain, then prov:Activity appears in the class hierarchy and both prov:used and prov:generated are declared. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "cga.ttl";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_ontology.py::TestSplitMergeActivities::test_instance_carries_used_and_generated";
			}
		}

		requirement <'R5.5'> {
			doc /* A traversal activity, by portal or by template, MUST record `prov:used` the specification it followed (the portal or template IRI) as well as the source holon, and MUST record `prov:qualifiedAssociation` to a `prov:Association` whose `prov:agent` is the activity's agent and whose `prov:hadPlan` is the specification. `rollback_traversal` MUST locate the specification through the activity's `prov:used` value that declares `cga:sourceHolon`. An activity names a specification when it has a `prov:qualifiedAssociation` with a `prov:hadPlan`, or a `prov:used` value other than the source holon its target `prov:wasDerivedFrom`. For an activity that names no specification (recorded before 0.9.0) `rollback_traversal` MUST fall back to the direct portal from the source holon to the target, and MUST raise `ValueError` and remove nothing when the portal `find_portal` returns is a blank node. For an activity that names a specification no graph declares with `cga:sourceHolon`, `rollback_traversal` MUST raise `ValueError` naming the activity and the specification, and MUST remove nothing. `collect_audit_trail`, `get_activity`, and `last_traversal` MUST report the source holon as a traversal's source, not the specification. */
			comment acceptance1 /* Given traverse_template(template, target, agent_iri=a), when the target's context graph is queried, then an activity uses the template and the source holon, generates the target, and has a qualified association with agent a and plan the template. Given two portals between one pair of holons and an activity naming one of them, when rollback_traversal is called, then only that portal's projection is removed. Given an activity recorded without a specification, when rollback_traversal is called, then the injected triples are removed. Given an activity whose template or portal was removed and another direct portal between the same source and target, when rollback_traversal is called, then `ValueError` is raised and the target's interior is unchanged. Given an activity recorded without a specification whose source and target are joined only by a blank-node portal, whose identifier spells the IRI of a portal between two other holons, when rollback_traversal is called, then `ValueError` is raised and the target's interior is unchanged. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset.record_traversal", "HolonicDataset.rollback_traversal", "HolonicDataset.get_activity", "HolonicDataset.last_traversal", "sparql.py (RECORD_TRAVERSAL)");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = ("test:src/holonic/test/test_portal.py::TestPortalTemplates::test_activity_names_the_template_target_and_plan", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_audit_reads_the_source_holon_not_the_template", "test:src/holonic/test/test_portal.py::TestTraversalSpecificationProvenance", "test:src/holonic/test/test_portal.py::TestBlankNodeSpellingAnotherPairsPortal::test_rollback_of_an_activity_recorded_before_0_9_0_refuses_it");
				decidedBy = ("decision:D-0.9.0-5", "decision:D-0.9.0-9");
			}
		}
	}

	package <'R6'> 'Console Model' {
		requirement <'R6.1'> {
			doc /* The `holonic.console_model` module MUST expose dataclasses tuned for JSON serialization over HTTP: `HolonSummary`, `HolonDetail`, `ClassInstanceCount`, `NeighborhoodNode`, `NeighborhoodEdge`, `NeighborhoodGraph`, `PortalSummary`, `PortalDetail`. */
			comment acceptance1 /* Given each named dataclass, when round-tripped through dataclasses.asdict + json.dumps + json.loads, then no information is lost and no rdflib types leak. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "console_model.py";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_deprecation_and_dispatch.py::test_holon_summary_to_dict";
			}
		}

		requirement <'R6.2'> {
			doc /* `NeighborhoodGraph.to_graphology()` MUST return a dict matching graphology's JSON shape so sigma.js can consume it without further transformation. */
			comment acceptance1 /* Given a NeighborhoodGraph with nodes and edges, when to_graphology() is called, then the returned dict has top-level 'nodes' and 'edges' arrays with the key/attributes shape graphology expects. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "NeighborhoodGraph.to_graphology";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_model.py::TestNeighborhoodGraphologyShape::test_empty_graph";
			}
		}

		requirement <'R6.3'> {
			doc /* `HolonicDataset.list_holons_summary()` MUST return lightweight summaries via a single SPARQL query with no per-holon fan-out. */
			comment acceptance1 /* Given N holons in the registry, when list_holons_summary() is called, then exactly one SELECT query is issued against the store and N HolonSummary objects are returned. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset.list_holons_summary", "sparql.py");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_methods.py::TestListHolonsSummary::test_returns_summaries";
			}
		}

		requirement <'R6.4'> {
			doc /* `HolonicDataset.get_holon_detail(iri)` MUST return full layer IRIs plus interior triple count. */
			comment acceptance1 /* Given a holon with two interior graphs, when get_holon_detail(iri) is called, then the returned HolonDetail lists both interior graph IRIs and interior_triple_count matches the actual triple sum. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset.get_holon_detail", "HolonDetail");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_methods.py::TestGetHolonDetail::test_returns_layer_iris";
			}
		}

		requirement <'R6.5'> {
			doc /* `HolonicDataset.holon_interior_classes(iri)` MUST return `(class_iri, count)` pairs computed by SPARQL, not by Python iteration over triples. */
			comment acceptance1 /* Given an interior with three distinct rdf:type values, when holon_interior_classes is called, then three ClassInstanceCount pairs come back from a single GROUP BY SPARQL query. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("HolonicDataset.holon_interior_classes", "sparql.py");
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_methods.py::TestHolonInteriorClasses::test_counts_distinct_subjects_per_class";
			}
		}

		requirement <'R6.6'> {
			doc /* `HolonicDataset.holon_neighborhood(iri, depth=1)` MUST return a BFS subgraph bounded by portal topology, with `depth` clamped to a reasonable maximum to bound runaway traversals. */
			comment acceptance1 /* Given depth=1000, when holon_neighborhood(iri, depth=1000) is called, then the library clamps to its internal cap (not 1000) and returns within expected time bounds. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "HolonicDataset.holon_neighborhood";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_methods.py::TestHolonNeighborhood::test_depth_one_includes_portal_neighbors";
			}
		}

		requirement <'R6.7'> {
			doc /* `HolonicDataset.portal_traversal_history(iri, limit=50)` MUST return recent `prov:Activity` records scoped to the portal, with `limit` clamped to 10,000. */
			comment acceptance1 /* Given limit=50000, when portal_traversal_history is called, then at most 10000 records come back regardless of how many activities exist. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "HolonicDataset.portal_traversal_history";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_methods.py::TestPortalTraversalHistory::test_records_appear";
			}
		}
	}

	package <'R7'> 'Projections' {
		requirement <'R7.1'> {
			doc /* Projection operations MUST support two modes: CONSTRUCT (result stays as RDF, storable in the holarchy) and Pythonic (result exits RDF into LPG-shaped dicts for visualization consumers). */
			comment acceptance1 /* Given a source graph, when build_construct() returns a CONSTRUCT string AND project_to_lpg() returns a ProjectedGraph dict, then both modes are available and produce the documented shapes. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "projections.py";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_projections.py::TestProjectToLPG::test_basic_projection";
			}
		}

		requirement <'R7.2'> {
			doc /* `project_to_lpg(graph, ...)` MUST support four independent boolean flags controlling the core simplifications: `collapse_types`, `collapse_literals`, `resolve_blanks`, and `resolve_lists`. Each flag governs a distinct transformation (types→node annotations, literals→node attributes, blank nodes inlined as nested attributes, RDF lists resolved to Python lists) and each MUST be toggleable independently of the others. */
			comment acceptance1 /* Given a graph with all four RDF features, when project_to_lpg is called with each flag independently toggled, then each feature is transformed only when its corresponding flag is true. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "project_to_lpg";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_projections.py::TestProjectToLPG::test_type_collapse";
			}
		}

		requirement <'R7.3'> {
			doc /* `ProjectionPipeline` MUST compose named steps as a sequence of CONSTRUCT queries and Python transforms, with `.apply_to_lpg()` and `.apply_to_graph()` terminal methods. */
			comment acceptance1 /* Given a pipeline of two CONSTRUCT steps and one transform, when apply_to_graph() is called, then steps run in the declared order and the result reflects all three transformations. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "ProjectionPipeline";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_projections.py::TestProjectionPipeline::test_chained_steps";
			}
		}

		requirement <'R7.4'> {
			doc /* `project_holon(iri, store_as=...)` MUST merge all interior graphs, apply the pipeline, and optionally write the result back to a named graph. */
			comment acceptance1 /* Given a holon with two interiors, when project_holon(iri, store_as="urn:out") is called, then the output graph contains triples derived from both interiors and is registered as a cga:hasProjection layer. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "HolonicDataset.project_holon";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_client_projections.py::TestProjectHolon::test_store_as_writes_named_graph_and_registers_layer";
			}
		}

		requirement <'R7.5'> {
			doc /* `project_holarchy()` MUST project the topology (holons as nodes, portals and `cga:memberOf` as edges) into an LPG. */
			comment acceptance1 /* Given a holarchy with three holons and two portals and one memberOf relation, when project_holarchy() is called, then the resulting ProjectedGraph has three nodes and three edges. */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "HolonicDataset.project_holarchy";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_client_projections.py::TestProjectHolarchy::test_holarchy_member_of_edges_present";
			}
		}
	}

	package <'R8'> 'Testing and Distribution' {
		requirement <'R8.1'> {
			doc /* The default pytest suite MUST pass against `RdflibBackend` with no external services. */
			comment acceptance1 /* Given a clean environment with base install only, when `pytest src/holonic/test/` is run, then every test passes or is skipped with a declared marker like @pytest.mark.fuseki. */
			comment verifiedBy1 /* src/holonic/test/ (full suite, 385 passing) */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = "src/holonic/test/";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
		}

		requirement <'R8.2'> {
			doc /* Fuseki integration tests, if any, MUST be marked with `@pytest.mark.fuseki` and skipped when Fuseki is unavailable. */
			comment acceptance1 /* Given no Fuseki server, when pytest runs, then Fuseki-tagged tests are skipped rather than errored. */
			comment verifiedBy1 /* pyproject.toml markers + src/holonic/test/test_console_methods.py usage of importorskip */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'in-progress';
				constrains = ("test_console_methods.py", "pyproject.toml pytest config");
			}
			@VerificationMethod { kind = VerificationMethodKind::inspect; }
		}

		requirement <'R8.3'> {
			doc /* Test fixtures MUST use Turtle loaded via `backend.parse_into()` rather than programmatic rdflib graph construction. */
			comment acceptance1 /* Given the test suite, when grepped for Graph().add((URIRef, URIRef, ...)) patterns, then no production test uses that programmatic style for fixture data; all fixtures are Turtle. */
			comment verifiedBy1 /* src/holonic/test/ (convention enforced by STYLE_GUIDE.md) */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::'in-progress';
				constrains = ("src/holonic/test/", "STYLE_GUIDE.md");
			}
			@VerificationMethod { kind = VerificationMethodKind::inspect; }
		}

		requirement <'R8.4'> {
			doc /* The package MUST publish to PyPI under `holonic` and be installable with `pip install holonic`. */
			comment acceptance1 /* Given a clean virtualenv, when `pip install holonic` is run, then the package installs from PyPI and `python -c "import holonic"` succeeds. */
			comment verifiedBy1 /* .github/workflows/release.yml (manual verification at tag time) */
			@SpecItem {
				priority = PriorityKind::MUST;
				implementation = ImplementationKind::verified;
				constrains = ("pyproject.toml", "release workflow");
			}
			@VerificationMethod { kind = VerificationMethodKind::demo; }
		}

		requirement <'R8.5'> {
			doc /* Optional extras (`dev`, `docs`, `entailment`, `fuseki`, `lint`, `notebooks`, `test`, `viz`) MUST keep the base install under five seconds on a typical network. */
			comment acceptance1 /* Given a clean virtualenv, when `pip install holonic` is timed, then installation completes in under five seconds on a 50 Mbps connection. */
			comment verifiedBy1 /* manual timing at release rehearsal */
			@SpecItem {
				priority = PriorityKind::SHOULD;
				implementation = ImplementationKind::verified;
				constrains = "pyproject.toml optional-dependencies";
			}
			@VerificationMethod { kind = VerificationMethodKind::test; }
		}
	}

	package <'R9'> 'Next Evolution' {
		package 'Shipped in 0.3.3' {
			requirement <'R9.1'> {
				doc /* The registry SHOULD carry graph-level operational metadata per layer graph: triple count, last-modified timestamp, and materialized class inventory. `HolonicDataset.refresh_metadata()`, `refresh_all_metadata()`, and `get_graph_metadata()` provide the read/write surface. Shipped with `metadata_updates="eager"|"off"` policy. */
				comment acceptance1 /* Given a holon with one interior graph, when add_interior runs in eager mode, then get_graph_metadata returns a GraphMetadata with triple_count equal to the parsed count and last_modified within the last second. */
				@SpecItem {
					priority = PriorityKind::SHOULD;
					implementation = ImplementationKind::verified;
					constrains = ("HolonicDataset", "MetadataRefresher", "cga.ttl");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_metadata.py::test_eager_mode_refreshes_on_add_interior";
					decidedBy = "decision:D-0.3.3-1";
				}
			}

			requirement <'R9.2'> {
				doc /* The CGA ontology MUST declare graph-level metadata vocabulary (`cga:ClassInstanceCount` class; `cga:tripleCount`, `cga:lastModified`, `cga:refreshedAt`, `cga:inGraph`, `cga:class`, `cga:count`, `cga:holonLastModified` properties). */
				comment acceptance1 /* Given cga.ttl, when SPARQL queries the listed IRIs, then all are declared with appropriate rdfs:domain and rdfs:range. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "cga.ttl section 7";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_ontology.py::TestGraphMetadataVocabulary::test_metadata_property_declared_with_range";
					decidedBy = "decision:D-0.9.0-14";
				}
			}
		}

		package 'Shipped in 0.3.4' {
			requirement <'R9.3'> {
				doc /* The CGA ontology MUST declare graph-category vocabulary so named graphs carry RDF types discoverable via SPARQL. Implemented as the flat+role pattern: `cga:HolonicGraph` class plus `cga:graphRole` object property ranged over `cga:LayerRole` individuals. New individual `cga:RegistryRole` covers the cross-cutting registry graph. See `docs/DECISIONS.md` § D-0.3.4-1. */
				comment acceptance1 /* Given add_interior("urn:h"), when the registry is queried, then the interior graph is declared as cga:HolonicGraph with cga:graphRole cga:InteriorRole. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "cga.ttl section 8";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_typed_graphs.py::test_add_interior_types_graph";
					decidedBy = ("decision:D-0.3.3-1", "decision:D-0.3.3-7", "decision:D-0.3.4-1");
				}
			}

			requirement <'R9.4'> {
				doc /* The library MUST add a `resolve(predicate, from_holon, max_depth, order, limit)` method implementing decreasing-priority scope resolution across the holarchy. `HolonicDataset.resolve()` in `holonic.scope`. Two predicate classes shipped: `HasClassInInterior` (uses 0.3.3 class inventory) and `CustomSPARQL` (escape hatch). Three ordering modes: `"network"` (default, outbound+inbound portals), `"reverse-network"`, `"containment"`. Strict BFS topology. */
				comment acceptance1 /* Given a linear chain of four holons with a target class in the last holon, when resolve(HasClassInInterior(cls), from_holon=first, max_depth=3) is called, then the last holon is returned with distance=3. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic.scope", "HolonicDataset.resolve");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_scope.py::test_resolve_walks_outbound_portals";
				}
			}

			requirement <'R9.5'> {
				doc /* The library MUST ship a migration CLI to backfill graph-type declarations for pre-0.3.4 deployments. `holonic-migrate-registry` entry point, idempotent, dry-run by default. */
				comment acceptance1 /* Given a pre-0.3.4 registry without cga:HolonicGraph type declarations, when `holonic-migrate-registry --apply` is run, then every layer graph gains its type; a second invocation is a no-op. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic.cli.migrate_registry";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_typed_graphs.py::test_migration_is_idempotent";
					decidedBy = "decision:D-0.3.4-9";
				}
			}
		}

		package 'Shipped in 0.3.5' {
			requirement <'R9.6'> {
				doc /* The library MUST ship a projection plugin system. Projection pipelines are RDF-modeled specs (`cga:ProjectionPipelineSpec`) in the registry graph, carrying an `rdf:List` of `cga:ProjectionPipelineStep` entries. Python transforms are discovered via the `holonic.projections` entry-point group (both first-party and third-party). Pipelines reference transforms by registered name; registration validates name resolution. */
				comment acceptance1 /* Given a ProjectionPipelineSpec with one step referencing transform "strip_blank_nodes", when register_pipeline(spec) is called, then the spec is written to the registry as cga:ProjectionPipelineSpec and the transform is resolved via the entry-point registry. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic.plugins", "HolonicDataset.register_pipeline", "cga.ttl section 9");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_plugins.py::test_register_pipeline_validates_transform_names";
				}
			}

			requirement <'R9.7'> {
				doc /* The library MUST ship `HolonicDataset.register_pipeline()`, `attach_pipeline()`, `list_pipelines()`, `get_pipeline()`, and `run_projection()`. Running a pipeline emits a `prov:Activity` in the target holon's context graph with loose version tracking (`cga:transformVersion`) and host metadata (`cga:runHost`, `cga:runPlatform`, `cga:runPythonVersion`, `cga:runHolonicVersion`). Running with `store_as` refreshes metadata on the output graph per D-0.3.3-5. */
				comment acceptance1 /* Given a registered pipeline attached to a holon, when run_projection(holon, spec, store_as=out) is called, then a prov:Activity appears in the holon's context graph with all four cga:run* host metadata predicates populated. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("HolonicDataset", "holonic.plugins.host_metadata");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_plugins.py::test_run_projection_records_provenance";
					decidedBy = "decision:D-0.3.3-5";
				}
			}
		}

		package 'Shipped in 0.4.0' {
			requirement <'R9.8'> {
				doc /* The backend protocol MUST split into a mandatory core and an optional mixin. Implemented as `HolonicStore` (Protocol, mandatory) + `AbstractHolonicStore` (ABC, recommended base with hook points for optional methods). Backends declaring only the Protocol surface continue to work via the library's Python-fallback helpers. Optional native methods are dispatched via `hasattr`. The initial optional surface is a single method: `refresh_graph_metadata(graph_iri, registry_iri)`. */
				comment acceptance1 /* Given a store with a refresh_graph_metadata method, when MetadataRefresher.refresh_graph runs, then the native method is invoked; given a store without it, the Python fallback runs instead. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic.backends.store", "MetadataRefresher");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_deprecation_and_dispatch.py::test_metadata_refresher_dispatches_to_native";
				}
			}

			requirement <'R9.9'> {
				doc /* The library MUST preserve `GraphBackend` as a deprecated alias through the 0.4.x series and provide a migration guide (`docs/MIGRATION.md`). Deprecation warnings are suppressible via `HOLONIC_SILENCE_DEPRECATION=1`. Superseded by R9.18 in 0.5.0: the alias was removed as planned. */
				comment acceptance1 /* Given holonic 0.5.0, when code imports GraphBackend, then an AttributeError is raised (alias removed per R9.18). */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic/__init__.py", "holonic/backends/__init__.py", "holonic/backends/protocol.py");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_deprecation_and_dispatch.py::test_graphbackend_removed_from_holonic";
				}
			}

			requirement <'R9.10'> {
				doc /* The `HolonicDataset` constructor parameter previously named `registry_graph` MUST be renamed to `registry_iri` for consistency with internal usage. The old name was a deprecated alias through 0.4.x and was removed in 0.5.0 per R9.18. */
				comment acceptance1 /* Given holonic 0.5.0, when code passes registry_graph= to HolonicDataset, then a TypeError is raised (kwarg removed per R9.18). registry_iri= is the canonical parameter. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "HolonicDataset.__init__";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_deprecation_and_dispatch.py::test_registry_graph_kwarg_removed";
				}
			}
		}

		package 'Remaining (gated on evidence)' {
			requirement <'R9.11'> {
				doc /* The library SHOULD ship a `holonic.generators` module formalizing the existing `examples/` holarchy generators (company, research lab, random). */
				comment acceptance1 /* Given `from holonic.generators import company_holarchy`, when the generator is invoked with a seed, then a deterministic holarchy with documented structure is produced against any HolonicStore. */
				comment verifiedBy1 /* (pending implementation) */
				@SpecItem {
					priority = PriorityKind::SHOULD;
					implementation = ImplementationKind::verified;
					constrains = "holonic.generators (new module)";
				}
			}

			requirement <'R9.12'> {
				doc /* The library SHOULD offer a `metadata_updates="lazy"` mode (dirty tracking with `flush_metadata()`) if evidence emerges that eager and off modes leave a practical gap. */
				comment acceptance1 /* Given HolonicDataset(metadata_updates="lazy"), when multiple writes occur followed by flush_metadata(), then metadata reflects the final state without per-write overhead. */
				comment verifiedBy1 /* (pending implementation, gated on evidence from downstream usage) */
				@SpecItem {
					priority = PriorityKind::SHOULD;
					implementation = ImplementationKind::'in-progress';
					constrains = ("HolonicDataset", "MetadataRefresher");
				}
			}

			requirement <'R9.13'> {
				doc /* The registry SHOULD optionally aggregate per-holon membrane health for fast dashboards and scope-resolution health predicates. Semantics and invalidation rules to be decided before implementation. */
				comment acceptance1 /* Given a holarchy with recent membrane validations, when the registry is queried for aggregated health, then per-holon rollup values are returned without recomputation from scratch. */
				comment verifiedBy1 /* (pending implementation; design in open question OQ4) */
				@SpecItem {
					priority = PriorityKind::SHOULD;
					implementation = ImplementationKind::'in-progress';
					constrains = ("cga.ttl", "HolonicDataset", "registry schema");
				}
			}

			requirement <'R9.14'> {
				doc /* The scope resolver SHOULD gain additional predicate classes (`HasPortalProducing`, `HasShapeFor`, `LabelMatches`) if evidence emerges that `CustomSPARQL` is being used as a workaround for missing first-class predicates. */
				comment acceptance1 /* Given usage data showing CustomSPARQL patterns for portal/shape/label matching, when the named predicate classes ship, then the CustomSPARQL workarounds become first-class. */
				comment verifiedBy1 /* (pending implementation, gated on usage evidence) */
				@SpecItem {
					priority = PriorityKind::SHOULD;
					implementation = ImplementationKind::'in-progress';
					constrains = "holonic.scope";
				}
			}

			requirement <'R9.15'> {
				doc /* The library SHOULD ship a migration pass that synthesizes minimal `cga:ProjectionPipelineSpec` resources for projection graphs registered before 0.3.5, so historical projections get consistent provenance. */
				comment acceptance1 /* Given a pre-0.3.5 registry with projection layer graphs but no pipeline specs, when the migration CLI is run, then a minimal ProjectionPipelineSpec is synthesized for each projection and attached via cga:hasPipeline. */
				comment verifiedBy1 /* (pending implementation) */
				@SpecItem {
					priority = PriorityKind::SHOULD;
					implementation = ImplementationKind::'in-progress';
					constrains = "holonic.cli.migrate_projections (new CLI)";
				}
			}

			requirement <'R9.16'> {
				doc /* Pipeline steps SHOULD support per-step arguments (e.g. `filter_by_class(class_iri)`) via a `cga:stepArguments` JSON literal or structured argument record. */
				comment acceptance1 /* Given a pipeline step with transform_name="filter_by_class" and arguments={"class_iri": "urn:ex:Widget"}, when run_projection executes, then the transform receives the arguments as keyword args. */
				comment verifiedBy1 /* (pending implementation) */
				@SpecItem {
					priority = PriorityKind::SHOULD;
					implementation = ImplementationKind::'in-progress';
					constrains = ("ProjectionPipelineStep", "cga.ttl");
				}
			}

			requirement <'R9.17'> {
				doc /* The optional protocol surface SHOULD grow additively during 0.4.x with native hooks for scope walking, bulk load, and pipeline execution as backend-specific optimization opportunities arise. */
				comment acceptance1 /* Given a backend implementing an optional method like `walk_neighbors_native`, when the corresponding library helper dispatches, then `hasattr`-based detection invokes the native method without regressing duck-typed backends. */
				comment verifiedBy1 /* (pending per-method implementation, following the refresh_graph_metadata precedent from R9.8) */
				@SpecItem {
					priority = PriorityKind::SHOULD;
					implementation = ImplementationKind::'in-progress';
					constrains = ("holonic.backends.store", "AbstractHolonicStore");
				}
			}

			requirement <'R9.18'> {
				doc /* In 0.5.0, the `GraphBackend` alias MUST be removed along with the `registry_graph` kwarg and `ds.registry_graph` property. */
				comment acceptance1 /* Given holonic 0.5.0 installed, when code imports GraphBackend or passes registry_graph=, then an ImportError or TypeError is raised respectively. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic/__init__.py", "holonic/backends/__init__.py", "holonic/backends/protocol.py", "HolonicDataset");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_deprecation_and_dispatch.py::test_graphbackend_removed_from_holonic", "test:src/holonic/test/test_deprecation_and_dispatch.py::test_graphbackend_removed_from_backends_protocol", "test:src/holonic/test/test_deprecation_and_dispatch.py::test_registry_graph_kwarg_removed", "test:src/holonic/test/test_deprecation_and_dispatch.py::test_registry_graph_property_removed");
				}
			}
		}

		package 'Shipped in 0.4.1' {
			requirement <'R9.19'> {
				doc /* The library MUST ship a JupyterLite static build of the example notebooks for in-browser exploration without local Python installation. Build integrates with the existing `notebooks/` directory via `scripts/sync_notebooks_to_jlite.py`; output lands in `docs/source/_extra/jupyterlite/` so Sphinx's `html_extra_path` serves it at `/jupyterlite/` alongside the documentation. Notebook 13 (yFiles visualization) is excluded from in-browser execution because yFiles requires a Jupyter server extension that Pyodide cannot provide; the landing notebook `00_start_here.ipynb` documents this constraint. */
				comment acceptance1 /* Given the hosted documentation, when a reader opens the docs and follows the "Try in browser" link, then the JupyterLite lab loads and notebooks 01-12 execute against a Pyodide kernel without local Python installation. */
				comment verifiedBy1 /* docs/source/index.md "Try in browser" section + .readthedocs.yaml pre_build hooks + manual verification during release rehearsal */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("jupyterlite/", "scripts/sync_notebooks_to_jlite.py", ".readthedocs.yaml", "pixi.toml (tasks-jlite)", "docs/source/_extra/jupyterlite/");
				}
				@VerificationMethod { kind = VerificationMethodKind::inspect; }
			}
		}

		package 'Shipped in 0.4.2' {
			requirement <'R9.20'> {
				doc /* The library MUST provide `HolonicDataset.remove_holon(iri)` completing the CRUD lifecycle started by `add_holon()`. Cleans up the holon's registry entry, all four layer graphs (interior/boundary/projection/context), graph-typing triples, graph-level metadata records, the per-holon rollup, and cascades to `remove_portal()` for every portal named by an IRI where the holon is source or target. A blank-node portal where the holon is source or target MUST NOT cause the removal of the portal named by the IRI its identifier spells. Child holons that reference the removed holon via `cga:memberOf` are orphaned (their `memberOf` triple is removed) but not themselves deleted. Idempotent — returns `False` for a non-existent IRI rather than raising. Provenance activities stored in the removed holon's own context graph, which include every traversal that targeted it, are deleted with that graph. Provenance activities in other holons' graphs that reference the removed holon are preserved because provenance is immutable history. The layer graphs removed include each graph the holon binds with `cga:hasLayer`. Another holon registers a layer graph when a binding triple (`cga:hasInterior`, `cga:hasBoundary`, `cga:hasProjection`, `cga:hasContext`, or `cga:hasLayer`) with that holon as subject and the graph as object is stated in a named graph the call does not delete, and the registry types that subject `cga:Holon`. A binding triple stated in a layer graph the call deletes MUST NOT keep a layer graph. Layer graphs whose bindings register one another MUST be kept, and which layer graphs are kept MUST NOT depend on the order in which the holon bound them. A layer graph that another holon registers MUST keep its contents, its `cga:HolonicGraph` typing, and its metadata; the removed holon's binding to it and every triple in it whose subject is the removed holon and whose predicate is not in the PROV-O namespace (`http://www.w3.org/ns/prov#`) are deleted. The triples in it whose subject is the removed holon and whose predicate is in the PROV-O namespace MUST be kept. A deleted layer graph's `cga:ClassInstanceCount` records MUST be deleted with its other metadata. A portal or portal template named by an IRI that states its `cga:sourceHolon` in a deleted layer graph, of which the removed holon is neither source nor target, and which the registry does not record the removed holon as offering, MUST keep its triples in every graph other than the deleted layer graphs and the registry; its registry mirror, and the registry's `cga:offersTemplate` triples naming it, MUST be removed unless one graph that is neither the registry, nor a layer graph the call deletes, nor a graph the registry binds to a holon with `cga:hasInterior`, `cga:hasProjection`, or `cga:hasContext` states, for a mirror the registry types `cga:PortalTemplate`, that type with its `cga:sourceHolon`, and for any other mirror its `cga:sourceHolon` with its `cga:targetHolon` while no graph other than the layer graphs the call deletes types it `cga:PortalTemplate`. The registry triples about a blank node that states a `cga:sourceHolon` in a deleted layer graph MUST be kept. Which mirrors are removed MUST NOT depend on the order in which the holon bound its layer graphs. A binding triple whose subject the registry does not type `cga:Holon` MUST NOT keep a layer graph. A `cga:graphRole` value of the kept graph that layer registration writes (`cga:InteriorRole`, `cga:BoundaryRole`, `cga:ProjectionRole`, `cga:ContextRole`) MUST be removed when no other holon registers the graph under the predicate of that role; any other `cga:graphRole` value is kept. When `metadata_updates="eager"`, the metadata of each graph that held a removed portal and still exists, and of each kept layer graph from which the call deleted triples about the removed holon, MUST be refreshed. A portal template named by an IRI whose source is the removed holon, or whose IRI the registry records the removed holon as offering through `cga:offersTemplate` and `validate_iri` accepts, MUST be removed from every graph that holds its triples, together with the `cga:offersTemplate` triples naming it, and the metadata of each such graph that still exists MUST be refreshed when `metadata_updates="eager"` (R4.7). When `metadata_updates="eager"`, the registry MUST hold no `cga:tripleCount`, `cga:lastModified`, `cga:refreshedAt`, or `cga:ClassInstanceCount` record of a graph that held a removed portal or portal template, holds no triple after the call, and is bound as a layer by no registered holon. A graph that the call leaves with no triple and that a registered holon still binds keeps its metadata, refreshed. */
				comment acceptance1 /* Given a holon with interior, boundary, and context layer graphs, plus a portal from it and a portal to it, plus a child holon referencing it as `cga:memberOf`, when `remove_holon(iri)` is called, then the holon is gone from `list_holons()`, all four layer graphs are deleted via `backend.graph_exists()=False`, both portals are gone from `find_portals_from`/`find_portals_to`, and the child remains in `list_holons()` but without its `memberOf` triple. Given two holons sharing one boundary graph, when one is removed, then the graph's triples remain and the other holon's membrane validation is unchanged; when the second is removed, then the graph is deleted. Given a graph that holon A registers as interior and holon B registers as boundary, when A is removed, then the registry holds `cga:graphRole cga:BoundaryRole` and no `cga:graphRole cga:InteriorRole` for the graph. Given two holons sharing one boundary graph that stores a portal from the first, with `metadata_updates="eager"`, when the first is removed, then the recorded `cga:tripleCount` of the graph equals its triple count. Given two holons sharing one boundary graph that holds a `cga:permitsType` triple about the first and a binding of the graph by an unregistered subject, and a third holon whose interior binds the first holon to the graph, when both sharing holons are removed, then the graph and its registry typing are deleted; after the first removal alone, the graph holds no triple about the first holon. Given a holon that binds a graph with `cga:hasLayer` and no other holon registers it, when the holon is removed, then the graph is deleted. Given a holon A whose interior states holon B's `cga:hasBoundary` binding to A's boundary graph, when A is removed, then the boundary graph and the interior are deleted, in either order of A's layer registrations. Given a holon A whose context graph states holon B's `cga:hasProjection` binding to A's projection graph, and whose projection graph states holon C's `cga:hasContext` binding to A's context graph, when A is removed, then both graphs are kept, `get_holon` lists the projection graph among B's projection graphs, and it lists the context graph among C's context graphs. Given a traversal from holon A into holon B, when B is removed, then the traversal activity is deleted; when A is removed instead, then the activity remains in B's context graph. Given a traversal from holon A into holon B and a holon C that registers B's context graph, when B is removed, then `collect_audit_trail` still reports the traversal, and the graph still states B `prov:wasDerivedFrom` A and no longer states B's `cga:lastProjectionHash`; when a holon is then added under B's IRI, `derivation_chain` returns A, and a traversal from A into it injects A's interior. Given two holons sharing one boundary graph that states a `cga:permitsType` triple and a `prov:wasAttributedTo` triple about the first, when the first is removed, then the graph keeps the `prov:wasAttributedTo` triple about it and no other triple about it. Given a blank-node portal from the holon, whose identifier spells the IRI of an open portal between two other holons, when `remove_holon(iri)` is called, then `find_path` still returns the other portal between its holons. Given a portal and a portal template declared only in a holon's interior, and another holon's interior that states only their `cga:sourceHolon`, when the first holon is removed, then `find_portals_from` and `find_portal_templates` return neither and `traverse_template` raises `ValueError`. When the other interior instead states the template's `cga:sourceHolon` with a `cga:targetHolon` and no type, or types the portal `cga:PortalTemplate` with its `cga:sourceHolon`, then after the removal the registry holds no triple about the template or the portal respectively. Given a holon that binds two layer graphs no other holon binds, a portal declared in the first, the second typing the portal `cga:PortalTemplate`, and another holon's interior that states the portal's `cga:sourceHolon` and `cga:targetHolon`, when the holon is removed, then the registry keeps the portal's mirror and `find_portals_from` returns the portal, in either order of the holon's layer registrations. When the second graph instead also declares the portal, or types a template `cga:PortalTemplate` with its `cga:sourceHolon`, and no other graph does, then the registry holds no triple about the portal or the template, in either order. Given a holon that offers a template and is the source of a portal, and a registry that also records it as offering a template whose IRI contains `|`, when the holon is removed, then it is no longer listed, no graph holds its template, its portal, or an offering link, and `find_portal_templates` returns the other template. Given a template whose offering holon registers no boundary, with `metadata_updates="eager"`, when the offering holon is removed, then the registry holds no triple about the graph the template was written to. Given a graph that another holon binds as a layer and that holds only a portal from the removed holon or only a `cga:permitsType` triple about it, with `metadata_updates="eager"`, when the holon is removed, then the graph's recorded `cga:tripleCount` is 0 and the registry keeps its `cga:HolonicGraph` typing and `cga:graphRole`. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("HolonicDataset.remove_holon", "holonic/client.py", "holonic/sparql.py (REMOVE_REGISTRY_MIRRORS_DECLARED_ONLY_IN_GRAPHS_TEMPLATE)", "holonic/sparql.py (HOLON_STATED_OUTSIDE_PROV_IN_GRAPH_TEMPLATE)", "holonic/sparql.py (DELETE_HOLON_STATEMENTS_OUTSIDE_PROV_TEMPLATE)");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_lifecycle.py::TestRemoveHolon", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolonSharedLayer", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolonSharingScope", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolonIgnoresBindingsInDeletedLayers", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolonProvenance", "test:src/holonic/test/test_lifecycle.py::TestADeletedLayerGraphLosesOnlyItsOwnRegistryTriples", "test:src/holonic/test/test_fuseki_integration.py::TestFusekiRemoveHolonProvenance", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolonWithEagerMetadata::test_class_inventory_of_a_deleted_graph_is_removed", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolon::test_a_portal_between_other_holons_declared_in_its_boundary_is_removed", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_removes_templates_it_offers", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_removes_templates_declared_in_its_deleted_layer_graph", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_refreshes_a_graph_that_held_a_template_it_offers", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_leaves_no_metadata_about_a_graph_it_empties", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolonWithEagerMetadata::test_an_emptied_graph_another_holon_binds_keeps_its_metadata", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_ignores_an_offering_link_outside_the_registry", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_ignores_a_blank_node_it_offers", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_keeps_an_iri_template_spelled_like_a_blank_node_it_offers", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_skips_an_offered_iri_no_query_can_name", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolon::test_a_copied_declaration_in_a_deleted_graph_leaves_the_portal_it_copies", "test:src/holonic/test/test_lifecycle.py::TestRegistryMirrorRule", "test:src/holonic/test/test_portal.py::TestIriSpelledAsABlankNode::test_remove_holon_keeps_the_iri_portal");
					decidedBy = ("decision:D-0.9.0-6", "decision:D-0.9.0-8", "decision:D-0.9.0-9", "decision:D-0.9.0-11", "decision:D-0.9.0-17", "decision:D-0.9.0-19");
				}
			}

			requirement <'R9.21'> {
				doc /* The library MUST provide `HolonicDataset.remove_portal(portal_iri)` completing the CRUD lifecycle started by `add_portal()`. Removes all triples with `portal_iri` as subject from every graph containing them (typically the source holon's boundary graph and the registry mirror). The boundary graph itself is preserved — sibling portals and SHACL shapes in the same graph are unaffected. Idempotent — returns `False` for a non-existent portal IRI rather than raising. Metadata refresh fires per affected graph when `metadata_updates="eager"`. */
				comment acceptance1 /* Given a source holon with two portals declared in the same boundary graph plus a SHACL shape, when `remove_portal(portal_a)` is called, then portal_a is absent from `find_portals_from(source)`, portal_b is still discoverable, and the SHACL shape is still present in the boundary graph. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("HolonicDataset.remove_portal", "holonic/client.py");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_lifecycle.py::TestRemovePortal";
				}
			}

			requirement <'R9.22'> {
				doc /* The `add_portal()` method MUST support creation of all portal subtypes declared in the CGA ontology (`cga:TransformPortal`, `cga:IconPortal`, `cga:SealedPortal`) as well as downstream subclasses via three additive parameters: `construct_query` is optional (default `None`); `portal_type` is a customizable RDF type (default `"cga:TransformPortal"`); `extra_ttl` accepts additional Turtle triples for predicates carried by downstream portal subclasses. All existing positional calls continue to work unchanged. Portal discovery (`find_portals_from/to/direct`) MUST match any portal subtype — the pre-0.4.2 hardcoded filter on `cga:TransformPortal` is relaxed because the `cga:sourceHolon` + `cga:targetHolon` predicate pair uniquely identifies a portal regardless of its specific subtype. Discovery queries use `SELECT DISTINCT` to deduplicate results across the boundary graph and registry mirror. The CGA ontology ships `cga:IconPortal` (previously undeclared) and SHACL shapes (`cga:IconPortalShape`, `cga:SealedPortalShape`) that warn when these subtypes carry `cga:constructQuery`; `cga:TransformPortalShape` continues to require exactly one `cga:constructQuery`. */
				comment acceptance1 /* Given a portal created with `portal_type="cga:SealedPortal"` and no `construct_query`, when `find_portals_from(source)` is called, then exactly one `PortalInfo` is returned with `construct_query=None`; and given a portal created with `extra_ttl` carrying a downstream predicate, when the boundary graph is queried by SPARQL for that predicate, then the extra triples are present; and given a TransformPortal without a constructQuery or a SealedPortal/IconPortal carrying one, when the registry is validated against `cga-shapes.ttl`, then the corresponding shape reports a violation (for TransformPortal) or warning (for SealedPortal and IconPortal). */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("HolonicDataset.add_portal", "holonic/client.py", "holonic/sparql.py (FIND_PORTALS_FROM)", "holonic/sparql.py (FIND_PORTALS_TO)", "holonic/sparql.py (FIND_PORTAL_DIRECT)", "holonic/ontology/cga.ttl (cga:IconPortal)", "holonic/ontology/cga-shapes.ttl (cga:IconPortalShape)", "holonic/ontology/cga-shapes.ttl (cga:SealedPortalShape)");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_lifecycle.py::TestAddPortalExtensibility", "test:src/holonic/test/test_ontology.py::TestPortalSubtypeShapeSemantics");
				}
			}
		}

		package 'Shipped in 0.6.0' {
			requirement <'R9.23'> {
				doc /* Portal discovery queries MUST return the portal's RDF type (excluding base `cga:Portal`) as a `portal_type` field on `PortalInfo`, `PortalSummary`, and `PortalDetail`. All five discovery SPARQL queries include `OPTIONAL { ?portal a ?portalType . FILTER(?portalType != cga:Portal) }`. */
				comment acceptance1 /* Given a TransformPortal, when `find_portals_from()` is called, then `portal.portal_type` contains `"urn:holonic:ontology:TransformPortal"`. Given a SealedPortal, when `get_portal()` is called, then `detail.portal_type` contains `"SealedPortal"`. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic/model.py (PortalInfo)", "holonic/console_model.py (PortalSummary)", "holonic/console_model.py (PortalDetail)", "holonic/sparql.py", "holonic/client.py");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestPortalTypeInDataModel";
				}
			}

			requirement <'R9.24'> {
				doc /* `traverse_portal()` MUST check the portal's RDF type and `cga:isTraversable` before executing the CONSTRUCT query. If the portal is typed `cga:SealedPortal` or a subclass of it, or declares, in a graph that declares the portal (R4.8), a `cga:isTraversable` value other than the `xsd:boolean` `true`, it MUST raise `SealedPortalError` (a `ValueError` subclass) regardless of whether the portal carries a `constructQuery`. The `xsd:boolean` `true` is a literal of datatype `xsd:boolean` whose lexical form is `true` or `1`. A portal with no `cga:isTraversable` value is not blocked by it. Every reader of `cga:isTraversable` MUST make this decision in its query from the value's datatype and lexical form as the store holds them, on the rdflib and the Fuseki backend, and with bindings passed to the store or written into the query text. If the portal is typed `cga:IconPortal` or a subclass of it, it MUST return an empty projection, and `traverse()` MUST NOT inject into the target, register an interior on it, or record a traversal activity. Membrane validation and its record are not affected: with `validate=True` and an `agent_iri`, `traverse()` records the validation activity in the target's context graph and registers that graph as `cga:hasContext`. A subclass is recognized as R4.5 states. Where several direct portals join the source and target, `traverse()` and `dry_run()` MUST use one that is neither sealed, nor declares such a value, nor is a blank node, and raise `SealedPortalError` only when every direct portal is blocked. When no direct portal is traversable and the portal `find_portal` returns is a blank node, `traverse()` and `dry_run()` MUST raise `ValueError` and MUST NOT run any portal. `cga-shapes.ttl` MUST report a Violation for a `cga:isTraversable` value that is not an `xsd:boolean`. `add_portal` and `add_portal_template` MUST raise `ValueError` and write nothing when the Turtle they would write states `cga:isTraversable`, for any subject, with a value that is not an `xsd:boolean` literal with a valid lexical form. `bulk_load` MUST raise `ValueError` at a portal whose Turtle states such a value and MUST NOT write that portal or the items after it; the holons and the earlier portals of the call stay written (holonic#98). */
				comment acceptance1 /* Given a SealedPortal with or without a CONSTRUCT query, or a TransformPortal declaring `cga:isTraversable false`, when `traverse_portal()` or `traverse()` is called, then `SealedPortalError` is raised with a message identifying the portal. Given an IconPortal, when `traverse()` is called with an agent, then the projection is empty, the target's interior graph is unchanged, a target without a registered interior still has none, and no `prov:wasDerivedFrom` is recorded for the target. Given a portal typed with a direct or an indirect subclass of `cga:SealedPortal` or `cga:IconPortal` whose `rdfs:subClassOf` chain the registry graph or the ontology graph `urn:holonic:ontology:cga` states within that one graph (R4.5), when `traverse()` is called, then it raises `SealedPortalError` or returns an empty projection as for the class itself. Given a blocked portal and an open portal between the same two holons, registered in either order, when `traverse()` or `dry_run()` is called, then the open portal's projection is returned, including when the blocked portal is typed with a subclass of `cga:SealedPortal`. Given a portal that is a blank node and an open portal between the same two holons, when `traverse()` is called, then the open portal's projection is returned whichever portal the store returns first. Given a portal whose `cga:isTraversable` value, written around the library's methods, is the plain literal `"false"` or the integer `0`, when the registry is validated against `cga-shapes.ttl`, then a Violation is reported. Given `add_portal`, `add_portal_template`, or `bulk_load` with that portal alone called with `extra_ttl` that states `cga:isTraversable` as `"false"`, `"0"`, `0`, or `"false"^^xsd:string`, then `ValueError` is raised and no graph changes. Given `bulk_load` called with two holons and two portals, of which the second states such a value, then `ValueError` is raised, the two holons and the first portal are written, and the second portal is not. Given one of them called with `extra_ttl` that states `cga:isTraversable false` or `true`, then the portal or template is declared, and it is blocked exactly when the value is `false`. Given a portal or template whose `cga:isTraversable` value, written with `parse_into` or with `HolonicDataset.update`, is `false`, `"0"^^xsd:boolean`, `"false"`, `"true"`, `"0"`, `1`, `"yes"^^xsd:boolean`, `"true "^^xsd:boolean`, an IRI, a blank node, or `"true"@en`, or written with `HolonicDataset.update` as `"TRUE"^^xsd:boolean`, with bindings passed to the store or written into the query text, then `find_portals_from` reports the portal with `is_traversable` False, `find_path` does not cross it, `traverse_portal`, `traverse`, and `traverse_template` raise `SealedPortalError` with `declared_not_traversable` True, and the target's interior is unchanged. Given one whose value is `true` or `"1"^^xsd:boolean`, or that has no value, then it is reported traversable and is traversed. Given a blank-node portal as the only portal between two holons, whose identifier spells the IRI of an open portal between two other holons, when `traverse()` or `dry_run()` is called, then `ValueError` is raised and the target's interior is unchanged. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic/client.py (traverse_portal)", "holonic/client.py (traverse)", "holonic/client.py (dry_run)", "holonic/client.py (add_portal)", "holonic/client.py (bulk_load)", "holonic/client.py (add_portal_template)", "holonic/client.py (traverse_template)", "holonic/model.py (SealedPortalError)", "holonic/sparql.py (IS_CLOSED_PORTAL)", "holonic/sparql.py (BLOCKED_PORTALS)", "holonic/sparql.py (BLOCKED_AMONG_TEMPLATE)", "holonic/ontology/cga-shapes.ttl (cga:IsTraversableShape)");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					trackedBy = "issue:98";
					validatedBy = ("test:src/holonic/test/test_verified_gaps.py::TestSealedPortalEnforcement", "test:src/holonic/test/test_portal.py::TestPortalTraversability", "test:src/holonic/test/test_portal.py::TestDirectTraversalChoosesAnOpenPortal", "test:src/holonic/test/test_portal.py::TestPortalSubclassTraversability", "test:src/holonic/test/test_portal.py::TestSealedSubclassBesideAnOpenPortal", "test:src/holonic/test/test_portal.py::TestBlankNodePortal", "test:src/holonic/test/test_ontology.py::TestIsTraversableShape", "test:src/holonic/test/test_portal.py::TestTraversabilityIsWrittenAsABoolean", "test:src/holonic/test/test_portal.py::TestTraversalFailsClosedOnAValueOtherThanTrue", "test:src/holonic/test/test_declaring_graph.py::TestPortalTypeAxioms::test_an_axiom_in_the_ontology_graph_seals", "test:src/holonic/test/test_portal.py::TestSubclassAxiomInTheOntologyGraph", "test:src/holonic/test/test_fuseki_integration.py::TestFusekiPortalTraversability::test_a_value_other_than_true_blocks", "test:src/holonic/test/test_portal.py::TestBlankNodeSpellingAnotherPairsPortal");
					decidedBy = ("decision:D-0.9.0-3", "decision:D-0.9.0-7", "decision:D-0.9.0-9", "decision:D-0.9.0-13", "decision:D-0.9.0-17");
				}
			}

			requirement <'R9.25'> {
				doc /* `traverse()` MUST register the target interior graph as `cga:hasInterior` after injection. It MUST look up existing registered interiors first and inject into the first one found; if none exist, it falls back to the `{target_iri}/interior` convention name. This ensures `validate_membrane()` can see the injected data. */
				comment acceptance1 /* Given a target holon with no pre-existing interior, when `traverse()` injects triples, then `GET_HOLON_INTERIORS` returns the injected graph and `validate_membrane()` validates against the injected data, not an empty graph. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic/client.py (traverse)";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestTraverseInteriorRegistration";
				}
			}

			requirement <'R9.26'> {
				doc /* `get_holon()` MUST use a direct filtered SPARQL query (O(1) in holarchy size) rather than scanning all holons via `iter_holons()`. */
				comment acceptance1 /* Given 20 holons, when `get_holon()` is called, then the method source does not reference `iter_holons`. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic/client.py (get_holon)";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestGetHolonEfficiency";
				}
			}

			requirement <'R9.27'> {
				doc /* `validate_all()` MUST validate membranes for all holons and return `dict[str, MembraneResult]`. */
				comment acceptance1 /* Given 2 holons, when `validate_all()` is called, then a dict with 2 entries is returned, each value a `MembraneResult`. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic/client.py (validate_all)";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestValidateAll";
				}
			}

			requirement <'R9.28'> {
				doc /* `traverse()` MUST accept `fail_on_breach: bool = False`. When True and validation returns COMPROMISED, it MUST raise `MembraneBreachError`. When True and membrane validation fails or raises, `KeyboardInterrupt` included, the projection MUST NOT be written and the target interior MUST be unchanged. `traverse_template()` MUST do the same. */
				comment acceptance1 /* Given a traversal that produces COMPROMISED validation, when `fail_on_breach=True`, then `MembraneBreachError` is raised and the target interior is unchanged. Injected nodes of a type no shape targets compromise the membrane (R3.7). Given a target boundary whose shape's targets cannot be evaluated, when `traverse()` or `traverse_template()` is called with `fail_on_breach=True`, then the target interior is unchanged; when validation raises any other exception, `KeyboardInterrupt` included, then the target interior is unchanged. Given a projection that carries blank nodes, and a target interior that already holds an equal blank-node subgraph, when validation returns COMPROMISED or raises under `fail_on_breach=True`, then the target interior is unchanged. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic/client.py (traverse)", "holonic/client.py (traverse_template)", "holonic/_traversal.py (_deliver)");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestFailClosedTraversal";
					decidedBy = "decision:D-0.9.0-18";
				}
			}

			requirement <'R9.29'> {
				doc /* `update_portal()` MUST update portal properties in-place without requiring remove+add. Uses per-graph SPARQL DELETE for old values and Turtle parse for new values. */
				comment acceptance1 /* Given a portal with a CONSTRUCT query, when `update_portal(construct_query=new_query)` is called, then `get_portal()` returns the new query. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic/client.py (update_portal)";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestPortalUpdate";
				}
			}

			requirement <'R9.30'> {
				doc /* `traverse_path()` MUST execute multi-hop traversals by calling `find_path()` and then traversing each portal of the returned path in order, with the behavior of `traverse()` for that portal. It MUST NOT resolve a hop to another portal between the same two holons. It MUST pass `capability` to `find_path()` and `unscoped_portals_allowed` to the traversal of each hop. Raises `ValueError` if no path exists. Records provenance per hop when `agent_iri` is provided. */
				comment note1 /* Provisional (C6): traversing the portals `find_path()` returns without resolving a hop to another portal, and passing `capability` and `unscoped_portals_allowed`, which 0.9.0 added. */
				comment acceptance1 /* Given a 3-holon chain A->B->C, when `traverse_path("A", "C")` is called, then 2 hops are executed and provenance records exist for each. Given a blocked portal and an open portal between the same two holons, registered in either order, when `traverse_path()` is called, then the target interior holds the open portal's projection. Given a shorter route whose portals do not serve a capability and a longer route whose portals do, when `traverse_path(source, target, capability=c)` is called, then only the portals of the longer route are traversed. Given one portal declared from `s` to `a` with `cga:servesCapability c` in one graph and from `s` to `b` without it in another, when `traverse_path(s, b, capability=c)` is called, then `ValueError` reports no path. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic/client.py (traverse_path)";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					trackedBy = "issue:137";
					validatedBy = ("test:src/holonic/test/test_verified_gaps.py::TestTraversePath", "test:src/holonic/test/test_portal.py::TestTraversePathFollowsFoundPortals", "test:src/holonic/test/test_portal.py::TestCapabilityPortals::test_traverse_path_follows_only_the_capability_portals", "test:src/holonic/test/test_portal.py::TestCapabilityPortals::test_traverse_path_forwards_the_unscoped_opt_in", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_traverse_path_crosses_only_the_declaration_that_serves_the_capability");
					decidedBy = "decision:D-0.9.0-9";
				}
			}

			requirement <'R9.31'> {
				doc /* `dry_run()` MUST simulate a traversal without mutating state. Runs the CONSTRUCT, merges with existing interiors in memory, validates against boundary shapes, and returns `(projected_graph, membrane_result)`. */
				comment acceptance1 /* Given a source and target with data, when `dry_run()` is called, then projected triples are returned, a membrane result is returned, and the target interior is empty. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic/client.py (dry_run)";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestPortalDryRun";
				}
			}

			requirement <'R9.32'> {
				doc /* `last_traversal(holon_iri)` MUST return the most recent `TraversalRecord` targeting a holon. `derivation_chain(holon_iri)` MUST walk `prov:wasDerivedFrom` to return upstream holon IRIs. */
				comment acceptance1 /* Given traversals A->B->C, when `derivation_chain("C")` is called, then `["B", "A"]` is returned. When `last_traversal("C")` is called, then a `TraversalRecord` with `target_iri="C"` is returned. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic/client.py (last_traversal)", "holonic/client.py (derivation_chain)");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestPerHolonProvenanceHelpers";
				}
			}

			requirement <'R9.33'> {
				doc /* `compose(holon_iris)` MUST union interior graphs across multiple holons into a single `rdflib.Graph`. Accepts optional `layers` parameter for specifying which layer types to include. */
				comment acceptance1 /* Given holons A and B with different vocabularies, when `compose(["A", "B"])` is called, then the returned graph contains triples from both holons' interiors. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic/client.py (compose)";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestCompositionViews";
				}
			}

			requirement <'R9.34'> {
				doc /* `rollback_traversal(activity_iri)` MUST undo a traversal by re-running the CONSTRUCT of the portal or portal template the activity used (R5.5) and removing the projected triples from the target interior. Returns the number of triples removed. */
				comment note1 /* Provisional (C6): re-running the CONSTRUCT of the portal or portal template the activity used, which 0.9.0 added. */
				comment acceptance1 /* Given a recorded traversal, when `rollback_traversal(activity_iri)` is called, then the target interior is empty. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic/client.py (rollback_traversal)";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					trackedBy = "issue:137";
					validatedBy = ("test:src/holonic/test/test_verified_gaps.py::TestRollback", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_rollback_removes_one_targets_injection");
					decidedBy = ("decision:D-0.9.0-5", "decision:D-0.9.0-18");
				}
			}

			requirement <'R9.35'> {
				doc /* `traverse_portal()` MUST support source layer scoping. When a portal declares `cga:sourceLayer cga:ProjectionRole`, the CONSTRUCT runs against projection graphs only. When no `sourceLayer` is declared but the source holon has projection graphs, the CONSTRUCT defaults to projection scope. Portals can force full-dataset access via `cga:sourceLayer cga:DatasetRole`; `cga:sourceLayer cga:InteriorRole` scopes the CONSTRUCT to the source's interior graphs. Only these three IRIs select a scope. Any other value, including a literal that spells one of them, MUST scope the CONSTRUCT as if no `sourceLayer` were declared. `traverse_template()` MUST apply the same rule. */
				comment note1 /* Provisional (C6): the scopes that `cga:DatasetRole` and `cga:InteriorRole` select, matching only the three IRIs, and applying the rule to `traverse_template()`, which 0.9.0 added. */
				comment acceptance1 /* Given a source holon with PII in the interior and a sanitized projection, when a portal without explicit sourceLayer is traversed, then the CONSTRUCT sees only projection data and PII does not leak. Given a portal or template whose `sourceLayer` is `<urn:ex:NoDatasetRole>`, when it is traversed, then the CONSTRUCT does not see another holon's interior. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic/client.py (traverse_portal)", "holonic/client.py (traverse_template)");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					trackedBy = "issue:137";
					validatedBy = ("test:src/holonic/test/test_verified_gaps.py::TestPortalConstructScope", "test:src/holonic/test/test_portal.py::TestSourceLayerMatchesTheTerm");
					decidedBy = "decision:D-0.9.0-9";
				}
			}

			requirement <'R9.36'> {
				doc /* `traverse()` MUST compute a SHA-256 hash of the projected graph and compare against a stored hash (`cga:lastProjectionHash`) in the target's context graph. When hashes match, injection is skipped and the traversal is recorded as a no-op. Hash tracking is active only when `agent_iri` is provided. */
				comment acceptance1 /* Given two identical traversals, when the second is executed with `agent_iri`, then the audit trail contains a record with "no-op" in its label. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic/client.py (traverse)";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestIncrementalTraversal";
					decidedBy = "decision:D-0.9.0-11";
				}
			}

			requirement <'R9.37'> {
				doc /* `freshness(holon_iri)` MUST return a `timedelta` since the most recent traversal. `is_stale(holon_iri, max_age)` MUST return True when freshness exceeds the threshold. `stale_holons(max_age)` MUST return all holons exceeding the threshold. */
				comment acceptance1 /* Given a traversal with agent_iri, when `freshness()` is called, then a `timedelta` is returned. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic/client.py (freshness)", "holonic/client.py (is_stale)", "holonic/client.py (stale_holons)");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestStalenessTracking";
				}
			}
		}

		package 'Shipped in 0.7.1' {
			requirement <'R9.38'> {
				doc /* `collect_audit_trail()` MUST accept optional `limit`, `offset`, `since`, and `kind` parameters for SPARQL-level pagination. Filtering is pushed to the SPARQL engine via `ORDER BY DESC(?timestamp) LIMIT/OFFSET` and `FILTER(?timestamp > ...)`. Calling with no arguments returns the full trail (backward compatible). */
				comment acceptance1 /* Given 100 traversals, when `collect_audit_trail(limit=5, offset=10)` is called, then exactly 5 records are returned starting from the 11th most recent. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic/client.py (collect_audit_trail)";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_audit.py::TestCollectAuditTrail";
				}
			}

			requirement <'R9.39'> {
				doc /* `get_activity(activity_iri)` MUST return a `TraversalRecord` or `ValidationRecord` for a single provenance activity, or None if not found. Single SPARQL query per attempt. */
				comment acceptance1 /* Given a recorded traversal activity, when `get_activity(iri)` is called, then a `TraversalRecord` with matching fields is returned. */
				comment verifiedBy1 /* (verified via collect_audit_trail round-trip) */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic/client.py (get_activity)";
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
			}

			requirement <'R9.40'> {
				doc /* `classify_sparql(query)` MUST return the SPARQL form (`'select'`, `'ask'`, `'construct'`, `'describe'`, `'update'`) by stripping comments and string literals before keyword matching. Raises `ValueError` for unclassifiable queries. */
				comment acceptance1 /* Given `"PREFIX ex: <urn:ex:> SELECT ?s WHERE { ?s ?p ?o }"`, when `classify_sparql()` is called, then `'select'` is returned. */
				comment verifiedBy1 /* (utility function; exercised by downstream consumers) */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = "holonic/client.py (classify_sparql)";
				}
				@VerificationMethod { kind = VerificationMethodKind::demo; }
			}

			requirement <'R9.41'> {
				doc /* `validate_iri(iri)` MUST be a public entry point to the library's IRI validation. Raises `ValueError` for empty strings or characters unsafe in Turtle/SPARQL contexts. */
				comment acceptance1 /* Given `validate_iri("<unsafe>")`, when called, then `ValueError` is raised. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic/client.py (validate_iri)", "holonic/client.py (_validate_iri)");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_audit_remediation.py::TestIRIValidation", "test:src/holonic/test/test_portal.py::TestIriThatSparqlCannotName");
				}
			}

			requirement <'R9.42'> {
				doc /* `holarchy_summary(max_age=, recent_limit=)` MUST return a `HolarchySummary` dataclass aggregating holon count, portal count, root count, health distribution, staleness count, and recent activities. */
				comment acceptance1 /* Given a holarchy with 3 holons and 2 portals, when `holarchy_summary()` is called, then `summary.holon_count == 3` and `summary.portal_count == 2`. */
				comment verifiedBy1 /* (integration method; exercised by downstream console) */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic/client.py (holarchy_summary)", "holonic/console_model.py (HolarchySummary)");
				}
				@VerificationMethod { kind = VerificationMethodKind::demo; }
			}

			requirement <'R9.43'> {
				doc /* `on_traversal(callback)` and `on_validation(callback)` MUST register callbacks that fire synchronously after each `traverse()` or `validate_membrane()`. Callbacks receive the relevant arguments (source, target, projected, membrane_result for traversal; holon_iri, result for validation). */
				comment acceptance1 /* Given a registered callback, when `traverse()` completes, then the callback has been called exactly once with the traversal arguments. */
				comment verifiedBy1 /* (callback mechanism; exercised by downstream console EventBroker) */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic/client.py (on_traversal)", "holonic/client.py (on_validation)", "holonic/client.py (traverse)", "holonic/client.py (validate_membrane)");
				}
				@VerificationMethod { kind = VerificationMethodKind::demo; }
			}

			requirement <'R9.44'> {
				doc /* `MembraneResult.shape_violations` MUST carry a `list[ShapeViolation]` populated from the pyshacl report graph. `ShapeViolation` has fields: `shape_iri`, `focus_node`, `path`, `value`, `message`, `severity`. */
				comment acceptance1 /* Given a membrane violation, when `validate_membrane()` returns, then `result.shape_violations[0].focus_node` identifies the offending node. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("holonic/model.py (ShapeViolation)", "holonic/model.py (MembraneResult)", "holonic/client.py (_parse_shacl_report)");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_membrane.py::TestShapeViolationDetail::test_focus_node_identifies_the_offending_node";
				}
			}
		}

		package 'Shipped in 0.9.0' {
			requirement <'R9.45'> {
				doc /* The library MUST provide `HolonicDataset.remove_layer(holon_iri, graph_iri)`, which removes every `cga:hasInterior`, `cga:hasBoundary`, `cga:hasProjection`, `cga:hasContext`, and `cga:hasLayer` binding from the holon to the graph in the registry and keeps the holon. Another holon binds the graph by the rule R9.20 states for `remove_holon`. When no other holon binds the graph, the graph MUST be deleted with its registry typing, its metadata, and its `cga:ClassInstanceCount` records, and the method MUST return `True`. The registry mirror of a portal or portal template named by an IRI that states its `cga:sourceHolon` in the deleted graph, and the registry's `cga:offersTemplate` triples naming it, MUST be removed, by the rule R9.20 states for the layer graphs `remove_holon` deletes, unless one graph other than the registry, the deleted graph, and the graphs the registry binds to a holon with `cga:hasInterior`, `cga:hasProjection`, or `cga:hasContext` states, for a mirror the registry types `cga:PortalTemplate`, that type with its `cga:sourceHolon`, and for any other mirror its `cga:sourceHolon` with its `cga:targetHolon` while no graph other than the deleted graph types it `cga:PortalTemplate`; the portal's or template's triples in every other graph MUST be kept. When another holon binds the graph, the graph MUST keep its contents other than the triples whose subject is `holon_iri` and whose predicate is not in the PROV-O namespace (`http://www.w3.org/ns/prov#`), including the portals declared in it, and the method MUST return `False`. The triples in it whose subject is `holon_iri` and whose predicate is in the PROV-O namespace MUST be kept. A `cga:graphRole` value of the kept graph that layer registration writes MUST be removed when no other holon binds the graph under the predicate of that role. The method MUST raise `ValueError` and change nothing when the registry holds no layer binding from the holon to the graph, and when `graph_iri` is the registry graph or one of the ontology graphs `urn:holonic:ontology:cga` and `urn:holonic:ontology:cga-shapes`, whichever writer bound it. It MUST NOT record provenance. When `metadata_updates="eager"`, the metadata of the registry and of a kept graph from which the call deleted triples about the holon MUST be refreshed. */
				comment acceptance1 /* Given two holons that register one boundary graph, when `remove_layer` is called for the first, then the first holon binds no graph there, the graph keeps every triple whose subject is not the first holon, and the second holon's membrane validation is unchanged; when `remove_layer` is then called for the second, then the graph is deleted. Given a holon with two interior graphs, when `remove_layer` is called for one, then that graph is deleted and the holon keeps the other. Given a graph that one registered holon binds and an unregistered subject binds in another holon's interior, when `remove_layer` is called for the registered holon, then the graph is deleted. Given a holon that does not bind a graph, when `remove_layer` is called, then `ValueError` is raised and the graph is unchanged. Given a holon that `add_boundary` bound to the registry graph or an ontology graph, when `remove_layer` is called for that graph, then `ValueError` is raised and the dataset is unchanged. Given a holon whose unshared boundary declares a portal or a portal template that no other graph declares, when `remove_layer` is called for that boundary, then no graph holds a triple about the portal or template, and `find_portals_from` and `find_portal_templates` return neither. Given a shared boundary that declares a portal, when `remove_layer` is called for one of its holons, then the portal is still found. Given a portal or portal template declared in two boundaries of one holon, when `remove_layer` is called for one of them, then the other boundary still declares it and `find_portals_from` or `find_portal_templates` still returns it. Given a traversal that copied the declarations of portals between other holons into a holon's interior, when `remove_layer` is called for that interior, then the graphs that declared those portals are unchanged and `find_portals_from` still returns them. Given a portal and a portal template declared only in a holon's interior, and another holon's interior that states only their `cga:sourceHolon`, when `remove_layer` is called for the first interior, then `find_portals_from` and `find_portal_templates` return neither and `traverse_template` raises `ValueError`; when the other interior states the portal's `cga:targetHolon` and the template's type `cga:PortalTemplate` as well, then both are still found; when it states instead the template's `cga:targetHolon` with no type, or types the portal `cga:PortalTemplate`, then the registry holds no triple about the template or the portal respectively. Given two holons that register one context graph that states the first holon's `cga:hasInterior` binding to a third graph, when `remove_layer` is called for the first holon and the context graph, then the first holon no longer binds the third graph and the third graph is kept. Given a traversal from holon A into holon B and a holon C that registers B's context graph, when `remove_layer` is called for B and that graph, then `collect_audit_trail` still reports the traversal, and the graph still states B `prov:wasDerivedFrom` A and no longer states B's `cga:lastProjectionHash`; a traversal from A into B with an `agent_iri` then injects, is not recorded as a no-op, and binds the graph to B as a context again. Given two holons that register one boundary graph that states a `cga:permitsType` triple, a `prov:wasAttributedTo` triple, and the type `prov:Entity` about the first, when `remove_layer` is called for the first, then the graph keeps the `prov:wasAttributedTo` triple about it and no other triple about it. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("HolonicDataset.remove_layer", "holonic/client.py", "holonic/sparql.py (HOLON_BINDS_LAYER_GRAPH)", "holonic/sparql.py (LAYER_GRAPH_REGISTERED_ELSEWHERE)", "holonic/sparql.py (REMOVE_REGISTRY_MIRRORS_DECLARED_ONLY_IN_GRAPHS_TEMPLATE)", "holonic/sparql.py (HOLON_STATED_OUTSIDE_PROV_IN_GRAPH_TEMPLATE)", "holonic/sparql.py (DELETE_HOLON_STATEMENTS_OUTSIDE_PROV_TEMPLATE)");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_lifecycle.py::TestRemoveLayer", "test:src/holonic/test/test_lifecycle.py::TestRegistryMirrorRule", "test:src/holonic/test/test_lifecycle.py::TestRemoveLayerProvenance", "test:src/holonic/test/test_lifecycle.py::TestADeletedLayerGraphLosesOnlyItsOwnRegistryTriples", "test:src/holonic/test/test_fuseki_integration.py::TestFusekiRemoveLayer", "test:src/holonic/test/test_fuseki_integration.py::TestFusekiRemoveLayerProvenance", "test:src/holonic/test/test_register_layer.py::TestRegisterAndRemoveLayerRefuseDatasetGraphs");
					decidedBy = ("decision:D-0.9.0-11", "decision:D-0.9.0-16", "decision:D-0.9.0-17", "decision:D-0.9.0-19");
				}
			}

			requirement <'R9.46'> {
				doc /* The library MUST provide `HolonicDataset.register_layer(holon_iri, graph_iri, role)`, which registers a named graph as a layer of a holon without writing to the graph. `role` MUST be one of `"interior"`, `"boundary"`, `"projection"`, and `"context"`. The method MUST write to the registry the binding `cga:hasInterior`, `cga:hasBoundary`, `cga:hasProjection`, or `cga:hasContext` from the holon to the graph, the graph's `cga:HolonicGraph` typing, and its `cga:graphRole`, as the layer writer for the role does, and MUST return `graph_iri`. The graph MUST hold the same triples after the call as before. The method MUST register a graph that holds no triples or that the store does not hold. A second call with the same arguments MUST leave the registry's binding and typing triples and the graph unchanged. The method MUST raise `ValueError` and write nothing when `role` is not one of the four strings, when either IRI is invalid, or when `graph_iri` is the registry graph or one of the ontology graphs `urn:holonic:ontology:cga` and `urn:holonic:ontology:cga-shapes`. `remove_holon` and `remove_layer` MUST release a graph registered by this method by the rules R9.20 and R9.45 state. When `metadata_updates="eager"`, the metadata of the graph MUST be refreshed. */
				comment acceptance1 /* Given a holon and a graph written with `put_graph`, when `register_layer` is called with each role, then the registry holds the triples the layer writer for that role writes, `get_holon` lists the graph in that role, and the graph holds the same triples. Given a graph the store does not hold, when `register_layer` is called and triples are then appended with `post_graph`, then `compose` returns those triples. Given a registered graph, when `register_layer` is called again with the same arguments, then the registry's binding and typing triples and the graph are unchanged. Given a role other than the four, when `register_layer` is called, then `ValueError` is raised and the dataset is unchanged. Given the registry graph or an ontology graph, when `register_layer` is called with it in any role, then `ValueError` is raised and the dataset is unchanged. Given two holons, when `register_layer` and then `remove_layer` are called for one of them with the registry graph, then the registry still types both holons `cga:Holon`. Given one graph registered on two holons with `register_layer`, when `remove_holon` is called for the first, then the graph keeps its triples and the second holon's membrane validation is unchanged; when the second is removed, then the graph is deleted. Given a context graph that records a traversal into a holon and that another holon registers with `register_layer`, when the first holon is removed, then `collect_audit_trail` still reports the traversal. Given a portal and a graph that states `cga:isTraversable "false"` for it, when the graph is registered as a boundary of the portal's source, then traversal raises `SealedPortalError`. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("HolonicDataset.register_layer", "holonic/client.py");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_register_layer.py::TestRegisterLayer", "test:src/holonic/test/test_register_layer.py::TestRegisterLayerRemoval", "test:src/holonic/test/test_register_layer.py::TestRegisterLayerTraversability", "test:src/holonic/test/test_register_layer.py::TestRegisterAndRemoveLayerRefuseDatasetGraphs", "test:src/holonic/test/test_fuseki_integration.py::TestFusekiRegisterLayer");
					decidedBy = ("decision:D-0.9.0-15", "decision:D-0.9.0-16", "decision:D-0.9.0-17", "decision:D-0.10.0-1");
				}
			}
		}

		package 'In development for 0.10.0' {
			requirement <'R9.47'> {
				doc /* A caller MUST be able to register as a layer an rdflib graph that the store reads in place. `AbstractHolonicStore.reference_graph(graph_iri, graph)` MUST either hold `graph` as the named graph `graph_iri` without copying its triples, or raise `UnsupportedOperationError`, a `HolonicError`, and change nothing. `RdflibBackend` MUST implement it for the dataset the backend creates, and every other shipped store, `FusekiBackend` included, MUST raise. A read of a referenced graph, a query over it, over every named graph, or over their union, a traversal from it, a projection of it, and membrane validation of it MUST return what they return for a copy of the graph. A write to a referenced graph through the store or through `HolonicDataset` MUST raise `ReadOnlyGraphError`, a `HolonicError`, and MUST leave `graph` unchanged. `delete_graph`, and a `remove_holon` or `remove_layer` that deletes the layer graph, MUST drop the reference and leave `graph` unchanged. `remove_holon`, `remove_layer`, `remove_portal`, `remove_portal_template`, `update_portal`, and `rollback_traversal` MUST raise `ReadOnlyGraphError` before their first write when they would delete or change a triple of a graph that `read_only_graphs()` of the store returns. `reference_graph` MUST raise `ValueError` and change nothing when the dataset already holds triples under `graph_iri`, when `graph_iri` references another graph, or when `graph` belongs to the same dataset. One graph MAY be referenced under several IRIs. The registry MUST NOT state that a layer is held by reference. */
				comment acceptance1 /* Given one holarchy whose interior is a copy of a graph and one whose interior references the graph, when the same queries, traversal, projection, and membrane validation run on both, then the results are equal. Given a referenced graph, when each store method that writes, a SPARQL update that would change it, a layer writer, `add_portal`, `project_holon` with `store_as`, or a traversal into it is called, then `ReadOnlyGraphError` is raised and the dataset and the graph are unchanged. Given two holons whose interiors reference one graph under two IRIs, when one holon is removed, then the other's interior and the graph are unchanged. Given a referenced boundary that declares a portal, when `remove_portal`, `update_portal`, or `remove_holon` is called for it, then `ReadOnlyGraphError` is raised and the dataset is unchanged; when `remove_layer` is called for the boundary, then the portal is no longer found and the graph is unchanged. Given a `FusekiBackend`, or an `RdflibBackend` constructed with a dataset, when `reference_graph` is called, then `UnsupportedOperationError` is raised. */
				@SpecItem {
					priority = PriorityKind::MUST;
					implementation = ImplementationKind::verified;
					constrains = ("AbstractHolonicStore", "RdflibBackend", "FusekiBackend", "holonic/client.py");
				}
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_reference_graph.py::TestAReferencedGraphReadsAsACopy", "test:src/holonic/test/test_reference_graph.py::TestReferencing", "test:src/holonic/test/test_reference_graph.py::TestWritesAreRefused", "test:src/holonic/test/test_reference_graph.py::TestRemovalLeavesTheSourceIntact", "test:src/holonic/test/test_reference_graph.py::TestABackendThatCannotReference");
					decidedBy = "decision:D-0.10.0-1";
				}
			}
		}
	}
}
