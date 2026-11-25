import type { ProblemInfo } from '$lib/gen/endpoints/DESDEOFastAPI';
import { CLASSIFICATION_TYPES, PREFERENCE_TYPES, SIGNIFICANT_DIGITS } from '$lib/constants';

type ObjectiveInfo = ProblemInfo['objectives'][0];

export function calculateClassification(
	objective: ObjectiveInfo,
	selectedValue: number | undefined,
	currentObjectiveValue: number | undefined = undefined,
	precision = 0.001
): string {
	if (objective.ideal == null || objective.nadir == null) {
		return CLASSIFICATION_TYPES.ChangeFreely;
	}

	const lowerBound = Math.min(objective.ideal, objective.nadir);
	const higherBound = Math.max(objective.ideal, objective.nadir);
	const solutionValue = currentObjectiveValue !== undefined ? currentObjectiveValue : undefined;

	if (selectedValue === undefined || solutionValue === undefined) {
		return CLASSIFICATION_TYPES.ChangeFreely;
	}

	// Check if at bounds
	if (Math.abs(selectedValue - lowerBound) < precision || selectedValue < lowerBound) {
		// At lower bound
		return objective.maximize
			? CLASSIFICATION_TYPES.ChangeFreely
			: CLASSIFICATION_TYPES.ImproveFreely;
	} else if (Math.abs(selectedValue - higherBound) < precision || selectedValue > higherBound) {
		// At upper bound
		return objective.maximize
			? CLASSIFICATION_TYPES.ImproveFreely
			: CLASSIFICATION_TYPES.ChangeFreely;
	} else if (Math.abs(selectedValue - solutionValue) < precision) {
		// At current solution value
		return CLASSIFICATION_TYPES.KeepConstant;
	}

	// Determine if the selected value is better or worse than solution value
	// based on objective's optimization direction
	const isSelectedBetter = objective.maximize
		? selectedValue > solutionValue // For maximization: higher is better
		: selectedValue < solutionValue; // For minimization: lower is better

	return isSelectedBetter ? CLASSIFICATION_TYPES.ImproveUntil : CLASSIFICATION_TYPES.WorsenUntil;
}

export function getObjectiveBounds(objective: ObjectiveInfo) {
	if (objective.ideal == null || objective.nadir == null) {
		return null;
	}
	return {
		min: Math.min(objective.ideal, objective.nadir),
		max: Math.max(objective.ideal, objective.nadir)
	};
}

export function clampValue(value: number, min: number, max: number): number {
	return Math.max(min, Math.min(max, value));
}

/** Toggles `value`'s membership in `set`, returning a new `Set` -- never mutates `set`. Shared so
 *  the "toggle membership, return a new Set" pattern (expandable table rows, flagged/pinned node
 *  ids, etc.) has one implementation instead of each caller inlining its own copy. */
export function toggleSet<T>(set: Set<T>, value: T): Set<T> {
	const next = new Set(set);
	if (next.has(value)) next.delete(value);
	else next.add(value);
	return next;
}

export type PreferenceType = keyof typeof PREFERENCE_TYPES;
export type PreferenceValue = (typeof PREFERENCE_TYPES)[PreferenceType];

export function formatNumber(value: number, digits: number = SIGNIFICANT_DIGITS): string {
	return value.toFixed(digits); // toFixed or toPrecision?
}

/** Decimal places that show about `digits` significant digits of the span between `a` and `b`. */
export function rangeDecimals(a: number, b: number, digits: number = 4): number {
	const span = Math.abs(b - a);
	if (!Number.isFinite(span) || span === 0) return SIGNIFICANT_DIGITS;
	return Math.max(0, digits - 1 - Math.floor(Math.log10(span)));
}

export function formatNumberArray(values: number[], digits: number = SIGNIFICANT_DIGITS): string {
	return values.map((v) => formatNumber(v, digits)).join(', ');
}

/**
 * Gets the display accuracy from problem metadata, or else from each objective's ideal-nadir range
 * (`rangeDecimals`), falling back to SIGNIFICANT_DIGITS for objectives without one.
 * TODO: no problem metadata has a display_accuracy field yet.
 * @param problem The problem to check
 * @returns The display accuracy of each objective, as decimal places for `formatNumber`
 */
export function getDisplayAccuracy(problem: ProblemInfo | null): number[] {
	const DEFAULT_ACCURACY = SIGNIFICANT_DIGITS;

	if (!problem) {
		return [];
	}
	// Without metadata, each objective's ideal-nadir range sets its decimals.
	const fromRanges = () =>
		problem.objectives.map((objective) =>
			objective.ideal != null && objective.nadir != null
				? rangeDecimals(objective.ideal, objective.nadir)
				: DEFAULT_ACCURACY
		);
	if (!problem.problem_metadata) {
		return fromRanges();
	}

	// Check if metadata has display_accuracy field with per-objective accuracies
	// TODO: this does not make sense: I dont know where in the metadata the display accuracy would exist, since it doesn't,
	// and metadata might need to be fetched in http request?
	// Anyway, this is just mocking anyway.
	if ('display_accuracy' in problem.problem_metadata) {
		const displayAccuracy = problem.problem_metadata.display_accuracy;

		// If it's an array, use it (assuming it matches objectives length)
		if (Array.isArray(displayAccuracy)) {
			// Pad with defaults if array is shorter than objectives
			const result = displayAccuracy.slice(0, problem.objectives.length);
			while (result.length < problem.objectives.length) {
				result.push(DEFAULT_ACCURACY);
			}
			return result.map((acc) => (typeof acc === 'number' ? acc : DEFAULT_ACCURACY));
		}

		// If it's a single number, use it for all objectives
		if (typeof displayAccuracy === 'number') {
			return problem.objectives.map(() => displayAccuracy);
		}
	}

	return fromRanges();
}
