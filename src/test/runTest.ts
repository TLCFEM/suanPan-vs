import * as path from 'path';

import { runTests } from '@vscode/test-electron';

runTests({
    extensionDevelopmentPath: path.resolve(__dirname, '../..'),
    extensionTestsPath: path.resolve(__dirname, 'suite/index'),
    vscodeExecutablePath: process.env.VSCODE_EXECUTABLE_PATH,
    launchArgs: ['--disable-extensions', '--disable-gpu'],
}).catch(error => {
    console.error('Failed to run tests', error);
    process.exitCode = 1;
});
