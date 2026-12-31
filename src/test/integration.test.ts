import * as assert from 'assert';
import * as vscode from 'vscode';

suite('VS Code providers', () => {
    suiteSetup(async () => {
        await vscode.extensions.getExtension('tlc.suanpan')!.activate();
    });

    test('completes remaining reset targets', async () => {
        const document = await vscode.workspace.openTextDocument({
            language: 'suanPan', content: 'reset warnings ',
        });
        const result = await vscode.commands.executeCommand<vscode.CompletionList>(
            'vscode.executeCompletionItemProvider', document.uri, document.lineAt(0).range.end
        );
        const labels = result.items.map(item => item.label);
        assert.ok(labels.includes('model') && labels.includes('errors'));
        assert.ok(!labels.includes('warnings'));
    });

    test('navigates to masses through the element pool', async () => {
        const document = await vscode.workspace.openTextDocument({
            language: 'suanPan', content: 'mass 7 3 10 1 2\npeek element 7\npeek element 7',
        });
        const position = new vscode.Position(1, 13);
        const definitions = await vscode.commands.executeCommand<vscode.Location[]>(
            'vscode.executeDefinitionProvider', document.uri, position
        );
        assert.deepStrictEqual(definitions.map(d => d.range.start.line), [0]);
        const references = await vscode.commands.executeCommand<vscode.Location[]>(
            'vscode.executeReferenceProvider', document.uri, position
        );
        assert.deepStrictEqual(references.map(r => r.range.start.line).sort(), [0, 1, 2]);
    });
});
