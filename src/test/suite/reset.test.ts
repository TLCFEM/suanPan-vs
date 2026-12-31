import * as assert from 'assert';
import { remainingTargets, resetTarget } from '../../core/reset';

suite('reset', () => {
    test('accepts both counter spellings and any combination', () => {
        assert.deepStrictEqual(remainingTargets([]), ['model', 'warnings', 'errors']);
        assert.deepStrictEqual(remainingTargets(['Warning', 'ERRORS']), ['model']);
        assert.deepStrictEqual(remainingTargets(['model', 'warnings', 'error']), []);
        assert.strictEqual(resetTarget('models'), undefined);
    });
});
