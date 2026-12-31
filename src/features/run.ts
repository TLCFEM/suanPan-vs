import * as os from 'os';
import * as path from 'path';
import * as vscode from 'vscode';

import { buildLaunch } from '../core/launch';

function configuration() {
    return vscode.workspace.getConfiguration('suanpan');
}

async function ensureExecutablePath(): Promise<void> {
    const config = configuration();
    if (config.get<boolean>('docker')) return;
    if ((config.get<string>('path') ?? '') !== '') return;

    const selection = await vscode.window.showInformationMessage(
        'suanPan executable path is not set. Do you want to set it now?',
        'Yes',
        'No'
    );
    if (selection !== 'Yes') return;

    const files = await vscode.window.showOpenDialog({
        canSelectFiles: true,
        canSelectFolders: false,
        canSelectMany: false,
        title: 'Select suanPan executable',
    });
    if (files?.[0]) {
        await config.update('path', files[0].fsPath, vscode.ConfigurationTarget.Global);
    }
}

/** Ask for the executable path on first use. */
export function registerSetup(context: vscode.ExtensionContext): void {
    context.subscriptions.push(
        vscode.commands.registerCommand('suanpan.setPath', async () => {
            const files = await vscode.window.showOpenDialog({
                canSelectFiles: true,
                canSelectFolders: false,
                canSelectMany: false,
                title: 'Select suanPan executable',
            });
            if (files?.[0]) {
                await configuration().update(
                    'path',
                    files[0].fsPath,
                    vscode.ConfigurationTarget.Global
                );
                vscode.window.showInformationMessage(`suanPan executable: ${files[0].fsPath}`);
            }
        })
    );

    void ensureExecutablePath();
}

/** Register the `suanpan.run` command. */
export function registerRun(context: vscode.ExtensionContext): void {
    context.subscriptions.push(
        vscode.commands.registerCommand('suanpan.run', async () => {
            const editor = vscode.window.activeTextEditor;
            if (!editor) return;
            if (!vscode.workspace.isTrusted) {
                vscode.window.showErrorMessage('Trust this workspace before running suanPan.');
                return;
            }

            const saved = await editor.document.save();
            if (!saved) return;

            const modelFile = editor.document.fileName;
            const config = configuration();

            const color = config.get<boolean>('color');
            const verbose = config.get<boolean>('verbose');
            const docker = config.get<boolean>('docker');
            const container = (config.get<string>('container') || 'docker').trim() || 'docker';
            const image = config.get<string>('image') || 'tlcfem/suanpan';
            const workingDirectory =
                config.get<string>('directory') || path.dirname(modelFile);

            let cpus = config.get<number>('cpus') || 0;
            const available = os.availableParallelism();
            if (cpus <= 0 || cpus > available) cpus = available;

            if (!docker && !config.get<string>('path')) await ensureExecutablePath();
            const executable = configuration().get<string>('path') || '';
            if (!docker && !executable) return;

            const flags: string[] = [];
            if (!color) flags.push('-nc');
            if (verbose) flags.push('-vb');

            let launch;
            try {
                launch = buildLaunch(modelFile, workingDirectory, executable, flags,
                    docker ? { runtime: container, image, cpus } : undefined);
            } catch (error) {
                vscode.window.showErrorMessage(String(error));
                return;
            }

            const task = new vscode.Task(
                { type: 'process' },
                vscode.TaskScope.Workspace,
                path.basename(modelFile),
                'suanPan',
                new vscode.ProcessExecution(launch.executable, launch.args, { cwd: launch.cwd })
            );

            await vscode.tasks.executeTask(task);
        })
    );
}
