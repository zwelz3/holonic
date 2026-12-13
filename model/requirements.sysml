package HolonicRequirements {
	private import ModelingMetadata::*;
	private import VerificationCases::*;
	private import WeftProfile::*;

	package <'R1'> 'Four-Graph Model' {
		requirement <'R1.1'> {
			doc /* Each holon MUST have an IRI that threads through four named-graph layers: interior, boundary, projection, and context. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_deprecation_and_dispatch.py::test_add_holon_without_holon_type";
			}
		}

		requirement <'R1.2'> {
			doc /* A holon MAY have multiple named graphs in any one layer role (e.g. `urn:holon:x/interior/radar` and `urn:holon:x/interior/fusion`); operations that read a layer MUST treat the set as a union. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_client_projections.py::TestProjectHolon::test_multiple_interiors_are_merged";
			}
		}

		requirement <'R1.3'> {
			doc /* Layer membership MUST be declared via `cga:hasInterior`, `cga:hasBoundary`, `cga:hasProjection`, `cga:hasContext`. Layer graph IRIs MUST be discoverable by SPARQL from the holon IRI; discovery by IRI suffix convention is forbidden as a correctness mechanism. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_holon.py::TestAllLayers::test_all_four_layers_on_one_holon";
			}
		}

		requirement <'R1.4'> {
			doc /* The library MUST NOT flatten named graphs to a single default graph at any layer in the stack. Every triple belongs to a named graph. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_backend.py::TestNoDefaultGraphFlattening::test_full_lifecycle_writes_nothing_to_the_default_graph";
			}
		}
	}

	package <'R2'> 'Store Protocol' {
		requirement <'R2.1'> {
			doc /* A `HolonicStore` protocol MUST provide quad-aware named-graph CRUD (`graph_exists`, `get_graph`, `put_graph`, `post_graph`, `delete_graph`, `parse_into`, `list_named_graphs`) and SPARQL dispatch (`query`, `construct`, `ask`, `update`). */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_backend.py::TestProtocolConformance::test_rdflib_backend_implements_protocol";
			}
		}

		requirement <'R2.2'> {
			doc /* An in-memory backend (`RdflibBackend`) MUST be shipped so the library is usable with no running server. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_backend.py::TestRdflibBackend";
			}
		}

		requirement <'R2.3'> {
			doc /* An HTTP backend (`FusekiBackend`) MUST be shipped for Apache Jena Fuseki via SPARQL 1.1 and the W3C Graph Store Protocol. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_fuseki_integration.py::TestFusekiRoundTrip";
			}
		}

		requirement <'R2.4'> {
			doc /* `FusekiBackend` MUST accept `extra_headers` at construction so external orchestrators can pass bearer tokens, mTLS hints, or tenant identifiers through to Fuseki. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_methods.py::TestFusekiBackendExtraHeaders::test_fuseki_client_stores_extra_headers";
			}
		}

		requirement <'R2.5'> {
			doc /* The protocol MUST remain synchronous. Async consumers wrap calls in their own thread-pool bridge; an async variant, if added, MUST be a separate protocol and not replace the sync one. */
			@VerificationMethod { kind = VerificationMethodKind::inspect; }
		}

		requirement <'R2.6'> {
			doc /* Backend method return types MUST use `rdflib.Graph` for CONSTRUCT and graph-fetch operations to preserve rdflib's serialization, iteration, and SPARQL evaluation surface. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_client_projections.py::TestRawSparqlPassthrough::test_construct_returns_graph";
			}
		}
	}

	package <'R3'> 'CGA Ontology and Membrane Validation' {
		requirement <'R3.1'> {
			doc /* The package MUST ship the Context-Graph Architecture (CGA) ontology (`cga.ttl`) and SHACL shapes (`cga-shapes.ttl`) as package data. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_ontology.py::TestOntologyFilesExist";
			}
		}

		requirement <'R3.2'> {
			doc /* The ontology MUST define `cga:Holon` and its functional subclasses (`cga:DataHolon`, `cga:AlignmentHolon`, `cga:AgentHolon`, `cga:GovernanceHolon`, `cga:AggregateHolon`, `cga:IndexHolon`), `cga:Portal` and its subclasses (`cga:TransformPortal`, `cga:IconPortal`, `cga:SealedPortal`), `cga:LayerGraph`, and `cga:LayerRole`. Portal subtype semantics MUST be enforced by SHACL shapes in `cga-shapes.ttl`: `cga:TransformPortal` requires exactly one `cga:constructQuery`; `cga:IconPortal` and `cga:SealedPortal` must not carry `cga:constructQuery` (carrying one is semantically incoherent because an IconPortal is purely referential and a SealedPortal blocks traversal). */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_ontology.py::TestOntologyAutoLoaded";
				decidedBy = "decision:D-0.4.2-4";
			}
		}

		requirement <'R3.3'> {
			doc /* The ontology MUST use RDFS plus minimal OWL (class hierarchy, domain/range). The library MUST NOT depend on an OWL reasoner for correctness of any method. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
		}

		requirement <'R3.4'> {
			doc /* `validate_membrane(holon_iri)` MUST run pyshacl against the union of the holon's interior graphs using the union of its boundary graphs and MUST return a `MembraneResult` with one of `Intact` / `Weakened` / `Compromised`. pyshacl MUST run with SHACL Advanced Features, so that a shape whose focus nodes a SPARQL-based target selects (`sh:target` with an `sh:SPARQLTarget`, or with an instance of an `sh:SPARQLTargetType`) is applied. Membrane validation MUST NOT run SHACL rules: the `sh:rule` triples of the boundary MUST be left out of the shapes graph pyshacl receives, a warning that gives their number and names the shapes that declare them MUST be logged when the boundary declares one, and the interior MUST NOT be written. `dry_run()` MUST apply the same rule. */
			comment /* Provisional (C6): the requirements, which 0.9.0 added, that pyshacl run with SHACL Advanced Features; that membrane validation leave out the boundary's `sh:rule` triples with no option to run them, log a warning that gives their number and names the shapes that declare them, and not write the interior; and that `dry_run()` apply the same rule. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:137";
				validatedBy = ("test:src/holonic/test/test_membrane.py::TestMembraneValidation::test_compromised_membrane", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_violation_of_the_shape_compromises_the_membrane", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_dry_run_applies_the_shape_to_the_projection", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_rules_do_not_run", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_run_shacl_leaves_the_shapes_graph_its_rules");
				decidedBy = "decision:D-0.9.0-14";
			}
		}

		requirement <'R3.5'> {
			doc /* Membrane health MUST be recordable in the context graph as `cga:membraneHealth` on a `prov:Activity`. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_audit.py::TestCollectAuditTrail::test_validation_recorded_in_trail";
			}
		}

		requirement <'R3.6'> {
			doc /* Membrane validation MUST fail closed on SHACL result severity. A result whose `sh:resultSeverity` is `sh:Violation`, or is absent, or is any term other than `sh:Warning` and `sh:Info`, MUST be counted as a violation; `sh:Warning` results MUST lower health to `Weakened`; `sh:Info` results MUST be reported in `MembraneResult.infos` and MUST NOT lower health. `MembraneResult.conforms` MUST be false exactly when the SHACL report holds a result above `sh:Info`. `validate_membrane()` and `dry_run()` MUST apply the same rule. */
			comment /* Provisional (C6): the whole requirement, which 0.9.0 added. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:137";
				validatedBy = ("test:src/holonic/test/test_membrane.py::TestSeverityFailsClosed", "test:src/holonic/test/test_membrane.py::TestConformsAgreesAcrossCallers");
				decidedBy = ("decision:D-0.9.0-1", "decision:D-0.9.0-20");
			}
		}

		requirement <'R3.7'> {
			doc /* Membrane validation MUST report each typed interior node that no boundary shape targets as an `UntargetedNode` in `MembraneResult.untargeted`. A node is targeted when it is a focus node that pyshacl with SHACL Advanced Features selects for some boundary shape: through SHACL Core targets (`sh:targetClass` with `rdfs:subClassOf*` in the data graph, implicit class targets, `sh:targetNode`, `sh:targetSubjectsOf`, `sh:targetObjectsOf`) or through SPARQL-based targets, whose `sh:select` query is evaluated over the interior. A shape with `sh:deactivated true` targets no node, and its targets MUST NOT be evaluated. When the targets of a shape cannot be evaluated, membrane validation MUST raise `ShapeTargetError` naming the shape, and MUST NOT treat the shape as targeting no node. The targets cannot be evaluated when an `sh:target` value has no type, or no type that names a SPARQL target type (an `sh:JSTargetType` instance included); when it is an `sh:JSTarget`, since SHACL-JS is not enabled; or when an `sh:select` does not parse, fails to evaluate, does not project `?this` whether or not it returns a row, or calls a SHACL function that the boundary declares (a subject typed `sh:Function`, `sh:SPARQLFunction`, or `sh:JSFunction`). A call is a function call anywhere in the parsed query, inside `EXISTS` and `NOT EXISTS` patterns included, not a mention of the function's IRI in another position. A class named by `cga:permitsType` in the holon's boundary, and its subclasses, MUST be exempt. The severity MUST be the holon's `cga:untargetedTypeSeverity` when declared, resolved as R3.6 resolves SHACL severities; otherwise Info for `validate_membrane()` and `dry_run()`, and Violation for the nodes `traverse(fail_on_breach=True)` injects. When the holon's boundary graphs state two or more distinct values of `cga:untargetedTypeSeverity` for the holon, membrane validation MUST raise `ValueError` and MUST NOT choose one of the values. */
			comment /* Provisional (C6): the whole requirement, which 0.9.0 added, including the conditions under which `ShapeTargetError` is raised and the ontology terms `cga:permitsType` and `cga:untargetedTypeSeverity`. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:137";
				validatedBy = ("test:src/holonic/test/test_membrane.py::TestUntargetedTypes", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_node_the_target_does_not_select_is_untargeted", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_that_fails_to_evaluate_raises", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_without_this_raises_when_it_selects_no_row", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_that_calls_a_declared_shacl_function_raises", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_type_that_calls_a_declared_shacl_function_raises", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_that_names_a_declared_function_as_a_predicate_is_allowed", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_call_inside_an_exists_pattern_raises", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_call_in_any_target_of_a_shape_raises", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_every_target_query_of_a_shape_is_checked_in_order", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_target_focus_nodes_binds_no_prefix_in_the_data_graph", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_may_use_a_prefix_the_data_graph_binds", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_target_of_no_evaluable_kind_raises", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_a_deactivated_shape_selects_nothing_and_is_not_evaluated", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_fail_on_breach_rejects_a_node_only_a_deactivated_shape_selects", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_permitting_the_selected_type_leaves_other_types_untargeted", "test:src/holonic/test/test_membrane.py::TestSparqlTargets::test_permitting_every_untargeted_type_restores_the_outcome_of_a_deactivated_shape", "test:src/holonic/test/test_ontology.py::TestShapesAsBoundary::test_the_shipped_shapes_validate_an_interior_without_raising");
				decidedBy = ("decision:D-0.9.0-2", "decision:D-0.9.0-14", "decision:D-0.9.0-20");
			}
		}

		requirement <'R3.8'> {
			doc /* `MembraneResult.focus_node_counts` MUST give each boundary node shape that is named by an IRI and has a target, under the shape's IRI, the number of focus nodes its targets select in the validated data, as R3.7 determines them, and `0` when they select none. A shape has a target when it has a value of `sh:targetClass`, `sh:targetNode`, `sh:targetSubjectsOf`, `sh:targetObjectsOf`, or `sh:target`, or when it is also an `rdfs:Class` or an `owl:Class` and so an implicit class target. A shape with `sh:deactivated true`, a property shape, a shape that is a blank node, and a shape without a target MUST NOT have an entry. `validate_membrane()` and `dry_run()` MUST fill it, `dry_run()` over the interior merged with the projection. */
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
			comment /* Provisional (C6): the refusal of the registry graph by `add_portal` and `add_portal_template`, which 0.9.0 added. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:137";
				validatedBy = ("test:src/holonic/test/test_console_methods.py::TestGetPortal::test_returns_construct_query", "test:src/holonic/test/test_portal.py::TestDeclarationWrittenToTheRegistryGraph::test_the_registry_as_graph_iri_is_refused", "test:src/holonic/test/test_portal.py::TestDeclarationWrittenToTheRegistryGraph::test_the_registry_as_the_default_graph_is_refused");
				decidedBy = ("decision:D-0.9.0-12", "decision:D-0.9.0-13");
			}
		}

		requirement <'R4.2'> {
			doc /* Portal discovery MUST be SPARQL-driven (`find_portals_from`, `find_portals_to`, `find_portal`, `find_path`). Python-side iteration over cached portal objects is forbidden. `find_portals_from`, `iter_portals_from`, `find_portals_to`, and `iter_portals_to` MUST return one `PortalInfo` per portal and endpoint, ordered by portal IRI with every blank-node portal after every IRI portal, and MUST apply `limit` and `offset` to those portals rather than to query rows. Every method that returns a `PortalInfo` MUST report as `portal_type` the smallest type IRI, other than `cga:Portal`, for which the registry graph or the ontology graph `urn:holonic:ontology:cga` states an `rdfs:subClassOf` chain to `cga:Portal` within that one graph; else the smallest type IRI other than `cga:Portal`; and None when `cga:Portal` is the only type. Where a portal has several values, it MUST report as `label` the smallest value, and every such method other than `find_path`, which reports no `construct_query`, MUST report as `construct_query` the smallest value. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = ("test:src/holonic/test/test_portal.py::TestPortalDiscovery::test_find_portals_from", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_portals_from_a_holon_page_by_portal", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_portals_to_a_holon_page_by_portal", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_discovery_orders_portals_by_iri", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_folded_portals_are_sorted_whatever_the_row_order", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_folded_fields_do_not_depend_on_the_row_order", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_a_portal_typed_portal_and_sealed_reports_sealed", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_a_portal_typed_only_portal_has_no_portal_type", "test:src/holonic/test/test_portal.py::TestPortalTypeOfDiscoveredPortals", "test:src/holonic/test/test_portal.py::TestDiscoveryOrderDoesNotFollowInsertion", "test:src/holonic/test/test_portal.py::TestBlankNodePortalsFollowIris", "test:src/holonic/test/test_portal.py::TestATemplateTakesNoPlaceInAPage", "test:src/holonic/test/test_portal.py::test_a_blank_node_type_is_not_reported", "test:src/holonic/test/test_portal.py::test_pages_follow_the_order_of_one_portals_targets", "test:src/holonic/test/test_declaring_graph.py::TestPortalTypeAxioms");
				decidedBy = ("decision:D-0.9.0-3", "decision:D-0.9.0-10", "decision:D-0.9.0-17");
			}
		}

		requirement <'R4.3'> {
			doc /* `traverse_portal(portal_iri)` MUST execute the portal's CONSTRUCT query against the quad store and MAY inject the result into a target named graph. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_portal.py::TestPortalTraversal::test_traverse_portal_injects_into_target";
			}
		}

		requirement <'R4.4'> {
			doc /* `traverse(source, target, validate=True)` MUST compose discovery, traversal, membrane validation, and provenance recording as one governed operation. Validation failure MUST NOT inject data into the target interior. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = ("test:src/holonic/test/test_verified_gaps.py::TestFailClosedTraversal::test_fail_on_breach_leaves_interior_byte_identical", "test:src/holonic/test/test_verified_gaps.py::TestTraversalArgumentsAreCheckedBeforeAnyWrite");
			}
		}

		requirement <'R4.5'> {
			doc /* Multi-hop path finding (`find_path`) MUST discover a portal route from source to target. The route MUST NOT cross a portal typed `cga:SealedPortal` or a subclass of it, or a portal declaring a `cga:isTraversable` value other than the `xsd:boolean` `true` (R9.24), unless the caller passes `include_blocked=True`. A subclass MUST be recognized when the registry graph or the ontology graph `urn:holonic:ontology:cga` states its `rdfs:subClassOf` chain to `cga:SealedPortal` within that one graph, without an inference regime on the store (D-0.9.0-7, D-0.9.0-17). Each `PortalInfo` that `find_path`, `find_portal`, `find_portals_from`, and `find_portals_to` return MUST carry `is_traversable`, false exactly when `traverse_portal` raises `SealedPortalError` for that portal or rejects its IRI, or when the portal is a blank node. The current implementation fetches the portal adjacency list via `Q.ALL_PORTALS`, removes the portals that are not traversable unless the caller passes `include_blocked=True`, and runs Python BFS. It reads the blocked portals with `Q.BLOCKED_AMONG_TEMPLATE`, which lists the portals, when the portals it read, restricted to those serving `capability` when one is given, include at most ten a query can name, and with `Q.BLOCKED_PORTALS` otherwise (D-0.9.0-9). Whether to replace the Python BFS with a SPARQL property-path query or to cache the adjacency list across calls is investigated in holonic#127. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:127";
				validatedBy = ("test:src/holonic/test/test_portal.py::TestPathFinding::test_multi_hop_path", "test:src/holonic/test/test_portal.py::TestPortalTraversability", "test:src/holonic/test/test_portal.py::TestPortalInfoTraversability", "test:src/holonic/test/test_portal.py::TestPortalSubclassTraversability", "test:src/holonic/test/test_portal.py::TestPortalQueriesAgreeWithRegistryShapes", "test:src/holonic/test/test_portal.py::TestSealedSubclassBesideAnOpenPortal", "test:src/holonic/test/test_portal.py::TestTraversabilityOfAPage", "test:src/holonic/test/test_portal.py::TestTraversalFailsClosedOnAValueOtherThanTrue", "test:src/holonic/test/test_portal.py::TestTraversabilityWithTextualBindings", "test:src/holonic/test/test_portal.py::TestIriThatSparqlCannotName", "test:src/holonic/test/test_portal.py::TestBlockedPortalQueries", "test:src/holonic/test/test_portal.py::TestBlankNodePortal", "test:src/holonic/test/test_portal.py::TestIriSpelledAsABlankNode", "test:src/holonic/test/test_fuseki_integration.py::TestFusekiPortalTraversability::test_a_blank_node_portal_is_not_traversable", "test:src/holonic/test/test_declaring_graph.py::TestSealingBySubclassAxioms");
				decidedBy = ("decision:D-0.9.0-3", "decision:D-0.9.0-7", "decision:D-0.9.0-9", "decision:D-0.9.0-13", "decision:D-0.9.0-17");
			}
		}

		requirement <'R4.6'> {
			doc /* The ontology MUST declare `cga:servesCapability`, an object property with domain `cga:TraversalSpecification` (R4.7) and range `cga:Capability`, linking a portal or portal template to each capability whose input it carries. `cga-shapes.ttl` MUST report a Violation when a value of `cga:servesCapability` is not an IRI, and a Warning when the value is not typed `cga:Capability` in the validated graph. `add_portal` and `add_portal_template` MUST accept `capabilities`, an iterable of IRIs, and write each as a `cga:servesCapability` value. Both MUST raise `ValueError` and write nothing when a capability, or a `cga:servesCapability` value stated in `extra_ttl`, is a literal or a blank node. `add_portal` MUST raise `ValueError` and write nothing when a graph already declares the portal IRI, or `extra_ttl` states it, with a `cga:sourceHolon` or `cga:targetHolon` other than the ones passed. `add_portal` and `add_portal_template` MUST raise `ValueError` and write nothing when `extra_ttl` states, for a subject other than the portal or template IRI, more than one `cga:sourceHolon` or `cga:targetHolon`, one that is not an IRI, or one other than a graph already declares for that subject. A portal IRI that either method writes therefore names one source and target. `find_path`, `find_portals_from`, and `iter_portals_from` MUST accept a `capability` IRI and then use only portals that declare `cga:servesCapability` with that value. A portal declares the value when the triple is in a graph that also states the portal's `cga:sourceHolon` and `cga:targetHolon`, and declares it only between that source and target. Because `add_portal` and `add_portal_template` refuse a second pair, this per-declaration rule decides only for declarations that neither method wrote. `PortalInfo.capabilities` MUST list the IRI values a portal declares, by that rule, between the source and target the `PortalInfo` names. `find_portal_templates` MUST accept a `capability` IRI and then return only templates that declare the value. A portal template declares the value when the triple is in a graph that also types the template `cga:PortalTemplate` and states its `cga:sourceHolon`. */
			comment /* Provisional (C6): the whole requirement, which 0.9.0 added, including the ontology term `cga:servesCapability`, `cga:ServesCapabilityShape`, the checks of `extra_ttl`, one source and target per portal IRI, and matching a capability per declaration. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				trackedBy = "issue:137";
				validatedBy = ("test:src/holonic/test/test_portal.py::TestCapabilityPortals", "test:src/holonic/test/test_portal.py::TestOnePortalIriOnePair", "test:src/holonic/test/test_portal.py::TestCapabilitiesComeFromTheDeclaringGraph", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_capability_stated_outside_the_declaring_graph_is_ignored", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_capability_stated_later_matches_only_in_a_declaring_graph", "test:src/holonic/test/test_ontology.py::TestServesCapabilityShape");
				decidedBy = ("decision:D-0.9.0-4", "decision:D-0.9.0-5", "decision:D-0.9.0-10", "decision:D-0.9.0-17");
			}
		}

		requirement <'R4.7'> {
			doc /* The ontology MUST declare `cga:TraversalSpecification`, a subclass of `prov:Plan`, as the superclass of `cga:Portal` (target bound at declaration) and of `cga:PortalTemplate` (target bound per traversal), and MUST give `cga:sourceHolon`, `cga:sourceLayer`, `cga:servesCapability`, and `cga:isTraversable` the domain `cga:TraversalSpecification`. `cga:PortalTemplate` MUST NOT be a subclass of `cga:Portal`, and the ontology MUST declare `cga:Portal owl:disjointWith cga:PortalTemplate`. `add_portal_template` MUST write to the boundary graph of the holon the caller names a `cga:PortalTemplate` whose `cga:sourceHolon` is the `source_iri` argument and whose `cga:constructQuery` is the `construct_query` argument, MUST write no `cga:targetHolon` for it other than one stated in `extra_ttl`, MUST NOT register that graph as a layer of that holon, and MUST write `<holon> cga:offersTemplate <template>` to the registry. `add_portal_template` does not check the triples `extra_ttl` states about the template other than its `cga:servesCapability` values (R4.6) and its `cga:isTraversable` values (R9.24), so a second `cga:constructQuery` or `cga:sourceHolon`, or a `cga:targetHolon`, stated there is written with the template. The ontology MUST declare `cga:offersTemplate` as an object property with domain `cga:Holon` and range `cga:PortalTemplate`, and `cga-shapes.ttl` MUST report a Violation for a value of it that is not an IRI typed `cga:PortalTemplate`. `remove_portal_template` MUST delete the `cga:offersTemplate` triples naming the template. `add_portal_template` MUST raise `ValueError` and write nothing when any graph already types the template IRI `cga:PortalTemplate`, or states it with `cga:sourceHolon` and `cga:targetHolon`. `add_portal` MUST raise `ValueError` and write nothing when any graph types the portal IRI `cga:PortalTemplate`. `traverse_template(template, target)` MUST run the template's CONSTRUCT against its source holon, scoped as `traverse_portal` scopes a portal's, inject the result into the target, validate and fail closed as `traverse` does, and write nothing to the source holon's graphs. `traverse_template` MUST raise `SealedPortalError` for a template that a graph declaring it (R4.8) types `cga:SealedPortal` or marks with a `cga:isTraversable` value other than the `xsd:boolean` `true` (R9.24), as `traverse_portal` does for a portal, with a message that names a portal template and does not advise reclassifying it as `cga:TransformPortal`, and MUST raise `ValueError` for a template that a graph declaring it types `cga:IconPortal`. In each case it MUST inject and record nothing. `find_path`, `find_portal`, `find_portals_from`, and `find_portals_to` MUST NOT return a template, and the portal count of `holarchy_summary` and the portal walks of `resolve` MUST NOT include one. `traverse_portal` MUST raise `ValueError` for a resource that any graph types `cga:PortalTemplate`, and `remove_portal` MUST return `False` and remove nothing for it. `remove_portal_template` MUST return `False` and remove nothing for a resource that no graph types `cga:PortalTemplate`. `cga-shapes.ttl` MUST report a Violation for a template that carries a `cga:targetHolon`, does not carry exactly one `cga:constructQuery`, does not carry exactly one `cga:sourceHolon` IRI, names a source that is not typed `cga:Holon`, is typed `cga:Portal`, `cga:TransformPortal`, `cga:IconPortal`, or `cga:SealedPortal`, or is typed a class whose `rdfs:subClassOf` chain to `cga:SealedPortal` or `cga:IconPortal` the validated graph states. `cga:PortalTemplateShape` MUST NOT report a template typed a class whose `rdfs:subClassOf` chain the validated graph states to `cga:Portal` or `cga:TransformPortal` and not to `cga:SealedPortal` or `cga:IconPortal`. `cga-shapes.ttl` MUST report a Violation for a template whose `cga:sourceLayer` is not an IRI, is not one of `cga:ProjectionRole`, `cga:InteriorRole`, and `cga:DatasetRole`, or has more than one value. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = ("test:src/holonic/test/test_portal.py::TestPortalTemplates", "test:src/holonic/test/test_ontology.py::TestPortalTemplateShape", "test:src/holonic/test/test_ontology.py::TestTraversalSpecificationVocabulary");
				decidedBy = ("decision:D-0.9.0-5", "decision:D-0.9.0-8", "decision:D-0.9.0-12", "decision:D-0.9.0-13", "decision:D-0.9.0-17");
			}
		}

		requirement <'R4.8'> {
			doc /* The library MUST read the statements about a portal or a portal template, namely its `rdf:type` values, `cga:sourceHolon`, `cga:targetHolon`, `cga:sourceLayer`, `cga:constructQuery`, `rdfs:label`, `cga:servesCapability`, and `cga:isTraversable`, only from the graphs that declare it, when it discovers, counts, lists, walks, checks, or traverses the portal or template. The graphs that declare a portal or template are the registry graph and each graph that the registry binds with `cga:hasBoundary` to one of its owners. The owners of a template are the holons that the registry states offer it with `cga:offersTemplate`. The owners of a portal, and of a template that no holon offers, are the holons that the registry states as its `cga:sourceHolon`, or, when the registry states no `cga:sourceHolon` for it, each holon that a graph the registry binds to that holon with `cga:hasBoundary` states as its `cga:sourceHolon`. A graph that the registry binds to a holon with `cga:hasInterior`, `cga:hasProjection`, or `cga:hasContext` MUST NOT declare a portal or template, whatever other binding it has. The library MUST read the statements of all declaring graphs together: a portal or template is blocked when one of them types it `cga:SealedPortal` or a subclass of it or states for it a `cga:isTraversable` value other than the `xsd:boolean` `true`, and is an icon portal when one of them types it `cga:IconPortal` or a subclass of it. Discovery MUST NOT return, and traversal MUST NOT run, a portal or template that no graph declares. `traverse_portal`, `traverse`, `dry_run`, and `traverse_template` MUST raise `ValueError` and run no query when the declaring graphs state more than one `cga:sourceHolon`, more than one IRI value of `cga:sourceLayer`, or, in two of them, different sets of `cga:constructQuery` values. A type MUST count as a subclass of `cga:Portal`, `cga:SealedPortal`, or `cga:IconPortal` only through an `rdfs:subClassOf` chain that the registry graph or the ontology graph `urn:holonic:ontology:cga` states within that one graph. `update_portal` MUST write each new value to the registry and to every graph that states the portal's `cga:sourceHolon` and `cga:targetHolon` and that the registry does not bind to a holon with `cga:hasInterior`, `cga:hasProjection`, or `cga:hasContext`. The reads of the `cga:PortalTemplate` type by which `traverse_portal`, `remove_portal`, `add_portal`, `add_portal_template`, and discovery tell a template from a portal (R4.7), and the layer bindings that scope a traversal (holonic#116), are not governed by this requirement. */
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
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = ("test:src/holonic/test/test_audit.py::TestCollectAuditTrail::test_traverse_then_collect", "test:src/holonic/test/test_verified_gaps.py::TestTraversalArgumentsAreCheckedBeforeAnyWrite::test_a_retry_with_a_valid_agent_delivers_and_records");
			}
		}

		requirement <'R5.2'> {
			doc /* Graph-to-graph derivation produced by a traversal (target interior derived from source interior) MUST use `prov:wasDerivedFrom` and MUST be distinct from `cga:derivedFrom`. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_portal.py::TestTraversalDerivationProvenance::test_traversal_does_not_assert_structural_dependency";
			}
		}

		requirement <'R5.3'> {
			doc /* `cga:derivedFrom` MUST be reserved for persistent holon-to-holon structural dependency independent of any activity. The two properties coexist; neither replaces the other. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = ("test:src/holonic/test/test_ontology.py::TestDerivationVocabulary::test_cga_derived_from_is_declared_holon_to_holon", "test:src/holonic/test/test_ontology.py::TestDerivationVocabulary::test_cga_derived_from_is_not_conflated_with_prov");
			}
		}

		requirement <'R5.4'> {
			doc /* `HolonSplit` and `HolonMerge` MUST be modeled as `prov:Activity` subclasses with `prov:used` (source holon) and `prov:generated` (resulting holons). */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_ontology.py::TestSplitMergeActivities::test_instance_carries_used_and_generated";
			}
		}

		requirement <'R5.5'> {
			doc /* A traversal activity, by portal or by template, MUST record `prov:used` the specification it followed (the portal or template IRI) as well as the source holon, and MUST record `prov:qualifiedAssociation` to a `prov:Association` whose `prov:agent` is the activity's agent and whose `prov:hadPlan` is the specification. `rollback_traversal` MUST locate the specification through the activity's `prov:used` value that declares `cga:sourceHolon`. An activity names a specification when it has a `prov:qualifiedAssociation` with a `prov:hadPlan`, or a `prov:used` value other than the source holon its target `prov:wasDerivedFrom`. For an activity that names no specification (recorded before 0.9.0) `rollback_traversal` MUST fall back to the direct portal from the source holon to the target, and MUST raise `ValueError` and remove nothing when the portal `find_portal` returns is a blank node. For an activity that names a specification no graph declares with `cga:sourceHolon`, `rollback_traversal` MUST raise `ValueError` naming the activity and the specification, and MUST remove nothing. `collect_audit_trail`, `get_activity`, and `last_traversal` MUST report the source holon as a traversal's source, not the specification. */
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
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_deprecation_and_dispatch.py::test_holon_summary_to_dict";
			}
		}

		requirement <'R6.2'> {
			doc /* `NeighborhoodGraph.to_graphology()` MUST return a dict matching graphology's JSON shape so sigma.js can consume it without further transformation. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_model.py::TestNeighborhoodGraphologyShape::test_empty_graph";
			}
		}

		requirement <'R6.3'> {
			doc /* `HolonicDataset.list_holons_summary()` MUST return lightweight summaries via a single SPARQL query with no per-holon fan-out. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_methods.py::TestListHolonsSummary::test_returns_summaries";
			}
		}

		requirement <'R6.4'> {
			doc /* `HolonicDataset.get_holon_detail(iri)` MUST return full layer IRIs plus interior triple count. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_methods.py::TestGetHolonDetail::test_returns_layer_iris";
			}
		}

		requirement <'R6.5'> {
			doc /* `HolonicDataset.holon_interior_classes(iri)` MUST return `(class_iri, count)` pairs computed by SPARQL, not by Python iteration over triples. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_methods.py::TestHolonInteriorClasses::test_counts_distinct_subjects_per_class";
			}
		}

		requirement <'R6.6'> {
			doc /* `HolonicDataset.holon_neighborhood(iri, depth=1)` MUST return a BFS subgraph bounded by portal topology, with `depth` clamped to a reasonable maximum to bound runaway traversals. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_methods.py::TestHolonNeighborhood::test_depth_one_includes_portal_neighbors";
			}
		}

		requirement <'R6.7'> {
			doc /* `HolonicDataset.portal_traversal_history(iri, limit=50)` MUST return recent `prov:Activity` records scoped to the portal, with `limit` clamped to 10,000. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_console_methods.py::TestPortalTraversalHistory::test_records_appear";
			}
		}
	}

	package <'R7'> 'Projections' {
		requirement <'R7.1'> {
			doc /* Projection operations MUST support two modes: CONSTRUCT (result stays as RDF, storable in the holarchy) and Pythonic (result exits RDF into LPG-shaped dicts for visualization consumers). */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_projections.py::TestProjectToLPG::test_basic_projection";
			}
		}

		requirement <'R7.2'> {
			doc /* `project_to_lpg(graph, ...)` MUST support four independent boolean flags controlling the core simplifications: `collapse_types`, `collapse_literals`, `resolve_blanks`, and `resolve_lists`. Each flag governs a distinct transformation (types→node annotations, literals→node attributes, blank nodes inlined as nested attributes, RDF lists resolved to Python lists) and each MUST be toggleable independently of the others. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_projections.py::TestProjectToLPG::test_type_collapse";
			}
		}

		requirement <'R7.3'> {
			doc /* `ProjectionPipeline` MUST compose named steps as a sequence of CONSTRUCT queries and Python transforms, with `.apply_to_lpg()` and `.apply_to_graph()` terminal methods. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_projections.py::TestProjectionPipeline::test_chained_steps";
			}
		}

		requirement <'R7.4'> {
			doc /* `project_holon(iri, store_as=...)` MUST merge all interior graphs, apply the pipeline, and optionally write the result back to a named graph. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_client_projections.py::TestProjectHolon::test_store_as_writes_named_graph_and_registers_layer";
			}
		}

		requirement <'R7.5'> {
			doc /* `project_holarchy()` MUST project the topology (holons as nodes, portals and `cga:memberOf` as edges) into an LPG. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
			@TraceLinks {
				validatedBy = "test:src/holonic/test/test_client_projections.py::TestProjectHolarchy::test_holarchy_member_of_edges_present";
			}
		}
	}

	package <'R8'> 'Testing and Distribution' {
		requirement <'R8.1'> {
			doc /* The default pytest suite MUST pass against `RdflibBackend` with no external services. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
		}

		requirement <'R8.2'> {
			doc /* Fuseki integration tests, if any, MUST be marked with `@pytest.mark.fuseki` and skipped when Fuseki is unavailable. */
			@VerificationMethod { kind = VerificationMethodKind::inspect; }
		}

		requirement <'R8.3'> {
			doc /* Test fixtures MUST use Turtle loaded via `backend.parse_into()` rather than programmatic rdflib graph construction. */
			@VerificationMethod { kind = VerificationMethodKind::inspect; }
		}

		requirement <'R8.4'> {
			doc /* The package MUST publish to PyPI under `holonic` and be installable with `pip install holonic`. */
			@VerificationMethod { kind = VerificationMethodKind::demo; }
		}

		requirement <'R8.5'> {
			doc /* Optional extras (`dev`, `docs`, `entailment`, `fuseki`, `lint`, `notebooks`, `test`, `viz`) MUST keep the base install under five seconds on a typical network. */
			@VerificationMethod { kind = VerificationMethodKind::test; }
		}
	}

	package <'R9'> 'Next Evolution' {
		package 'Shipped in 0.3.3' {
			requirement <'R9.1'> {
				doc /* The registry SHOULD carry graph-level operational metadata per layer graph: triple count, last-modified timestamp, and materialized class inventory. `HolonicDataset.refresh_metadata()`, `refresh_all_metadata()`, and `get_graph_metadata()` provide the read/write surface. Shipped with `metadata_updates="eager"|"off"` policy. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_metadata.py::test_eager_mode_refreshes_on_add_interior";
					decidedBy = "decision:D-0.3.3-1";
				}
			}

			requirement <'R9.2'> {
				doc /* The CGA ontology MUST declare graph-level metadata vocabulary (`cga:ClassInstanceCount` class; `cga:tripleCount`, `cga:lastModified`, `cga:refreshedAt`, `cga:inGraph`, `cga:class`, `cga:count`, `cga:holonLastModified` properties). */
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
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_typed_graphs.py::test_add_interior_types_graph";
					decidedBy = ("decision:D-0.3.3-1", "decision:D-0.3.3-7", "decision:D-0.3.4-1");
				}
			}

			requirement <'R9.4'> {
				doc /* The library MUST add a `resolve(predicate, from_holon, max_depth, order, limit)` method implementing decreasing-priority scope resolution across the holarchy. `HolonicDataset.resolve()` in `holonic.scope`. Two predicate classes shipped: `HasClassInInterior` (uses 0.3.3 class inventory) and `CustomSPARQL` (escape hatch). Three ordering modes: `"network"` (default, outbound+inbound portals), `"reverse-network"`, `"containment"`. Strict BFS topology. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_scope.py::test_resolve_walks_outbound_portals";
				}
			}

			requirement <'R9.5'> {
				doc /* The library MUST ship a migration CLI to backfill graph-type declarations for pre-0.3.4 deployments. `holonic-migrate-registry` entry point, idempotent, dry-run by default. */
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
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_plugins.py::test_register_pipeline_validates_transform_names";
				}
			}

			requirement <'R9.7'> {
				doc /* The library MUST ship `HolonicDataset.register_pipeline()`, `attach_pipeline()`, `list_pipelines()`, `get_pipeline()`, and `run_projection()`. Running a pipeline emits a `prov:Activity` in the target holon's context graph with loose version tracking (`cga:transformVersion`) and host metadata (`cga:runHost`, `cga:runPlatform`, `cga:runPythonVersion`, `cga:runHolonicVersion`). Running with `store_as` refreshes metadata on the output graph per D-0.3.3-5. */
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
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_deprecation_and_dispatch.py::test_metadata_refresher_dispatches_to_native";
				}
			}

			requirement <'R9.9'> {
				doc /* The library MUST preserve `GraphBackend` as a deprecated alias through the 0.4.x series and provide a migration guide (`docs/MIGRATION.md`). Deprecation warnings are suppressible via `HOLONIC_SILENCE_DEPRECATION=1`. Superseded by R9.18 in 0.5.0: the alias was removed as planned. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_deprecation_and_dispatch.py::test_graphbackend_removed_from_holonic";
				}
			}

			requirement <'R9.10'> {
				doc /* The `HolonicDataset` constructor parameter previously named `registry_graph` MUST be renamed to `registry_iri` for consistency with internal usage. The old name was a deprecated alias through 0.4.x and was removed in 0.5.0 per R9.18. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_deprecation_and_dispatch.py::test_registry_graph_kwarg_removed";
				}
			}
		}

		package 'Remaining (gated on evidence)' {
			requirement <'R9.11'> {
				doc /* The library SHOULD ship a `holonic.generators` module formalizing the existing `examples/` holarchy generators (company, research lab, random). */
			}

			requirement <'R9.12'> {
				doc /* The library SHOULD offer a `metadata_updates="lazy"` mode (dirty tracking with `flush_metadata()`) if evidence emerges that eager and off modes leave a practical gap. */
			}

			requirement <'R9.13'> {
				doc /* The registry SHOULD optionally aggregate per-holon membrane health for fast dashboards and scope-resolution health predicates. Semantics and invalidation rules to be decided before implementation. */
			}

			requirement <'R9.14'> {
				doc /* The scope resolver SHOULD gain additional predicate classes (`HasPortalProducing`, `HasShapeFor`, `LabelMatches`) if evidence emerges that `CustomSPARQL` is being used as a workaround for missing first-class predicates. */
			}

			requirement <'R9.15'> {
				doc /* The library SHOULD ship a migration pass that synthesizes minimal `cga:ProjectionPipelineSpec` resources for projection graphs registered before 0.3.5, so historical projections get consistent provenance. */
			}

			requirement <'R9.16'> {
				doc /* Pipeline steps SHOULD support per-step arguments (e.g. `filter_by_class(class_iri)`) via a `cga:stepArguments` JSON literal or structured argument record. */
			}

			requirement <'R9.17'> {
				doc /* The optional protocol surface SHOULD grow additively during 0.4.x with native hooks for scope walking, bulk load, and pipeline execution as backend-specific optimization opportunities arise. */
			}

			requirement <'R9.18'> {
				doc /* In 0.5.0, the `GraphBackend` alias MUST be removed along with the `registry_graph` kwarg and `ds.registry_graph` property. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_deprecation_and_dispatch.py::test_graphbackend_removed_from_holonic", "test:src/holonic/test/test_deprecation_and_dispatch.py::test_graphbackend_removed_from_backends_protocol", "test:src/holonic/test/test_deprecation_and_dispatch.py::test_registry_graph_kwarg_removed", "test:src/holonic/test/test_deprecation_and_dispatch.py::test_registry_graph_property_removed");
				}
			}
		}

		package 'Shipped in 0.4.1' {
			requirement <'R9.19'> {
				doc /* The library MUST ship a JupyterLite static build of the example notebooks for in-browser exploration without local Python installation. Build integrates with the existing `notebooks/` directory via `scripts/sync_notebooks_to_jlite.py`; output lands in `docs/source/_extra/jupyterlite/` so Sphinx's `html_extra_path` serves it at `/jupyterlite/` alongside the documentation. Notebook 13 (yFiles visualization) is excluded from in-browser execution because yFiles requires a Jupyter server extension that Pyodide cannot provide; the landing notebook `00_start_here.ipynb` documents this constraint. */
				@VerificationMethod { kind = VerificationMethodKind::inspect; }
			}
		}

		package 'Shipped in 0.4.2' {
			requirement <'R9.20'> {
				doc /* The library MUST provide `HolonicDataset.remove_holon(iri)` completing the CRUD lifecycle started by `add_holon()`. Cleans up the holon's registry entry, all four layer graphs (interior/boundary/projection/context), graph-typing triples, graph-level metadata records, the per-holon rollup, and cascades to `remove_portal()` for every portal named by an IRI where the holon is source or target. A blank-node portal where the holon is source or target MUST NOT cause the removal of the portal named by the IRI its identifier spells. Child holons that reference the removed holon via `cga:memberOf` are orphaned (their `memberOf` triple is removed) but not themselves deleted. Idempotent — returns `False` for a non-existent IRI rather than raising. Provenance activities stored in the removed holon's own context graph, which include every traversal that targeted it, are deleted with that graph. Provenance activities in other holons' graphs that reference the removed holon are preserved because provenance is immutable history. The layer graphs removed include each graph the holon binds with `cga:hasLayer`. Another holon registers a layer graph when a binding triple (`cga:hasInterior`, `cga:hasBoundary`, `cga:hasProjection`, `cga:hasContext`, or `cga:hasLayer`) with that holon as subject and the graph as object is stated in a named graph the call does not delete, and the registry types that subject `cga:Holon`. A binding triple stated in a layer graph the call deletes MUST NOT keep a layer graph. Layer graphs whose bindings register one another MUST be kept, and which layer graphs are kept MUST NOT depend on the order in which the holon bound them. A layer graph that another holon registers MUST keep its contents, its `cga:HolonicGraph` typing, and its metadata; the removed holon's binding to it and every triple in it whose subject is the removed holon and whose predicate is not in the PROV-O namespace (`http://www.w3.org/ns/prov#`) are deleted. The triples in it whose subject is the removed holon and whose predicate is in the PROV-O namespace MUST be kept. A deleted layer graph's `cga:ClassInstanceCount` records MUST be deleted with its other metadata. A portal or portal template named by an IRI that states its `cga:sourceHolon` in a deleted layer graph, of which the removed holon is neither source nor target, and which the registry does not record the removed holon as offering, MUST keep its triples in every graph other than the deleted layer graphs and the registry; its registry mirror, and the registry's `cga:offersTemplate` triples naming it, MUST be removed unless one graph that is neither the registry, nor a layer graph the call deletes, nor a graph the registry binds to a holon with `cga:hasInterior`, `cga:hasProjection`, or `cga:hasContext` states, for a mirror the registry types `cga:PortalTemplate`, that type with its `cga:sourceHolon`, and for any other mirror its `cga:sourceHolon` with its `cga:targetHolon` while no graph other than the layer graphs the call deletes types it `cga:PortalTemplate`. The registry triples about a blank node that states a `cga:sourceHolon` in a deleted layer graph MUST be kept. Which mirrors are removed MUST NOT depend on the order in which the holon bound its layer graphs. A binding triple whose subject the registry does not type `cga:Holon` MUST NOT keep a layer graph. A `cga:graphRole` value of the kept graph that layer registration writes (`cga:InteriorRole`, `cga:BoundaryRole`, `cga:ProjectionRole`, `cga:ContextRole`) MUST be removed when no other holon registers the graph under the predicate of that role; any other `cga:graphRole` value is kept. When `metadata_updates="eager"`, the metadata of each graph that held a removed portal and still exists, and of each kept layer graph from which the call deleted triples about the removed holon, MUST be refreshed. A portal template named by an IRI whose source is the removed holon, or whose IRI the registry records the removed holon as offering through `cga:offersTemplate` and `validate_iri` accepts, MUST be removed from every graph that holds its triples, together with the `cga:offersTemplate` triples naming it, and the metadata of each such graph that still exists MUST be refreshed when `metadata_updates="eager"` (R4.7). When `metadata_updates="eager"`, the registry MUST hold no `cga:tripleCount`, `cga:lastModified`, `cga:refreshedAt`, or `cga:ClassInstanceCount` record of a graph that held a removed portal or portal template, holds no triple after the call, and is bound as a layer by no registered holon. A graph that the call leaves with no triple and that a registered holon still binds keeps its metadata, refreshed. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_lifecycle.py::TestRemoveHolon", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolonSharedLayer", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolonSharingScope", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolonIgnoresBindingsInDeletedLayers", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolonProvenance", "test:src/holonic/test/test_lifecycle.py::TestADeletedLayerGraphLosesOnlyItsOwnRegistryTriples", "test:src/holonic/test/test_fuseki_integration.py::TestFusekiRemoveHolonProvenance", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolonWithEagerMetadata::test_class_inventory_of_a_deleted_graph_is_removed", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolon::test_a_portal_between_other_holons_declared_in_its_boundary_is_removed", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_removes_templates_it_offers", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_removes_templates_declared_in_its_deleted_layer_graph", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_refreshes_a_graph_that_held_a_template_it_offers", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_leaves_no_metadata_about_a_graph_it_empties", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolonWithEagerMetadata::test_an_emptied_graph_another_holon_binds_keeps_its_metadata", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_ignores_an_offering_link_outside_the_registry", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_ignores_a_blank_node_it_offers", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_keeps_an_iri_template_spelled_like_a_blank_node_it_offers", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_remove_holon_skips_an_offered_iri_no_query_can_name", "test:src/holonic/test/test_lifecycle.py::TestRemoveHolon::test_a_copied_declaration_in_a_deleted_graph_leaves_the_portal_it_copies", "test:src/holonic/test/test_lifecycle.py::TestRegistryMirrorRule", "test:src/holonic/test/test_portal.py::TestIriSpelledAsABlankNode::test_remove_holon_keeps_the_iri_portal");
					decidedBy = ("decision:D-0.9.0-6", "decision:D-0.9.0-8", "decision:D-0.9.0-9", "decision:D-0.9.0-11", "decision:D-0.9.0-17", "decision:D-0.9.0-19");
				}
			}

			requirement <'R9.21'> {
				doc /* The library MUST provide `HolonicDataset.remove_portal(portal_iri)` completing the CRUD lifecycle started by `add_portal()`. Removes all triples with `portal_iri` as subject from every graph containing them (typically the source holon's boundary graph and the registry mirror). The boundary graph itself is preserved — sibling portals and SHACL shapes in the same graph are unaffected. Idempotent — returns `False` for a non-existent portal IRI rather than raising. Metadata refresh fires per affected graph when `metadata_updates="eager"`. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_lifecycle.py::TestRemovePortal";
				}
			}

			requirement <'R9.22'> {
				doc /* The `add_portal()` method MUST support creation of all portal subtypes declared in the CGA ontology (`cga:TransformPortal`, `cga:IconPortal`, `cga:SealedPortal`) as well as downstream subclasses via three additive parameters: `construct_query` is optional (default `None`); `portal_type` is a customizable RDF type (default `"cga:TransformPortal"`); `extra_ttl` accepts additional Turtle triples for predicates carried by downstream portal subclasses. All existing positional calls continue to work unchanged. Portal discovery (`find_portals_from/to/direct`) MUST match any portal subtype — the pre-0.4.2 hardcoded filter on `cga:TransformPortal` is relaxed because the `cga:sourceHolon` + `cga:targetHolon` predicate pair uniquely identifies a portal regardless of its specific subtype. Discovery queries use `SELECT DISTINCT` to deduplicate results across the boundary graph and registry mirror. The CGA ontology ships `cga:IconPortal` (previously undeclared) and SHACL shapes (`cga:IconPortalShape`, `cga:SealedPortalShape`) that warn when these subtypes carry `cga:constructQuery`; `cga:TransformPortalShape` continues to require exactly one `cga:constructQuery`. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_lifecycle.py::TestAddPortalExtensibility", "test:src/holonic/test/test_ontology.py::TestPortalSubtypeShapeSemantics");
				}
			}
		}

		package 'Shipped in 0.6.0' {
			requirement <'R9.23'> {
				doc /* Portal discovery queries MUST return the portal's RDF type (excluding base `cga:Portal`) as a `portal_type` field on `PortalInfo`, `PortalSummary`, and `PortalDetail`. All five discovery SPARQL queries include `OPTIONAL { ?portal a ?portalType . FILTER(?portalType != cga:Portal) }`. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestPortalTypeInDataModel";
				}
			}

			requirement <'R9.24'> {
				doc /* `traverse_portal()` MUST check the portal's RDF type and `cga:isTraversable` before executing the CONSTRUCT query. If the portal is typed `cga:SealedPortal` or a subclass of it, or declares, in a graph that declares the portal (R4.8), a `cga:isTraversable` value other than the `xsd:boolean` `true`, it MUST raise `SealedPortalError` (a `ValueError` subclass) regardless of whether the portal carries a `constructQuery`. The `xsd:boolean` `true` is a literal of datatype `xsd:boolean` whose lexical form is `true` or `1`. A portal with no `cga:isTraversable` value is not blocked by it. Every reader of `cga:isTraversable` MUST make this decision in its query from the value's datatype and lexical form as the store holds them, on the rdflib and the Fuseki backend, and with bindings passed to the store or written into the query text. If the portal is typed `cga:IconPortal` or a subclass of it, it MUST return an empty projection, and `traverse()` MUST NOT inject into the target, register an interior on it, or record a traversal activity. Membrane validation and its record are not affected: with `validate=True` and an `agent_iri`, `traverse()` records the validation activity in the target's context graph and registers that graph as `cga:hasContext`. A subclass is recognized as R4.5 states. Where several direct portals join the source and target, `traverse()` and `dry_run()` MUST use one that is neither sealed, nor declares such a value, nor is a blank node, and raise `SealedPortalError` only when every direct portal is blocked. When no direct portal is traversable and the portal `find_portal` returns is a blank node, `traverse()` and `dry_run()` MUST raise `ValueError` and MUST NOT run any portal. `cga-shapes.ttl` MUST report a Violation for a `cga:isTraversable` value that is not an `xsd:boolean`. `add_portal` and `add_portal_template` MUST raise `ValueError` and write nothing when the Turtle they would write states `cga:isTraversable`, for any subject, with a value that is not an `xsd:boolean` literal with a valid lexical form. `bulk_load` MUST raise `ValueError` at a portal whose Turtle states such a value and MUST NOT write that portal or the items after it; the holons and the earlier portals of the call stay written (holonic#98). */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					trackedBy = "issue:98";
					validatedBy = ("test:src/holonic/test/test_verified_gaps.py::TestSealedPortalEnforcement", "test:src/holonic/test/test_portal.py::TestPortalTraversability", "test:src/holonic/test/test_portal.py::TestDirectTraversalChoosesAnOpenPortal", "test:src/holonic/test/test_portal.py::TestPortalSubclassTraversability", "test:src/holonic/test/test_portal.py::TestSealedSubclassBesideAnOpenPortal", "test:src/holonic/test/test_portal.py::TestBlankNodePortal", "test:src/holonic/test/test_ontology.py::TestIsTraversableShape", "test:src/holonic/test/test_portal.py::TestTraversabilityIsWrittenAsABoolean", "test:src/holonic/test/test_portal.py::TestTraversalFailsClosedOnAValueOtherThanTrue", "test:src/holonic/test/test_declaring_graph.py::TestPortalTypeAxioms::test_an_axiom_in_the_ontology_graph_seals", "test:src/holonic/test/test_portal.py::TestSubclassAxiomInTheOntologyGraph", "test:src/holonic/test/test_fuseki_integration.py::TestFusekiPortalTraversability::test_a_value_other_than_true_blocks", "test:src/holonic/test/test_portal.py::TestBlankNodeSpellingAnotherPairsPortal");
					decidedBy = ("decision:D-0.9.0-3", "decision:D-0.9.0-7", "decision:D-0.9.0-9", "decision:D-0.9.0-13", "decision:D-0.9.0-17");
				}
			}

			requirement <'R9.25'> {
				doc /* `traverse()` MUST register the target interior graph as `cga:hasInterior` after injection. It MUST look up existing registered interiors first and inject into the first one found; if none exist, it falls back to the `{target_iri}/interior` convention name. This ensures `validate_membrane()` can see the injected data. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestTraverseInteriorRegistration";
				}
			}

			requirement <'R9.26'> {
				doc /* `get_holon()` MUST use a direct filtered SPARQL query (O(1) in holarchy size) rather than scanning all holons via `iter_holons()`. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestGetHolonEfficiency";
				}
			}

			requirement <'R9.27'> {
				doc /* `validate_all()` MUST validate membranes for all holons and return `dict[str, MembraneResult]`. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestValidateAll";
				}
			}

			requirement <'R9.28'> {
				doc /* `traverse()` MUST accept `fail_on_breach: bool = False`. When True and validation returns COMPROMISED, it MUST raise `MembraneBreachError`. When True and membrane validation fails or raises, `KeyboardInterrupt` included, the projection MUST NOT be written and the target interior MUST be unchanged. `traverse_template()` MUST do the same. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestFailClosedTraversal";
					decidedBy = "decision:D-0.9.0-18";
				}
			}

			requirement <'R9.29'> {
				doc /* `update_portal()` MUST update portal properties in-place without requiring remove+add. Uses per-graph SPARQL DELETE for old values and Turtle parse for new values. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestPortalUpdate";
				}
			}

			requirement <'R9.30'> {
				doc /* `traverse_path()` MUST execute multi-hop traversals by calling `find_path()` and then traversing each portal of the returned path in order, with the behavior of `traverse()` for that portal. It MUST NOT resolve a hop to another portal between the same two holons. It MUST pass `capability` to `find_path()` and `unscoped_portals_allowed` to the traversal of each hop. Raises `ValueError` if no path exists. Records provenance per hop when `agent_iri` is provided. */
				comment /* Provisional (C6): traversing the portals `find_path()` returns without resolving a hop to another portal, and passing `capability` and `unscoped_portals_allowed`, which 0.9.0 added. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					trackedBy = "issue:137";
					validatedBy = ("test:src/holonic/test/test_verified_gaps.py::TestTraversePath", "test:src/holonic/test/test_portal.py::TestTraversePathFollowsFoundPortals", "test:src/holonic/test/test_portal.py::TestCapabilityPortals::test_traverse_path_follows_only_the_capability_portals", "test:src/holonic/test/test_portal.py::TestCapabilityPortals::test_traverse_path_forwards_the_unscoped_opt_in", "test:src/holonic/test/test_portal.py::TestCapabilityDeclarations::test_traverse_path_crosses_only_the_declaration_that_serves_the_capability");
					decidedBy = "decision:D-0.9.0-9";
				}
			}

			requirement <'R9.31'> {
				doc /* `dry_run()` MUST simulate a traversal without mutating state. Runs the CONSTRUCT, merges with existing interiors in memory, validates against boundary shapes, and returns `(projected_graph, membrane_result)`. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestPortalDryRun";
				}
			}

			requirement <'R9.32'> {
				doc /* `last_traversal(holon_iri)` MUST return the most recent `TraversalRecord` targeting a holon. `derivation_chain(holon_iri)` MUST walk `prov:wasDerivedFrom` to return upstream holon IRIs. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestPerHolonProvenanceHelpers";
				}
			}

			requirement <'R9.33'> {
				doc /* `compose(holon_iris)` MUST union interior graphs across multiple holons into a single `rdflib.Graph`. Accepts optional `layers` parameter for specifying which layer types to include. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestCompositionViews";
				}
			}

			requirement <'R9.34'> {
				doc /* `rollback_traversal(activity_iri)` MUST undo a traversal by re-running the CONSTRUCT of the portal or portal template the activity used (R5.5) and removing the projected triples from the target interior. Returns the number of triples removed. */
				comment /* Provisional (C6): re-running the CONSTRUCT of the portal or portal template the activity used, which 0.9.0 added. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					trackedBy = "issue:137";
					validatedBy = ("test:src/holonic/test/test_verified_gaps.py::TestRollback", "test:src/holonic/test/test_portal.py::TestPortalTemplates::test_rollback_removes_one_targets_injection");
					decidedBy = ("decision:D-0.9.0-5", "decision:D-0.9.0-18");
				}
			}

			requirement <'R9.35'> {
				doc /* `traverse_portal()` MUST support source layer scoping. When a portal declares `cga:sourceLayer cga:ProjectionRole`, the CONSTRUCT runs against projection graphs only. When no `sourceLayer` is declared but the source holon has projection graphs, the CONSTRUCT defaults to projection scope. Portals can force full-dataset access via `cga:sourceLayer cga:DatasetRole`; `cga:sourceLayer cga:InteriorRole` scopes the CONSTRUCT to the source's interior graphs. Only these three IRIs select a scope. Any other value, including a literal that spells one of them, MUST scope the CONSTRUCT as if no `sourceLayer` were declared. `traverse_template()` MUST apply the same rule. */
				comment /* Provisional (C6): the scopes that `cga:DatasetRole` and `cga:InteriorRole` select, matching only the three IRIs, and applying the rule to `traverse_template()`, which 0.9.0 added. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					trackedBy = "issue:137";
					validatedBy = ("test:src/holonic/test/test_verified_gaps.py::TestPortalConstructScope", "test:src/holonic/test/test_portal.py::TestSourceLayerMatchesTheTerm");
					decidedBy = "decision:D-0.9.0-9";
				}
			}

			requirement <'R9.36'> {
				doc /* `traverse()` MUST compute a SHA-256 hash of the projected graph and compare against a stored hash (`cga:lastProjectionHash`) in the target's context graph. When hashes match, injection is skipped and the traversal is recorded as a no-op. Hash tracking is active only when `agent_iri` is provided. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestIncrementalTraversal";
					decidedBy = "decision:D-0.9.0-11";
				}
			}

			requirement <'R9.37'> {
				doc /* `freshness(holon_iri)` MUST return a `timedelta` since the most recent traversal. `is_stale(holon_iri, max_age)` MUST return True when freshness exceeds the threshold. `stale_holons(max_age)` MUST return all holons exceeding the threshold. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_verified_gaps.py::TestStalenessTracking";
				}
			}
		}

		package 'Shipped in 0.7.1' {
			requirement <'R9.38'> {
				doc /* `collect_audit_trail()` MUST accept optional `limit`, `offset`, `since`, and `kind` parameters for SPARQL-level pagination. Filtering is pushed to the SPARQL engine via `ORDER BY DESC(?timestamp) LIMIT/OFFSET` and `FILTER(?timestamp > ...)`. Calling with no arguments returns the full trail (backward compatible). */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_audit.py::TestCollectAuditTrail";
				}
			}

			requirement <'R9.39'> {
				doc /* `get_activity(activity_iri)` MUST return a `TraversalRecord` or `ValidationRecord` for a single provenance activity, or None if not found. Single SPARQL query per attempt. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
			}

			requirement <'R9.40'> {
				doc /* `classify_sparql(query)` MUST return the SPARQL form (`'select'`, `'ask'`, `'construct'`, `'describe'`, `'update'`) by stripping comments and string literals before keyword matching. Raises `ValueError` for unclassifiable queries. */
				@VerificationMethod { kind = VerificationMethodKind::demo; }
			}

			requirement <'R9.41'> {
				doc /* `validate_iri(iri)` MUST be a public entry point to the library's IRI validation. Raises `ValueError` for empty strings or characters unsafe in Turtle/SPARQL contexts. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_audit_remediation.py::TestIRIValidation", "test:src/holonic/test/test_portal.py::TestIriThatSparqlCannotName");
				}
			}

			requirement <'R9.42'> {
				doc /* `holarchy_summary(max_age=, recent_limit=)` MUST return a `HolarchySummary` dataclass aggregating holon count, portal count, root count, health distribution, staleness count, and recent activities. */
				@VerificationMethod { kind = VerificationMethodKind::demo; }
			}

			requirement <'R9.43'> {
				doc /* `on_traversal(callback)` and `on_validation(callback)` MUST register callbacks that fire synchronously after each `traverse()` or `validate_membrane()`. Callbacks receive the relevant arguments (source, target, projected, membrane_result for traversal; holon_iri, result for validation). */
				@VerificationMethod { kind = VerificationMethodKind::demo; }
			}

			requirement <'R9.44'> {
				doc /* `MembraneResult.shape_violations` MUST carry a `list[ShapeViolation]` populated from the pyshacl report graph. `ShapeViolation` has fields: `shape_iri`, `focus_node`, `path`, `value`, `message`, `severity`. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = "test:src/holonic/test/test_membrane.py::TestShapeViolationDetail::test_focus_node_identifies_the_offending_node";
				}
			}
		}

		package 'Shipped in 0.9.0' {
			requirement <'R9.45'> {
				doc /* The library MUST provide `HolonicDataset.remove_layer(holon_iri, graph_iri)`, which removes every `cga:hasInterior`, `cga:hasBoundary`, `cga:hasProjection`, `cga:hasContext`, and `cga:hasLayer` binding from the holon to the graph in the registry and keeps the holon. Another holon binds the graph by the rule R9.20 states for `remove_holon`. When no other holon binds the graph, the graph MUST be deleted with its registry typing, its metadata, and its `cga:ClassInstanceCount` records, and the method MUST return `True`. The registry mirror of a portal or portal template named by an IRI that states its `cga:sourceHolon` in the deleted graph, and the registry's `cga:offersTemplate` triples naming it, MUST be removed, by the rule R9.20 states for the layer graphs `remove_holon` deletes, unless one graph other than the registry, the deleted graph, and the graphs the registry binds to a holon with `cga:hasInterior`, `cga:hasProjection`, or `cga:hasContext` states, for a mirror the registry types `cga:PortalTemplate`, that type with its `cga:sourceHolon`, and for any other mirror its `cga:sourceHolon` with its `cga:targetHolon` while no graph other than the deleted graph types it `cga:PortalTemplate`; the portal's or template's triples in every other graph MUST be kept. When another holon binds the graph, the graph MUST keep its contents other than the triples whose subject is `holon_iri` and whose predicate is not in the PROV-O namespace (`http://www.w3.org/ns/prov#`), including the portals declared in it, and the method MUST return `False`. The triples in it whose subject is `holon_iri` and whose predicate is in the PROV-O namespace MUST be kept. A `cga:graphRole` value of the kept graph that layer registration writes MUST be removed when no other holon binds the graph under the predicate of that role. The method MUST raise `ValueError` and change nothing when the registry holds no layer binding from the holon to the graph, and when `graph_iri` is the registry graph or one of the ontology graphs `urn:holonic:ontology:cga` and `urn:holonic:ontology:cga-shapes`, whichever writer bound it. It MUST NOT record provenance. When `metadata_updates="eager"`, the metadata of the registry and of a kept graph from which the call deleted triples about the holon MUST be refreshed. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_lifecycle.py::TestRemoveLayer", "test:src/holonic/test/test_lifecycle.py::TestRegistryMirrorRule", "test:src/holonic/test/test_lifecycle.py::TestRemoveLayerProvenance", "test:src/holonic/test/test_lifecycle.py::TestADeletedLayerGraphLosesOnlyItsOwnRegistryTriples", "test:src/holonic/test/test_fuseki_integration.py::TestFusekiRemoveLayer", "test:src/holonic/test/test_fuseki_integration.py::TestFusekiRemoveLayerProvenance", "test:src/holonic/test/test_register_layer.py::TestRegisterAndRemoveLayerRefuseDatasetGraphs");
					decidedBy = ("decision:D-0.9.0-11", "decision:D-0.9.0-16", "decision:D-0.9.0-17", "decision:D-0.9.0-19");
				}
			}

			requirement <'R9.46'> {
				doc /* The library MUST provide `HolonicDataset.register_layer(holon_iri, graph_iri, role)`, which registers a named graph as a layer of a holon without writing to the graph. `role` MUST be one of `"interior"`, `"boundary"`, `"projection"`, and `"context"`. The method MUST write to the registry the binding `cga:hasInterior`, `cga:hasBoundary`, `cga:hasProjection`, or `cga:hasContext` from the holon to the graph, the graph's `cga:HolonicGraph` typing, and its `cga:graphRole`, as the layer writer for the role does, and MUST return `graph_iri`. The graph MUST hold the same triples after the call as before. The method MUST register a graph that holds no triples or that the store does not hold. A second call with the same arguments MUST leave the registry's binding and typing triples and the graph unchanged. The method MUST raise `ValueError` and write nothing when `role` is not one of the four strings, when either IRI is invalid, or when `graph_iri` is the registry graph or one of the ontology graphs `urn:holonic:ontology:cga` and `urn:holonic:ontology:cga-shapes`. `remove_holon` and `remove_layer` MUST release a graph registered by this method by the rules R9.20 and R9.45 state. When `metadata_updates="eager"`, the metadata of the graph MUST be refreshed. */
				@VerificationMethod { kind = VerificationMethodKind::test; }
				@TraceLinks {
					validatedBy = ("test:src/holonic/test/test_register_layer.py::TestRegisterLayer", "test:src/holonic/test/test_register_layer.py::TestRegisterLayerRemoval", "test:src/holonic/test/test_register_layer.py::TestRegisterLayerTraversability", "test:src/holonic/test/test_register_layer.py::TestRegisterAndRemoveLayerRefuseDatasetGraphs", "test:src/holonic/test/test_fuseki_integration.py::TestFusekiRegisterLayer");
					decidedBy = ("decision:D-0.9.0-15", "decision:D-0.9.0-16", "decision:D-0.9.0-17");
				}
			}
		}
	}
}
