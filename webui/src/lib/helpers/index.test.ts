import { describe, expect, it } from 'vitest';
import { formatNumber, getDisplayAccuracy, rangeDecimals } from './index';
import type { ProblemInfo } from '$lib/gen/endpoints/DESDEOFastAPI';

describe('rangeDecimals', () => {
	it('keeps about four significant digits of the span', () => {
		expect(rangeDecimals(0.033342, 0.103214)).toBe(5);
		expect(rangeDecimals(0.0001, 416.49)).toBe(1);
		expect(rangeDecimals(0, 1.384)).toBe(3);
		expect(rangeDecimals(0, 25000)).toBe(0);
		expect(formatNumber(0.033342, rangeDecimals(0.033342, 0.103214))).toBe('0.03334');
	});

	it('falls back to two decimals for an empty or non-finite span', () => {
		expect(rangeDecimals(1, 1)).toBe(2);
		expect(rangeDecimals(0, Infinity)).toBe(2);
	});
});

describe('getDisplayAccuracy', () => {
	it('uses each objective range, and two decimals without one', () => {
		const problem = {
			objectives: [
				{ ideal: 0.033342, nadir: 0.103214 },
				{ ideal: null, nadir: null }
			],
			problem_metadata: null
		} as unknown as ProblemInfo;
		expect(getDisplayAccuracy(problem)).toEqual([5, 2]);
	});
});
