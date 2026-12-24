# Scientific visualization in X3D: where it stands and where we take it

24 December 2026. "Measured" means we ran it. "Read" means it comes from a linked page or our repositories' own records. "Proposed" means nobody has built it yet.

## In short

X3D can already hold most of what science wants to show: surfaces, lines, points, volumes, maps, human bodies, and the metadata that says where the numbers came from. What it lacks is a dependable road from the tools scientists use, and proof that nothing changed on the way.

That road is what we are building. Nine scientific scenes have gone from Blender to X3D and back. Eight are shapes, with the largest error under one part in a million of the scene's size. The ninth is a true volume, a whole human cell, and all 12,281,055 of its voxels came back unchanged. A curator agent is written to keep finding and rebuilding the best new work. Next come researchers' own data, larger data, and a second scientist checking the claims.

## 1. The standard and the browsers

| Area | State today | Basis |
|---|---|---|
| X3D 4.0 | International standard, ISO/IEC 19775-1:2023, with physically based materials | [Web3D progress page](https://www.web3d.org/x3d/progress) |
| X3D 4.1 | Draft. EnvironmentLight and Tangent are under consideration | same page |
| File encodings | The XML, Classic and binary encodings for 4.0 are in review. JSON is still in design | same page |
| Large maps | X3DOM is being extended to stream terrain and city data through a Cesium grant | [Web3D newsletter, summer 2026](https://www.web3d.org/featured-story/web3d-consortium-summer-2026-newsletter) |
| Volumes | In the standard. X_ITE supports all 13 volume nodes, and our WebGPU bridge draws ten of them | read, x3d.loom batch 43 |
| Gaussian splats | X_ITE ships its own component. We found no standard X3D 4.0 node | read in X_ITE 16.7.1 |
| Science focus | The summer newsletter does not mention scientific or medical visualization | read |

Blender is where much of the new work appears. [Molecular Nodes](https://extensions.blender.org/add-ons/molecularnodes/), [Microscopy Nodes](https://aafkegros.github.io/MicroscopyNodes/overview), [Bioxel Nodes](https://extensions.blender.org/add-ons/bioxelnodes/) and [SciBlend](https://extensions.blender.org/add-ons/sciblend/) bring in proteins, microscope stacks, medical scans and simulations. SciBlend is the only one we found that lists X3D as an input.

## 2. What we have

**Studies in x3d.STEM.** Kerr 2, Turing Garden, Electron Cloud, Chirp, Living Heart, Vortex Sound, OBrian and Research Loom. Each is checked against an exact or published result. All but Kerr 2 and Research Loom are on the public site.

**Research Loom.** All its code, tests, documents and evidence are merged: 104 of the archive's 275 files are identical in the repository. The computed data and exports, 170 files, were left out on purpose. A page that includes them now runs here, and it is not published yet.

**The SciVis bench.** New and not merged yet.

| Scene | Source | How we know |
|---|---|---|
| The compass inside a fly | 46 neurons, Janelia hemibrain | a neuron's label in one region predicts its place in another to 7° |
| A gene therapy virus | Protein Data Bank 1LP3 | 60 copies close into one symmetric shell, 29.2 nm across |
| Hurricane Harvey's landfall | 33 raw NOAA radar scans | the eye is 2.6 km from the National Hurricane Center's position |
| A bridge that finds its shape | our solver | forces balance to 2 parts in 10 billion, and it is 41 times stiffer than the same material spread evenly |
| Linked circles | our mathematics | every pair tested links exactly once |
| A steady flow with tangled paths | Research Loom | matches the exact curl |
| Two notes on a drum | Research Loom | satisfies the wave equation to rounding error |
| What an average hides | Research Loom | matches an exact identity |
| Inside one immune cell | a human macrophage, Janelia OpenOrganelle | organelle volumes agree with the same labels at half the voxel size, and no mitochondria lie in the nucleus |

**The road in both directions.** A plain export of a Blender file built with geometry nodes kept the 25 copied shapes in our test and silently lost its 200 points and its curve. A new tool, `port.py`, carries copies, points, curves and volumes, reads the result back, and reports the largest error. Volumes cross as volumes: x3d-blender-io now writes any Blender density as X3D VolumeData and reads it back as a density, bit for bit. We read the same file with the readers behind 3D Slicer (ITK) and ParaView (VTK), and they return the same values.

**The curator.** The agent's rules, a catalogue of 19 finds, a scout that ranks new work, and seven tools for any MCP client are written. The scout has not yet run against the live sites.

## 3. What is missing

1. **Volumes cross with one colour rule and no light.** Colour and opacity follow the density. Shaded volumes, and several fields mixed along one ray, are still ahead. A browser draws overlapping fields one after the other.
2. **Volume colours fail validation.** The 4.0 XML schema rejects a colour-table field that X_ITE needs. OBrian hit this in every volume.
3. **Volume pictures depend on the browser.** X_ITE stacks a fixed number of slices, so density on screen changes with the quality setting.
4. **Node shaders do not cross.** Colour stored on points does. A look that exists only in a Blender shader does not.
5. **Researchers cannot yet bring their own file** and leave with a checked scene.
6. **Nothing has been timed on a real graphics card**, and no outside scientist has reviewed the studies.

## 4. The vision

**Any scientific scene, open in a browser, with its evidence inside.** A researcher drops in a file. Out comes an X3D world that a colleague can turn, question, cite and take back into Blender or ParaView. A pupil and a professor open the same case and see the same numbers, explained differently.

Three commitments make that different from a beautiful render:

- **The data travels with the picture.** Source, licence, units and checks live in the X3D file.
- **Every drawing choice is named.** If height is stretched or a gap is blended, the file says so.
- **Every trip is measured.** A transfer without a number is not finished.

## 5. Plan (proposed)

| Step | What we build | Done when |
|---|---|---|
| **1. Publish** | Merge the SciVis bench and native volumes, put the nine scenes and Research Loom on the public site, and add the STEM segment to the reel | the links open and every scene draws |
| **2. Native volumes** | **Built.** Still to do: report the schema problem to Web3D, and light inside volumes | met: a density grid returns with every value unchanged |
| **3. Microscope to browser** | **Built** from public label data. Still to do: read any OME-Zarr image directly | met for the cell: its voxel spacing arrives exactly |
| **4. Bring your own data** | One page that takes a VTK, NetCDF, PDB or Blender file and returns X3D with a report | three researchers outside this project succeed without help |
| **5. Joint test with SciBlend and ParaView** | The same dataset through three tools, compared point by point | the results are public, including the failures |
| **6. Big data** | Tiled and streamed scenes, reduced where the data lives | a dataset over 10 GB opens in a browser within 10 seconds on a named machine |
| **7. A science profile for X3D** | A short proposal for units, uncertainty, colour tables and data origin | a second browser or tool reads it correctly |

Running through all of it, the curator looks for new work each week and rebuilds at most one piece at a time, only when the data is public and something independent can check it.

## 6. The next three scenes

- **A storm you can look through**: Hurricane Harvey as the full 3D radar volume, all heights at once.
- **The oldest light in the universe**, the Planck sky map on a sphere, after [Cosmology with Geometry Nodes](https://www.blender.org/user-stories/cosmology-with-geometry-nodes/).
- **A bone under load**, after [BFEX](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11884921/), beside the bridge that found its own shape.

## 7. What to do first

Step 1, then step 4. Publishing gives the reel something people can touch, and with native volumes in place the same page can take medicine, microscopy, weather and cosmology from the people who do the work.
