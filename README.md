# VGGT Point Cloud Tools

**English** · [繁體中文](README.zh-TW.md) · [Alignment stability tests](#alignment-stability-tests)

Reconstruct a colored point cloud from overlapping views with VGGT. Compare seven alignment methods using gravity estimates from GeoCalib and planes fitted with RANSAC, then test their stability under controlled perturbations.

Already have a point cloud and GeoCalib parameters? Skip to [Compare seven alignment methods](#compare-seven-alignment-methods).

<!-- alignment-overview -->
## How the seven groups differ

**A · Camera frame.** Map image up to +Z. A tilted camera leaves the room tilted, providing a baseline for the other methods.

**B · Gravity.** GeoCalib estimates up from the first frame. Rotating that direction to +Z works even when the floor is hidden. An error in that frame affects the entire cloud.

**C · Plane fitting.** Starting from A, RANSAC searches the lower region for a support plane. SVD refines the normal using the inliers. A large table can still be mistaken for the floor.

**D · Gravity followed by plane fitting.** Start from B so candidate surfaces are already roughly level. A reliable plane can correct a biased gravity estimate. If fitting fails, D has no output.

**E · Conditional correction.** Keep D only when the plane passes the checks and the extra rotation is at most 5° by default. Otherwise use B. The fallback preserves an output but can discard a useful correction.

**C0 and D0 · Ablations.** Each pair shares one winning RANSAC hypothesis. C0 and D0 keep the three-point fit. C and D apply four SVD refits with inlier updates. All fits require the second singular value of the final centered inliers to exceed twice the smallest. C0 and C are fixed controls during gravity perturbations.

`run_all.py` saves candidate statuses, files and selection in `E_candidates.csv`. E chooses only between B and D.

**Four scenes · Seven methods**

![Pass counts by method across four scenes](docs/alignment-summary.svg)

Under gravity offsets, D passed **33/64** trials, D0 **18/64** and E **22/64**. D passed 16/16 in Lecture Room and 3/16 in Classroom.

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
| `evaluate.py gravity` | Test B, C0, C, D0, D and E with a fixed cloud and perturbed gravity |

## Installation

The full reconstruction workflow targets Macs with MPS support. Install Git and use Python 3.11. The first run needs internet access to download model weights.

```bash
git clone https://github.com/jenny870604/vggt-pointcloud-tools.git
cd vggt-pointcloud-tools
python -m pip install -r requirements.txt
python -m pip check
```

## Dataset

Three scenes come from [ETH3D](https://www.eth3d.net/datasets). The fourth is an independently photographed school classroom.

- Lounge (ETH3D · `lounge`)
- Lecture Room (ETH3D · `lecture_room`)
- Living Room (ETH3D · `living_room`)
- Classroom (self-collected · separate from Lecture Room)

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

## Compare seven alignment methods

`run_all.py` operates on the point cloud and first-image gravity estimate from the same reconstruction. It skips model inference.

| Group | Method | How it determines the vertical direction |
| --- | --- | --- |
| A | VGGT baseline | Remap the camera axes so image up becomes +Z |
| B | GeoCalib | Align the scene using the gravity estimate from the first image |
| C0 | A + RANSAC | Keep the winning three-point plane without SVD refinement |
| C | RANSAC + SVD | Find a support plane in the lower part of A and refine its normal with SVD |
| D0 | B + RANSAC | Keep the winning three-point plane without SVD refinement |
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

Start with matching `A.ply` and `B.ply` files from one comparison. Preserve point order and keep `rotation.py`, `evaluate.py`, `alignment_geometry.py` and `run_paths.py` in the project root. If you used `--no-ply`, rerun the comparison with point cloud export enabled.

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

### Results across four scenes

These tests use `--tol 0.012` (the default for `run_all.py` is 0.012) and `--max-angle 5`. After mapping back to the original frame, a trial passes if the vertical direction stays within 2° of that method’s unperturbed direction. Failed fits count against the success rate. Mean errors include valid outputs only. Cells show passes / trials.

The four-scene totals include only the Classroom rerun with a different first image. The earlier reconstruction is retained for context. These two runs do not isolate the effect of the first image.

Small rotations use ten angle pairs. The wide sweep tests each axis separately from 5° to 45° in 5° steps. Both rotate the cloud and gravity together, so B should have near-zero drift. Gravity trials keep the cloud fixed and tilt the estimated up vector by 1°, 3°, 5° or 10° in four directions. A was omitted. C0 and C ignore gravity and serve as fixed controls.

#### Small rotations

| Scene | A | B | C0 | C | D0 | D | E |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Lounge | 0/10 | 10/10 | 8/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Lecture Room | 0/10 | 10/10 | 7/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Living Room | 0/10 | 10/10 | 0/10 | 0/10 | 10/10 | 10/10 | 10/10 |
| Classroom | 0/10 | 10/10 | 0/10 | 0/10 | 10/10 | 10/10 | 10/10 |
| Total | 0/40 | 40/40 | 15/40 | 20/40 | 40/40 | 40/40 | 40/40 |

#### Wide rotations

| Scene | A | B | C0 | C | D0 | D | E |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Lounge | 0/18 | 18/18 | 5/18 | 7/18 | 18/18 | 18/18 | 18/18 |
| Lecture Room | 0/18 | 18/18 | 4/18 | 7/18 | 18/18 | 18/18 | 18/18 |
| Living Room | 0/18 | 18/18 | 0/18 | 0/18 | 18/18 | 18/18 | 18/18 |
| Classroom | 0/18 | 18/18 | 0/18 | 0/18 | 18/18 | 18/18 | 18/18 |
| Total | 0/72 | 72/72 | 9/72 | 14/72 | 72/72 | 72/72 | 72/72 |

#### Gravity offsets

| Scene | A | B | C0 | C | D0 | D | E |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Lounge | — | 4/16 | 16/16 | 16/16 | 6/16 | 13/16 | 8/16 |
| Lecture Room | — | 4/16 | 16/16 | 16/16 | 10/16 | 16/16 | 10/16 |
| Living Room | — | 4/16 | 16/16 | 16/16 | 1/16 | 1/16 | 1/16 |
| Classroom | — | 4/16 | 16/16 | 16/16 | 1/16 | 3/16 | 3/16 |
| Total | — | 16/64 | 64/64 | 64/64 | 18/64 | 33/64 | 22/64 |

#### Baseline plane corrections (degrees)

| Scene | C0 | C | D0 | D | E choice |
| --- | --- | --- | --- | --- | --- |
| Lounge | 12.7014 | 10.5889 | 2.7758 | 1.6462 | D |
| Lecture Room | 14.3171 | 12.7064 | 4.7939 | 1.8235 | D |
| Living Room | 4.833 | 3.8077 | 3.7202 | 3.8792 | D |
| Classroom | 1.8881 | 1.6409 | 2.5293 | 1.3111 | D |

C0 and C correct A. D0 and D correct B. These angles describe the requested correction, not the remaining tilt.

#### What changed across scenes

- **SVD refinement.** Under gravity offsets, D improved on D0 by 15 passes overall. In Living Room both passed 1/16. D produced no plane in five trials and exceeded 2° in ten others.
- **Classroom reruns.** Previously C0 failed its reliability check and C had too few inliers. Both now have baselines. C proposed a 1.6409° correction and D proposed 1.3111°. E selected D. These corrections do not measure absolute accuracy.
- **Joint rotations.** In Classroom, C returned no valid plane in 28 trials. D passed all 28. The sole valid C0 fit drifted 3.63°, above the 2° threshold.
- **Gravity offsets.** Classroom D passed 3/16, down from 5/16 previously. All three valid outputs passed and 13 fits failed. E selected D once and B 15 times (13 failed fits, two corrections above 5°). C0 and C ignore gravity and remain fixed in this test.

These trials measure repeatability relative to each method’s original direction. Absolute leveling accuracy requires an independent vertical reference.

[Summary](alignment-results.csv) · [Trials](docs/alignment-trials.csv) · [Baseline corrections](docs/alignment-baselines.csv)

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
