import * as assert from 'assert';
import * as path from 'path';
import { buildLaunch } from '../../core/launch';

suite('model launch', () => {
    const root = path.resolve('project folder');
    const model = path.join(root, 'inputs', 'a $b & c.sup');
    const container = { runtime: 'podman', image: 'tlcfem/suanpan', cpus: 2 };

    test('passes paths as literal arguments', () => {
        assert.deepStrictEqual(buildLaunch(model, '..', 'my app', ['-nc']), {
            executable: 'my app', cwd: root, args: ['-nc', '-f', model],
        });
    });

    test('keeps the path relative to the mounted directory', () => {
        const launch = buildLaunch(model, root, '', ['-vb'], container);
        assert.strictEqual(launch.executable, 'podman');
        assert.deepStrictEqual(launch.args, [
            'run', '--rm', '--cpus=2', '-v', root + ':/dirty', '-w', '/dirty',
            container.image, 'sp', '-vb', '-f', '/dirty/inputs/a $b & c.sup',
        ]);
    });

    test('rejects inaccessible models and malformed image settings', () => {
        assert.throws(() => buildLaunch(model, root + '2', '', [], container), /inside/);
        assert.throws(() => buildLaunch(model, root, '', [], { ...container, image: '-x' }), /image/);
    });
});
