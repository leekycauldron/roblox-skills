# Rojo projects

Source lives on disk, so:

- **Static analysis** runs straight on the tree: `python scripts/script_audit.py src/` and, for Guard mode, `--diff-base origin/main`.
- **Optimizations** are edits to the files on disk; Rojo syncs them into Studio. Do not also edit the same scripts through `multi_edit`, or the next sync will overwrite them.
- **PerfKit** can be installed either through the bridge (it lands in `ReplicatedStorage.__PerfKit`, which Rojo leaves alone if the project does not manage that path), or as part of the project while profiling:

```bash
python scripts/bundle.py rojo perf-out/rojo
```

Merge `perf-out/rojo/perfkit.project.fragment.json` into the project file under `ReplicatedStorage`:

```json
"ReplicatedStorage": {
  "__PerfKit": { "$path": "perf-out/rojo/__PerfKit" }
}
```

The generated folder contains `HostServer.server.luau` and `HostClient.client.luau` with `.meta.json` files setting `RunContext`, and `init.meta.json` setting the `PerfKitTemp` attribute. Remove the fragment and the folder when profiling is finished, and never commit them to the game's main branch.

- **Build identity** for benchmarks: pass `build = "git:<short sha>"` so result files can be matched to commits.
