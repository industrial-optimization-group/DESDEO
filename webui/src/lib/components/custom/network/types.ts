/**
 * Frontend JSON contract for `<NetworkView>`. Independent of the backend's schema: backend
 * responses are mapped onto these shapes (see `NetworkPanel.svelte`).
 */

/** Node categories the component renders distinctly. `deterministic` covers functional/derived
 *  nodes (fixed given their parents, no CPT) as used in influence diagrams. */
export type NetworkNodeKind = 'chance' | 'decision' | 'objective' | 'deterministic';

export interface NetworkNodeModel {
	/** Stable id, unique within the model. Matches the backend symbol/name once one exists. */
	id: string;
	/** Display label. */
	label: string;
	kind: NetworkNodeKind;
	/** Discrete state labels. Absent for `objective` nodes, which carry a scalar utility rather
	 *  than a state space. */
	states?: string[];
	description?: string;
	/** Longer description of each state, aligned with `states`. Snake case, as in the backend's
	 *  `StructureNode`, which this model takes unmapped. */
	state_descriptions?: string[] | null;
	/** For a stationary diagram's slice-0 node that is a decision's previous-step value, that
	 *  decision's id. Snake case, as `state_descriptions`. */
	previous_of?: string | null;
}

export interface NetworkEdgeModel {
	id: string;
	/** `NetworkNodeModel.id` this edge starts from. */
	source: string;
	/** `NetworkNodeModel.id` this edge points to. */
	target: string;
}

export interface NetworkLayoutPosition {
	x: number;
	y: number;
}

export interface NetworkLayoutModel {
	/** Node id -> canvas position. Computed once (elkjs) and persisted with the model —
	 *  re-running layout on every mount destroys spatial memory across method UIs. */
	positions: Record<string, NetworkLayoutPosition>;
	/** Informational only; not used for cache invalidation. */
	computedAt?: string;
}

export interface NetworkModel {
	nodes: NetworkNodeModel[];
	edges: NetworkEdgeModel[];
	/** Absent (or missing entries for some nodes) triggers an automatic one-off elk layout;
	 *  see `computeElkLayout` in `layout.ts`. */
	layout?: NetworkLayoutModel;
	/** What a hypothetical problem assumes; empty (or absent) otherwise. */
	assumptions?: NetworkAssumptions;
}

/** Assumed states of a hypothetical problem's parentless chance nodes and decisions. */
export interface NetworkAssumptions {
	chance: Record<string, string>;
	decisions: Record<string, string>;
}

/** Shapes a method UI or `<NetworkPanel>` binds against when embedding a network. */

/** Whether decision nodes are read-only outputs of a solved policy ('solver') or directly
 *  settable by the DM ('manual'). */
export type DecisionMode = 'solver' | 'manual';

/**
 * Hard evidence: node id -> the state label observed. The backend supports neither soft evidence
 * nor interventions (see `EVIDENCE_MODE_NOTE` in `interaction.ts`).
 */
export type NetworkEvidence = Record<string, string>;

/** Node id -> per-state probability, aligned index-for-index with that node's `states`. A missing
 *  entry (or the whole map being absent) means "no posterior available yet" — e.g. before any
 *  evidence has been set — not "all zero". */
export type NetworkPosteriors = Record<string, number[]>;

/** Decision node id -> the state a solved policy chose for it. */
export type NetworkPolicy = Record<string, string>;

/** Objective node id -> expected utility under the current evidence. Shown on objective nodes,
 *  and passed to the host via `NetworkPanel`'s `onWhatIfResult`. */
export type NetworkUtilities = Record<string, number>;

/** Objective node id -> standard deviation of the utility under the current evidence. Same
 *  keying and delivery as `NetworkUtilities`. */
export type NetworkUtilityStdDevs = Record<string, number>;

/** A `POST /graphical/whatif` response, as `<NetworkPanel>`'s `fetchWhatIf` resolves it. */
export interface WhatIfResult {
	posteriors: NetworkPosteriors;
	policy?: NetworkPolicy;
	utilities?: NetworkUtilities;
	utilityStdDevs?: NetworkUtilityStdDevs;
	/** Decision ids the pins/evidence moved off the followed solution's path. Utilities are empty
	 *  when this is non-empty. */
	offPolicyDecisions?: string[];
	/** With a followed solution: decision id -> per-state probability under its policy, in the
	 *  decision's own `states` order. Only for followed decisions that aren't off-policy. */
	decisionPosteriors?: NetworkPosteriors;
	/** Stationary diagrams only; `null` or absent for single-slice ones. */
	stationary?: StationaryWhatIfInfo | null;
}

/** What a delivered `WhatIfResult` was computed for, as `<NetworkPanel>`'s `onWhatIfResult`
 *  reports it. */
export interface WhatIfContext {
	/** The chance and decision evidence sent with the request. */
	evidence: NetworkEvidence;
	/** The followed solution, or `null` for none. */
	solution: NetworkSolutionRef | null;
}

/** Which kind of diagram a network shows: a single-slice influence diagram, or a stationary
 *  2TBN solved as an LP, whose decisions follow a randomised policy. */
export type NetworkKind = 'graphical' | 'stationary';

/** The stationary part of a what-if result. */
export interface StationaryWhatIfInfo {
	/** Objective symbol -> the policy's unconditional per-step value. */
	objectives: Record<string, number>;
	/** Atemporal decision id -> the policy's arrival share per state, in `states` order. */
	arrivalShares: Record<string, number[]>;
	discount: number;
}

/**
 * Which solved solution to decode a policy from (via `POST /graphical/{id}/policy`), as opposed
 * to `WhatIfResult.policy`, which comes from live inference. `variableValues` may contain scalars
 * (e.g. a `RiskMeasure`'s `eta`).
 */
export type NetworkPolicySource =
	| { variableValues: Record<string, number[] | number> }
	| { solutionId: number };

/** A solved solution stored in a method state, e.g. a CUMULUS `SolutionReferenceResponseLite`.
 *  Sent to `POST /graphical/whatif` as `solution`, so unpinned decisions follow its policy. */
export interface NetworkSolutionRef {
	stateId: number;
	solutionIndex: number;
}

/** A named evidence set saved server-side, usable as a comparison baseline (see `NetworkPanel`'s
 *  `loadEvidenceSetAsBaseline`) and shareable by `id`. */
export interface NetworkEvidenceSet {
	id: number;
	problemId: number;
	name: string;
	evidence: NetworkEvidence;
	createdAt: string;
}
