# Change Log

## Unreleased

- Index type aliases and section designations per database. Share document references between diagnostics and navigation and include the selected occurrence in Find All References.
- Defer Python command schema construction and expose family classes through explicit export lists.
- Validate mutable model pools before export. Python mass elements now require `dof_tags` and share the element tag namespace. Integer lists reject fractional values.
- Preserve analysis folder ownership on preparation failures and reject identical input and output paths.
- Sync with suanPan 4.4.1 (1d88defa), including the C3D20/C3D8/GCMQ integration defaults, cell coordinate inputs for Cell2D/Cell3D/Cell3DOS and y/z eccentricity field names, plus completion and diagnostics for reset targets.
- Pass model paths as literal arguments and preserve nested paths in container runs.
- Restrict Python cleanup to the analysis folder and refuse to overwrite input files.
- Refresh diagnostics after settings changes and test the extension core and Python package before packaging.

1. sync the command database and Python classes with suanPan 4.3.1, including the adjusted `EU2DA`/`EU3DA`/`NZ2DA`/`NZ3DA`/`US2DA`/`US3DA`/`US2DAC`/`US3DAC` section registries,
2. read coded-section designations from the C++ `TokenRegistry<vec>` tables so completion, hover and diagnostics cover every accepted shape, including the adjusted registries,
3. fix the Python exporters to emit the command word (`section EU2D IPE300 9 ...`) and to place a designation between the keyword and the tag,
4. harden the shared C++ registry reader against signatures and braces in comments and string literals, and add duplicate-keyword validation to the database generator,
5. tolerate UTF-8 BOMs and report dangling continuations that contain no partial token, and keep the language grammar in sync with the registry (missing `DC3D4M`/`DCP4M`/`ExpHoffman`/`NonlocalIsotropicElastic3D`, the `LeeElementalNewmark` spelling and the logic converger aliases),
6. drop the removed `QuadraticFEAST` keyword from the database, grammar, Python API and tests, and align `FEAST` with the four-argument C++ handler,
7. derive command categories, legacy type keywords, coded-section designation tables and snippet discovery from the C++ source instead of hardcoded tables,
8. share the positional exporter across generated families, derive editor metadata from the database, and remove duplicated and dead code,
9. sync the command database with suanPan 4.4.0 and read first-level commands from the static `TokenRegistry` in `process_command()` instead of the removed `is_equal` chain,
10. add the `JP` element coloring algorithm to the `set color_model` snippet and grammar,
11. sync with suanPan 4.4.1 and add the `UniformDisp`/`GroupUniformDisp` constraints (aliases `UniformDisplacement`/`GroupUniformDisplacement`) to the database, grammar, snippets and Python API.

## v0.2.1

1. allow customising the container runtime executable, so `podman`, `nerdctl` and other Docker-compatible runtimes can be used instead of `docker`.

## v0.2.0

1. generate the command database directly from the suanPan parser,
2. context aware completion for commands, types, section designations, `set` properties, tags and boolean values,
3. hover documentation for commands, types, arguments and referenced tags,
4. signature help,
5. diagnostics for unknown commands, unknown types, undefined references and dangling continuations,
6. document outline, go to definition, find references and folding,
7. command palette helpers and an editor title run button,
8. migrate to the ESLint flat configuration format.

## v0.1.0

1. initial release
