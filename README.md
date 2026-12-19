# VGGT Point Cloud Tools

**English** · [繁體中文](README.zh-TW.md) · [Alignment stability tests](#alignment-stability-tests)

Reconstruct a colored point cloud from overlapping views with VGGT. Compare five alignment methods using gravity estimates from GeoCalib and planes fitted with RANSAC, then test their stability under controlled perturbations.

Already have a point cloud and GeoCalib parameters? Skip to [Compare five alignment methods](#compare-five-alignment-methods).

<!-- alignment-overview -->
## How the five methods differ

**A · Camera frame.** Map image up to +Z. A tilted camera leaves the room tilted, providing a baseline for the other methods.

**B · Gravity.** GeoCalib estimates up from the first frame. Rotating that direction to +Z works even when the floor is hidden. An error in that frame affects the entire cloud.

**C · Plane fitting.** Starting from A, RANSAC searches the lower region for a support plane. SVD refines the normal using the inliers. A large table can still be mistaken for the floor.

**D · Gravity followed by plane fitting.** Start from B so candidate surfaces are already roughly level. A reliable plane can correct a biased gravity estimate. If fitting fails, D has no output.

**E · Conditional correction.** Keep D only when the plane passes the checks and the extra rotation is at most 5° by default. Otherwise use B. The fallback preserves an output but can discard a useful correction.

![Pass counts for all five methods across three scenes](docs/alignment-summary.svg)

With gravity offsets, D passed 41 of 48 trials and E passed 27. The chart pools the three scenes in the results table below, counting failed fits as failures. The Living Room label is inferred. The 2° threshold measures repeatability relative to each method’s own baseline. Absolute accuracy needs an independent vertical reference.

[VGGT source and license notes](docs/vggt-source.md)
<!-- /alignment-overview -->

## Project structure

The pipeline uses [VGGT](https://github.com/facebookresearch/vggt) for reconstruction on Apple Silicon and [GeoCalib](https://github.com/cvg/GeoCalib) to estimate the vertical direction from the first image. Keep the upstream VGGT package, dependencies, and license files alongside the scripts below.

| Script | Purpose |
| --- | --- |
| `room_ui.py` | Interactive viewer and scale calibration |
| `run_paths.py` | Per-run output paths |
| `run_vggt.py` | Run VGGT with PyTorch MPS and save the point cloud and image order |
| `run_geocalib.py` | Estimate gravity from the first image used for reconstruction |
| `run_ransac.py` | Fit a plane to the point cloud using RANSAC |
| `run_all.py` | Compare methods A–E using an existing PLY file and gravity estimate |
| `rotation.py` | Rotate a cloud and export aligned clouds and previews |
| `evaluate.py stability` | Measure recovery across roll and pitch perturbations |
| `evaluate.py gravity` | Test B, D and E with a fixed cloud and perturbed gravity |

## Installation

The full reconstruction workflow targets Macs with MPS support. Install Git and use Python 3.11. The first run needs internet access to download model weights.

```bash
git clone https://github.com/jenny870604/vggt-pointcloud-tools.git
cd vggt-pointcloud-tools
python -m pip install -r requirements.txt
python -m pip check
```

## Dataset

This project uses three indoor scenes from [ETH3D](https://www.eth3d.net/datasets).

- Lecture Room (`lecture_room`)
- Living Room (`living_room`)
- Lounge (`lounge`)

## Quick start

Process one scene at a time. Create `my_images/` in the project root. Add at least two overlapping views of the same scene in JPG, JPEG, or PNG format. Files are sorted by name, so use names such as `001.jpg` and `002.jpg`. Start with `MAX_IMAGES = 5` and `LONG_SIDE = 280` in `run_vggt.py`, then adjust them to fit available memory.

### Interactive viewer

```bash
python room_ui.py
```

1. The viewer starts with a synthetic scene. Reconstruct the images in `my_images/` or open an existing `outputs/RUN_ID/` folder. Each run gets a timestamp as its ID.
2. Opening a run loads its latest A–E comparison. You can also open a specific comparison folder. Select a cloud before calibrating its scale.
3. Enter the measured dimensions in centimeters. Select points in the cloud and apply them, or open a matching `frames/frame_*.npz` file to select points in an image.

| Calibration | Example input | Selection order |
| --- | --- | --- |
| Two points | Desk width of 120 cm | Select both ends of the measured edge |
| Four points | Desktop measuring 120 × 60 cm | Follow the perimeter, with 1→2 as length and 2→3 as width |

Confirm the scale and pick two points on another object to see the 3D distance, horizontal distance and height difference. Recalibrate after switching clouds. Check accuracy using a separate known length.

### Command line

Run the commands in order. GeoCalib reads the first image filename from `prediction.npz`. Keep the files in `my_images/` unchanged until calibration finishes.

```bash
python run_vggt.py
python run_geocalib.py
python run_all.py
```

For a standalone plane fitting test, run `python run_ransac.py` after reconstruction.

## Compare five alignment methods

`run_all.py` operates on the point cloud and first-image gravity estimate from the same reconstruction. It skips model inference.

| Group | Method | How it determines the vertical direction |
| --- | --- | --- |
| A | VGGT baseline | Remap the camera axes so image up becomes +Z |
| B | GeoCalib | Align the scene using the gravity estimate from the first image |
| C | RANSAC + SVD | Find a support plane in the lower part of A and refine its normal with SVD |
| D | GeoCalib + RANSAC + SVD | Apply the same plane fitting procedure to B |
| E | Adaptive selection | Use D if its plane passes the reliability checks and the additional rotation is at most 5°. Otherwise keep B |

### Compare an existing reconstruction

If both files are in the same run directory, replace `RUN_ID` with its name. Otherwise, supply the two paths separately.

```bash
python run_all.py --ply outputs/RUN_ID/point_cloud.ply \
  --params outputs/RUN_ID/geocalib_params.npz \
  --tol 0.025 --max-angle 5
```

With no arguments, `run_all.py` uses the most recent reconstruction and its matching gravity file. Explicit input pairs default to `outputs/external/alignment/`.

- `--tol` sets the point-to-plane distance tolerance as a fraction of scene scale. The default is 0.012 (1.2%). The example overrides it with 0.025 (2.5%).
- `--max-angle` sets the largest additional rotation E will accept. The 5° default is experimental and has not been validated against independent gravity measurements.
- `--no-ply` skips point cloud export while retaining plots, matrices, and the CSV.

Standalone comparisons go to `outputs/RUN_ID/alignment/<timestamp>/`. Open `comparison.png` for front, side, and top views. The front view shows only points in front of the original camera. Orange dashed lines mark the fitted plane, which may be a tabletop or another surface.

`results.csv` records the status of each method, the proposed rotation, and the reason for group E’s decision. **The proposed rotation measures how far RANSAC would turn the scene. Residual tilt measures how far a reference surface remains from horizontal.** If C or D fails, the script records the reason and continues with the other methods.

## Alignment stability tests

Start with matching `A.ply` and `B.ply` files from one comparison. Preserve point order and keep `rotation.py`, `evaluate.py` and `run_paths.py` in the project root. If you used `--no-ply`, rerun the comparison with point cloud export enabled.

Set `SCENE` to the folder containing both files. Without `--folder`, the scripts select the pair with the most recently modified B.ply under `outputs/`. Specify the path when switching scenes.

```bash
python -m pip install numpy matplotlib plyfile
SCENE="outputs/RUN_ID/alignment/TIMESTAMP"
python rotation.py --folder "$SCENE" --roll 10 --pitch -5
python evaluate.py stability --folder "$SCENE"
python evaluate.py stability --folder "$SCENE" --angles="5,0;10,0;15,0;20,0;25,0;30,0;35,0;40,0;45,0;0,5;0,10;0,15;0,20;0,25;0,30;0,35;0,40;0,45"
python evaluate.py gravity --folder "$SCENE" --angles 1,3,5,10
```

Omit `--roll` and `--pitch` to enter angles interactively. Each run writes the source settings, plots and CSV files to a new `outputs/RUN_ID/experiments/<timestamp>/` folder. The demo also exports PLY files for successful methods.

### Results across three scenes

These tests use `--tol 0.012` (the default for `run_all.py` is 0.012) and `--max-angle 5`. After mapping back to the original frame, a trial passes if the vertical direction stays within 2° of that method’s unperturbed direction. Failed fits count against the success rate. Mean errors include valid outputs only. Cells show passes / trials.

| Scene | Test | A | B | C | D | E |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Lounge | Small | 0/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Lounge | Wide | 0/18 | 18/18 | 7/18 | 18/18 | 18/18 |
| Lounge | Gravity | — | 4/16 | — | 16/16 | 9/16 |
| Lecture Room | Small | 0/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Lecture Room | Wide | 0/18 | 18/18 | 7/18 | 18/18 | 18/18 |
| Lecture Room | Gravity | — | 4/16 | — | 16/16 | 10/16 |
| Living Room | Small | 0/10 | 10/10 | 0/10 | 10/10 | 10/10 |
| Living Room | Wide | 0/18 | 18/18 | 0/18 | 18/18 | 18/18 |
| Living Room | Gravity | — | 4/16 | — | 9/16 | 8/16 |

See `alignment-results.csv` for per-method statistics. The Living Room label was inferred from baseline fits. A dash indicates an untested method.

Rotation trials rotate the cloud and gravity direction together, so B should show near-zero drift. Gravity trials hold the cloud fixed and inject 1°, 3°, 5° and 10° offsets in four directions each. In Living Room, D returned 10 outputs and passed 9 trials. E returned all 16 outputs and passed 8. The fallback improved availability but sometimes discarded a useful correction.

**Scope.** These tests measure directional stability under synthetic perturbations. Without an independent gravity reference, they cannot establish absolute leveling accuracy.

## Outputs

Each `outputs/RUN_ID/` contains `prediction.npz`, `point_cloud.ply` and `frames/`. GeoCalib adds `geocalib_params.npz` and `geocalib_result.png`. Standalone plane tests go in `ransac/`, and rotation and gravity experiments go in `experiments/`.

| Files in `outputs/RUN_ID/alignment/<timestamp>/` | Contents |
| --- | --- |
| `A.ply` through `E.ply` | One cloud per successful method. Failed C or D runs omit that cloud |
| `A_matrix.npy` through `E_matrix.npy` | 4 × 4 transforms from the original cloud to each successful output |
| `comparison.png` and `results.csv` | Three views, proposed rotations, and selection or fallback reasons |

## Limitations

When both a floor and a tabletop are visible, check which surface the algorithm selected. If E falls back to B, the scene is oriented vertically without shifting a support plane to Z = 0. PLY coordinates remain in model units. Scale calibration converts displayed measurements to centimeters and leaves the PLY unchanged.

## Credits and licenses

- [VGGT repository](https://github.com/facebookresearch/vggt) · [VGGT license](LICENSE.txt)
- [GeoCalib repository and license information](https://github.com/cvg/GeoCalib)
- This project loads [facebook/VGGT-1B](https://huggingface.co/facebook/VGGT-1B). Check the checkpoint’s license before using or redistributing the weights.
