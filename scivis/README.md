# SciVis bench

Nine pieces of science built in Blender, carried to X3D 4.0 and back, with the checks that say how we know. Beside them: the curator, an agent that looks for new scientific work in Blender and rebuilds what is worth owning.

| Piece | Data | Checked against |
|---|---|---|
| Compass inside a fly | 46 neurons, Janelia hemibrain v1.2, CC BY 4.0 | the label a neuron carries in one brain region predicts its place in another |
| Virus that carries gene therapy | PDB 1LP3, CC0 | 60 rotations that close as a group, and the known size |
| Hurricane Harvey comes ashore | 33 raw NOAA radar scans, public domain | the National Hurricane Center's position |
| Bridge that finds its own shape | computed here | force balance, and work done against energy stored |
| Every circle links every other | computed here | Gauss linking number |
| A still current, a tangled path | Research Loom, Flow | exact divergence and curl |
| Two notes on one drum | Research Loom, Resonance | the wave equation, and the published bank |
| Inside one immune cell | a whole human macrophage, FIB-SEM, Janelia, CC BY 4.0 | the same organelles at half the voxel size, and no mitochondria inside the nucleus |
| What an average hides | Research Loom, Tensor | exact identity for the mean distance |

## Use it

```bash
pip install bpy==5.3.1 numpy scipy scikit-image lxml pillow        # Python 3.13
export X3D_BLENDER_IO=~/x3d-blender-io                             # a checkout of hagopjay/x3d-blender-io

python scivis/still.py storm 0.7 storm.png                         # one picture
python scivis/cross.py                                             # all pieces to X3D and back, measured
python scivis/port.py model.blend model.x3d                        # any scientific file across, with a report
python scivis/scout.py                                             # what is new, ranked
python -m unittest discover -s scivis/tests
```

`port.py` exists because most science in Blender now lives in geometry nodes. A plain export of such a file loses the points, bare curves and volumes that nodes make. It first turns what Blender evaluated into plain objects, keeps copies as DEF and USE, then writes, reads back and measures. Materials that only a node shader can draw are not carried. Volumes stay volumes: X3D `VolumeData` with every voxel unchanged, compared one by one. `--iso 0.5` writes a surface instead, which a `.glb` needs.

## The curator

In Claude Code: `@scivis-curator find something new and tell me what is worth owning`. Its rules are in [`.claude/agents/scivis-curator.md`](../.claude/agents/scivis-curator.md), and what it knows is in [`atlas.json`](atlas.json). It never runs downloaded add-ons, never copies their source, and never merges.

Any MCP client can use the same bench:

```json
{ "mcpServers": { "x3d-scivis": { "command": "python", "args": ["scivis/mcp.py"], "env": { "X3D_BLENDER_IO": "/path/to/x3d-blender-io" } } } }
```

## Folders

`reduce/` turns raw public data into a small case and refuses to save one with a failed check. `cases/` holds the results. `pieces/` builds and poses the scenes. `cross.py` measures the round trip. `play.py` writes the versions that move. `film.py` renders the reel segment, `page.py` builds the web page in `docs/studies/scivis/v1/`.

Every reducer fetches its own data. `reduce/compass.py` streams a 1.9 GB archive once and keeps the 46 neurons it needs.
