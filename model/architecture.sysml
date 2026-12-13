package HolonicArchitecture {
	private import ScalarValues::*;
	private import WeftProfile::*;

	port def <'holonic.backends.store.HolonicStore'> HolonicStore {
		doc /* The store protocol: named-graph CRUD and SPARQL dispatch over a quad store. */
		@Interface;
	}

	interface def <'IF-STORE'> StoreBinding {
		doc /* A HolonicDataset bound to the store it was constructed with. */
		@Interface;
		end client : ~HolonicStore;
		end store : HolonicStore;
	}

	port def <'IF-SPARQL-HTTP'> SparqlHttpEndpoint {
		doc /* The HTTP endpoints of an Apache Jena Fuseki server that FusekiClient calls: the SPARQL 1.1 query and update endpoints and the Graph Store Protocol endpoint of one dataset, and the server's dataset administration endpoint. */
		@Interface;
	}

	interface def <'IF-SPARQL-HTTP-LINK'> SparqlHttpLink {
		doc /* FusekiClient's HTTP requests to a Fuseki server, which is outside the package. */
		@Interface;
		end client : ~SparqlHttpEndpoint;
		end server : SparqlHttpEndpoint;
	}

	port def <'IF-PACKAGED-GRAPH'> PackagedGraph {
		doc /* A Turtle file shipped as package data and loaded into one named graph of the store. */
		@Interface;
	}

	interface def <'IF-PACKAGED-GRAPH-LOAD'> PackagedGraphLoad {
		doc /* HolonicDataset's load of a packaged graph at construction. */
		@Interface;
		end loader : ~PackagedGraph;
		end file : PackagedGraph;
	}

	port def <'holonic.HolonicDataset'> ClientApi {
		doc /* The public methods of HolonicDataset, the surface a consumer of the library calls. */
		@Interface;
	}

	interface def <'IF-CLIENT-API-USE'> ClientApiUse {
		doc /* A caller's use of the public methods of HolonicDataset. */
		@Interface;
		end caller : ~ClientApi;
		end dataset : ClientApi;
	}

	part def <'holonic._membrane.MembraneValidator'> MembraneValidator {
		doc /* SHACL validation of a holon's interiors against its boundaries (src/holonic/_membrane.py). */
		@Component { bearer = information; }
	}

	part def <'holonic._portals.PortalRegistry'> PortalRegistry {
		doc /* Portal and portal template declaration, removal, and discovery (src/holonic/_portals.py). */
		@Component { bearer = information; }
	}

	part def <'holonic._traversal.TraversalEngine'> TraversalEngine {
		doc /* Portal traversal: scoping, CONSTRUCT execution, delivery, and outcome recording (src/holonic/_traversal.py). */
		@Component { bearer = information; }
	}

	part def <'holonic._provenance.ProvenanceLog'> ProvenanceLog {
		doc /* PROV-O activity recording and the reads over those records (src/holonic/_provenance.py). */
		@Component { bearer = information; }
	}

	part def <'holonic._metadata.MetadataRefresher'> MetadataRefresher {
		doc /* Graph-level metadata in the registry graph (src/holonic/_metadata.py). */
		@Component { bearer = information; }
	}

	part def <'holonic._pipelines.PipelineManager'> PipelineManager {
		doc /* The projection pipeline registry and its execution (src/holonic/_pipelines.py). */
		@Component { bearer = information; }
	}

	part def <'holonic._console.ConsoleReads'> ConsoleReads {
		doc /* The read queries that return the console model's types (src/holonic/_console.py). */
		@Component { bearer = information; }
	}

	part def <'holonic.scope.ScopeResolver'> ScopeResolver {
		doc /* Scope resolution across the holarchy and its predicate classes (src/holonic/scope.py). */
		@Component { bearer = information; }
	}

	part def <'holonic.client.HolonicDataset'> HolonicDataset {
		doc /* The client class. It holds one store and the eight collaborators its constructor creates (src/holonic/client.py). */
		@Component { bearer = information; }
		port <'holonic.HolonicDataset'> api : ClientApi;
		port backend : ~HolonicStore;
		port ontologyGraph : ~PackagedGraph;
		port shapesGraph : ~PackagedGraph;
		part <'holonic._metadata.MetadataRefresher'> metadataRefresher : MetadataRefresher;
		part <'holonic.scope.ScopeResolver'> scope : ScopeResolver;
		part <'holonic._pipelines.PipelineManager'> pipelines : PipelineManager;
		part <'holonic._console.ConsoleReads'> console : ConsoleReads;
		part <'holonic._membrane.MembraneValidator'> membrane : MembraneValidator;
		part <'holonic._provenance.ProvenanceLog'> provenance : ProvenanceLog;
		part <'holonic._portals.PortalRegistry'> portals : PortalRegistry;
		part <'holonic._traversal.TraversalEngine'> traversal : TraversalEngine;
		perform action validateRegisteredHolon : ValidateRegisteredHolon;
	}

	part def <'holonic.backends.store.AbstractHolonicStore'> AbstractHolonicStore {
		doc /* The base class of the two shipped backends, with defaults for the optional store methods (src/holonic/backends/store.py). */
		@Component { bearer = information; }
		port <'holonic.backends.store.HolonicStore'> store : HolonicStore;
	}

	part def <'holonic.backends.rdflib_backend.RdflibBackend'> RdflibBackend :> AbstractHolonicStore {
		doc /* The in-memory store over rdflib.Dataset, the default of HolonicDataset (src/holonic/backends/rdflib_backend.py). */
		@Component { bearer = information; }
	}

	part def <'holonic.backends._fuseki_client.FusekiClient'> FusekiClient {
		doc /* The asynchronous HTTP client for one Fuseki server (src/holonic/backends/_fuseki_client.py). */
		@Component { bearer = information; }
		port endpoint : ~SparqlHttpEndpoint;
	}

	part def <'holonic.backends.fuseki_backend.FusekiBackend'> FusekiBackend :> AbstractHolonicStore {
		doc /* The synchronous store over a FusekiClient (src/holonic/backends/fuseki_backend.py). */
		@Component { bearer = information; }
		part <'holonic.backends._fuseki_client.FusekiClient'> client : FusekiClient;
	}

	part def <'holonic/ontology/cga.ttl'> CgaOntology {
		doc /* The Context-Graph Architecture ontology, loaded into the graph urn:holonic:ontology:cga. */
		@Component { bearer = information; }
		port graph : PackagedGraph;
	}

	part def <'holonic/ontology/cga-shapes.ttl'> CgaShapes {
		doc /* The SHACL shapes of the Context-Graph Architecture ontology, loaded into the graph urn:holonic:ontology:cga-shapes. */
		@Component { bearer = information; }
		port graph : PackagedGraph;
	}

	part def <'holonic.sparql'> SparqlTemplates {
		doc /* The SPARQL queries and updates the library runs, as named string constants (src/holonic/sparql.py). */
		@Component { bearer = information; }
	}

	part def <'holonic.model'> ResultModel {
		doc /* The dataclasses and exceptions the client returns and raises (src/holonic/model.py). */
		@Component { bearer = information; }
	}

	part def <'holonic.console_model'> ConsoleModel {
		doc /* The dataclasses of the console reads, graph metadata, and projection pipelines (src/holonic/console_model.py). */
		@Component { bearer = information; }
	}

	part def <'holonic.projections'> Projections {
		doc /* Projection of RDF graphs to labeled property graphs, and projection pipelines (src/holonic/projections.py). */
		@Component { bearer = information; }
	}

	part def <'holonic.plugins'> Plugins {
		doc /* Discovery of projection transforms through the entry-point group holonic.projections (src/holonic/plugins.py). */
		@Component { bearer = information; }
	}

	part def <'holonic.exceptions'> Exceptions {
		doc /* HolonicError, the base class of every exception the library raises (src/holonic/exceptions.py). */
		@Component { bearer = information; }
	}

	part def <'holonic.backends._bindings'> Bindings {
		doc /* The coercion of SPARQL binding values that both shipped backends use (src/holonic/backends/_bindings.py). */
		@Component { bearer = information; }
	}

	part def <'holonic.cli.migrate_registry'> MigrateRegistry {
		doc /* The command holonic-migrate-registry (src/holonic/cli/migrate_registry.py). */
		@Component { bearer = information; }
		port dataset : ~ClientApi;
	}

	part def <'holonic.viz'> Visualization {
		doc /* The notebook widgets and graph builders of the viz extra (src/holonic/viz/). */
		@Component { bearer = information; }
	}

	part def <'holonic.test'> TestSuite {
		doc /* The pytest suite shipped in the package (src/holonic/test/). */
		@Component { bearer = information; }
	}

	part def <'pyproject.toml'> HolonicDistribution {
		doc /* The distribution pyproject.toml declares: its metadata and extras, the import surface of src/holonic/__init__.py and src/holonic/backends/, and the code units below. */
		@Component { bearer = information; }
		part <'holonic.client.HolonicDataset'> dataset : HolonicDataset;
		part <'holonic.backends.store.AbstractHolonicStore'> abstractStore : AbstractHolonicStore;
		part <'holonic.backends.rdflib_backend.RdflibBackend'> rdflibBackend : RdflibBackend;
		part <'holonic.backends.fuseki_backend.FusekiBackend'> fusekiBackend : FusekiBackend;
		part <'holonic/ontology/cga.ttl'> cgaOntology : CgaOntology;
		part <'holonic/ontology/cga-shapes.ttl'> cgaShapes : CgaShapes;
		part <'holonic.sparql'> sparqlTemplates : SparqlTemplates;
		part <'holonic.model'> resultModel : ResultModel;
		part <'holonic.console_model'> consoleModel : ConsoleModel;
		part <'holonic.projections'> projections : Projections;
		part <'holonic.plugins'> plugins : Plugins;
		part <'holonic.exceptions'> exceptions : Exceptions;
		part <'holonic.backends._bindings'> bindings : Bindings;
		part <'holonic.cli.migrate_registry'> migrateRegistry : MigrateRegistry;
		part <'holonic.viz'> visualization : Visualization;
		part <'holonic.test'> testSuite : TestSuite;

		interface <'IF-STORE-DEFAULT'> defaultStore : StoreBinding connect dataset.backend to rdflibBackend.store {
			doc /* HolonicDataset() with no backend argument constructs an RdflibBackend. */
			@Interface;
		}
		interface <'IF-ONTOLOGY-LOAD'> ontologyLoad : PackagedGraphLoad connect dataset.ontologyGraph to cgaOntology.graph {
			@Interface;
		}
		interface <'IF-SHAPES-LOAD'> shapesLoad : PackagedGraphLoad connect dataset.shapesGraph to cgaShapes.graph {
			@Interface;
		}
		interface <'IF-MIGRATE-REGISTRY-USE'> migrateRegistryUse : ClientApiUse connect migrateRegistry.dataset to dataset.api {
			@Interface;
		}
	}

	part def <'jupyterlite/'> JupyterLiteSite {
		doc /* The JupyterLite build of the example notebooks: jupyterlite/, scripts/sync_notebooks_to_jlite.py, and the tasks that build it. It is not part of the distribution. */
		@Component { bearer = information; }
	}

	part <'holonic'> distribution : HolonicDistribution {
		doc /* The distribution published as holonic. */
	}
	part <'docs/source/_extra/jupyterlite/'> jupyterLite : JupyterLiteSite {
		doc /* The built site, which the documentation serves. */
	}

	part def FusekiServer {
		doc /* An Apache Jena Fuseki server. It is outside the repository, so it carries no Component stereotype. */
		port endpoint : SparqlHttpEndpoint;
	}

	part def Consumer {
		doc /* A program that calls the public methods of HolonicDataset. It is outside the repository, so it carries no Component stereotype. */
		port dataset : ~ClientApi;
	}

	part fusekiServer : FusekiServer;
	part holonicConsole : Consumer {
		doc /* holonic-console, which comment C3 of docs/SPEC.md names. */
	}
	part weft : Consumer {
		doc /* Weft (zwelz3/weft), which AGENTS.md names. */
	}

	interface <'IF-FUSEKI-HTTP'> fusekiHttp : SparqlHttpLink connect distribution.fusekiBackend.client.endpoint to fusekiServer.endpoint {
		@Interface;
	}
	interface <'IF-CONSOLE-USE'> consoleUse : ClientApiUse connect holonicConsole.dataset to distribution.dataset.api {
		@Interface;
	}
	interface <'IF-WEFT-USE'> weftUse : ClientApiUse connect weft.dataset to distribution.dataset.api {
		@Interface;
	}

	#Process action def <'holonic.client.HolonicDataset.add_holon'> AddHolon {
		doc /* Writes the holon's cga:Holon declaration and its label to the registry graph. */
		in holonIri : String;
		in label : String;
	}

	#Process action def <'holonic.client.HolonicDataset.add_interior'> AddInterior {
		doc /* Parses Turtle into a named graph, binds the graph to the holon as an interior in the registry, and refreshes the graph's metadata in eager mode. */
		in holonIri : String;
		in turtle : String;
		out graphIri : String;
		action parseIntoGraph;
		then action registerLayer;
		then action refreshMetadata;
	}

	#Process action def <'holonic.client.HolonicDataset.add_boundary'> AddBoundary {
		doc /* Parses Turtle into a named graph, binds the graph to the holon as a boundary in the registry, and refreshes the graph's metadata in eager mode. */
		in holonIri : String;
		in turtle : String;
		out graphIri : String;
		action parseIntoGraph;
		then action registerLayer;
		then action refreshMetadata;
	}

	#Process action def <'holonic.client.HolonicDataset.validate_membrane'> ValidateMembrane {
		doc /* Validates the union of a holon's interior graphs against the union of its boundary graphs and returns a MembraneResult. A holon with no boundary triple gets an intact result after collectBoundaries, and the later steps do not run. */
		in holonIri : String;
		action collectInteriors;
		then action collectBoundaries;
		then action selectFocusNodes;
		then action runShacl;
		then action findUntargeted;
		then action classifyHealth;
		then action notifyValidationHooks;
	}

	#Process action def <'FLOW-MEMBRANE'> ValidateRegisteredHolon {
		doc /* The flow of user story US1 of docs/SPEC.md: register a holon, add one or more interiors and a boundary, and validate the membrane. */
		in holonIri : String;
		action addHolon : AddHolon {
			in holonIri = ValidateRegisteredHolon::holonIri;
		}
		then action addInterior : AddInterior[1..*] {
			in holonIri = ValidateRegisteredHolon::holonIri;
		}
		then action addBoundary : AddBoundary {
			in holonIri = ValidateRegisteredHolon::holonIri;
		}
		then action validateMembrane : ValidateMembrane {
			in holonIri = ValidateRegisteredHolon::holonIri;
		}
	}
}
