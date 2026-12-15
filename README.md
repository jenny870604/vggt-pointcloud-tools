# VGGT Point Cloud Tools

**English** · [繁體中文](README.zh-TW.md) · [Alignment stability tests](#alignment-stability-tests)

Reconstruct a colored 3D point cloud from overlapping photos of a static scene, compare five ways to level it, and edit individual objects. For example, you can select a figurine on a table, slide it across the XY plane without changing its height, and export the edited scene.

Already have a point cloud and GeoCalib parameters? Skip to [Compare five alignment methods](#compare-five-alignment-methods).

## Project structure

The pipeline uses [VGGT](https://github.com/facebookresearch/vggt) for reconstruction on Apple Silicon and [GeoCalib](https://github.com/cvg/GeoCalib) to estimate the vertical direction from the first image. Keep the upstream VGGT package, dependencies, and license files alongside the scripts below.

| Script | Purpose |
| --- | --- |
| `main.py` | Run reconstruction, estimate gravity, compare alignments, and open the editor |
| `run_vggt.py` | Run VGGT with PyTorch MPS and save the point cloud and image order |
| `run_all.py` | Compare methods A–E using an existing PLY file and gravity estimate |
| `manual_split_move.py` | Select, move, rotate, and export objects interactively |
| `rotation_demo.py` | Rotate a cloud and export aligned clouds and previews |
| `evaluate_stability.py` | Measure recovery across roll and pitch perturbations |
| `evaluate_gravity.py` | Test B, D and E with a fixed cloud and perturbed gravity |

## Installation

The full reconstruction workflow targets Macs with MPS support. Install Git and use Python 3.11 in a virtual environment. The first run needs internet access to download model weights.

```bash
git clone https://github.com/jenny870604/vggt-pointcloud-tools.git
cd vggt-pointcloud-tools
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
```

## Quick start

Create `my_images/` in the project root. Add at least two overlapping views of the same scene in JPG, JPEG, or PNG format. Files are sorted by name, so use names such as `001.jpg` and `002.jpg`. Start with `MAX_IMAGES = 5` and `LONG_SIDE = 280` in `run_vggt.py`, then adjust them to fit available memory.

```bash
python main.py
```

By default, the pipeline compares all five methods and opens group E in the editor. On your first run, try `python main.py --no-editor` to inspect the comparison first. Each run creates a new `runs/<run_id>/` directory and prints the comparison folder path.

| Task | Command |
| --- | --- |
| Use a different image directory | `python main.py --images ./photos` |
| Open group B after comparison | `python main.py --group B` |
| Reuse a reconstruction and estimate gravity again | `python main.py --reuse runs/RUN_ID --images my_images` |
| Reuse both the point cloud and gravity estimate | `python main.py --reuse output_vggt --params output_geocalib/geocalib_params.npz --no-editor` |
| Edit an existing point cloud | `python main.py --edit path/to/E.ply` |

Replace example paths with your own. With `--reuse` alone, keep the original images, `prediction.npz` containing `image_names`, and `point_cloud.ply`. With `--reuse` and `--params`, you only need the point cloud and matching gravity parameters. Run the full pipeline again if you change the first image.

## Compare five alignment methods

`run_all.py` operates on the point cloud and first-image gravity estimate from the same reconstruction. It skips model inference.

| Group | Method | How it determines the vertical direction |
| --- | --- | --- |
| A | VGGT baseline | Remap the camera axes so image up becomes +Z |
| B | GeoCalib | Align the scene using the gravity estimate from the first image |
| C | RANSAC + SVD | Find a support plane in the lower part of A and refine its normal with SVD |
| D | GeoCalib + RANSAC + SVD | Apply the same plane fitting procedure to B |
| E | Adaptive selection | Use D if its plane passes the reliability checks and the additional rotation is at most 5°. Otherwise keep B |

### Run a comparison

If both files are in the same run directory, replace `RUN_ID` with its name. Otherwise, supply the two paths separately.

```bash
python run_all.py --ply runs/RUN_ID/point_cloud.ply \
  --params runs/RUN_ID/geocalib_params.npz \
  --tol 0.025 --max-angle 5
```

Run `python run_all.py` without arguments if your inputs are `output_vggt/point_cloud.ply` and `output_geocalib/geocalib_params.npz`. You can reuse these files while tuning the comparison parameters.

- `--tol` sets the point-to-plane distance tolerance as a fraction of scene scale. The default is 0.025 (2.5%).
- `--max-angle` sets the largest additional rotation E will accept. The 5° default is experimental and has not been validated against independent gravity measurements.
- `--no-ply` skips point cloud export while retaining plots, matrices, and the CSV.
- `--office` estimates ceiling tilt for the original office viewpoint and scale. It selects candidates with camera coordinates satisfying `-Y > 0.90`. A different viewpoint can cause this filter to select the wrong surface.

Standalone comparisons go to `output_compare/<timestamp>/`. Open `comparison.png` for front, side, and top views. The front view shows only points in front of the original camera. Orange dashed lines mark the fitted plane, which may be a tabletop or another surface.

`results.csv` records the status of each method, the proposed rotation, and the reason for group E’s decision. **The proposed rotation measures how far RANSAC would turn the scene. Residual tilt measures how far a reference surface remains from horizontal.** If C or D fails, the script records the reason and continues with the other methods.

### Office case study

Five image orders used the same 26 office photos at 392 × 252 pixels. Assuming a level ceiling, we estimated tilt as the angle between the fitted ceiling normal and the vertical axis. Values are in degrees. Lower is better.

| First view | A | B | C | D | E |
| --- | ---: | ---: | ---: | ---: | ---: |
| Straight ahead | 1.09 | 1.36 | 15.86 | 12.17 | 1.36 |
| Steep upward view | 54.83 | 2.70 | 55.28 | 15.03 | 2.70 |
| Side wall | 1.12 | 1.01 | 2.72 | 6.62 | 1.01 |
| Slight upward view | 19.95 | 1.07 | 13.56 | 12.29 | 1.07 |
| Looking down at the desk | 29.59 | 0.98 | Failed | 11.65 | 0.98 |

For the steep upward view, GeoCalib reduced estimated tilt from 54.83° to 2.70°. Plane fitting then increased it to 15.03°. In all five runs, D proposed more than 5° of additional rotation, so E kept B every time. These results show no advantage for E over GeoCalib alone in this scene.

**Evaluation limits.** We matched images and pixel positions across runs to locate the ceiling region selected in the original view, then fitted a plane to that region. This matching step is separate from `run_all.py`. Some runs also changed the order of the remaining images. The measurements describe leveling in one room without independent gravity ground truth. They do not measure overall reconstruction accuracy.

## Alignment stability tests

Start with matching `A.ply` and `B.ply` files from one comparison. Preserve point order and keep all three evaluation scripts in the project root. If you used `--no-ply`, rerun the comparison with point cloud export enabled.

Set `SCENE` to the folder containing both files. Without `--folder`, the scripts select the pair with the most recently modified B.ply under `output_compare/`. Specify the path when switching scenes.

```bash
python -m pip install numpy matplotlib plyfile
SCENE="output_compare/TIMESTAMP"
python rotation_demo.py --folder "$SCENE" --roll 10 --pitch -5
python evaluate_stability.py --folder "$SCENE"
python evaluate_stability.py --folder "$SCENE" --angles="5,0;10,0;15,0;20,0;25,0;30,0;35,0;40,0;45,0;0,5;0,10;0,15;0,20;0,25;0,30;0,35;0,40;0,45"
python evaluate_gravity.py --folder "$SCENE" --angles 1,3,5,10
```

Omit `--roll` and `--pitch` to enter angles interactively. Each run writes the source settings, plots and CSV files to a new `rotation_results/<timestamp>/` folder. The demo also exports PLY files for successful methods.

### Results across three scenes

These tests use `--tol 0.012` (the default for `run_all.py` is 0.025) and `--max-angle 5`. After mapping back to the original frame, a trial passes if the vertical direction stays within 2° of that method’s unperturbed direction. Failed fits count against the success rate. Mean errors include valid outputs only. Cells show passes / trials.

| Scene | Test | A | B | C | D | E |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Office | Small | 0/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Office | Wide | 0/18 | 18/18 | 7/18 | 18/18 | 18/18 |
| Office | Gravity | — | 4/16 | — | 16/16 | 9/16 |
| Lecture Room | Small | 0/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Lecture Room | Wide | 0/18 | 18/18 | 7/18 | 18/18 | 18/18 |
| Lecture Room | Gravity | — | 4/16 | — | 16/16 | 10/16 |
| Living Room | Small | 0/10 | 10/10 | 0/10 | 10/10 | 10/10 |
| Living Room | Wide | 0/18 | 18/18 | 0/18 | 18/18 | 18/18 |
| Living Room | Gravity | — | 4/16 | — | 9/16 | 8/16 |

[Download the results CSV](docs/alignment-results.csv). Office and Living Room labels were inferred from baseline fits. A dash indicates an untested method.

Rotation trials rotate the cloud and gravity direction together, so B should show near-zero drift. Gravity trials hold the cloud fixed and inject 1°, 3°, 5° and 10° offsets in four directions each. In Living Room, D returned 10 outputs and passed 9 trials. E returned all 16 outputs and passed 8. The fallback improved availability but sometimes discarded a useful correction.

**Scope.** These tests measure directional stability under synthetic perturbations. The office case study above estimates tilt using a ceiling. Neither experiment has independent gravity ground truth.

## Select and edit objects

1. Draw a **Rectangle** or **Polygon** around an object. Switch between XY, XZ, and YZ views. Use **Intersect** to exclude background points and **Subtract** to remove unwanted points.
2. Enter a name and click **Add object**. The editor temporarily hides that object so you can select others.
3. Click **Move** to show the full scene. Use **Next object** to switch objects. Orange highlights the active object.
4. Translate along X, Y, or Z, or click **Turn** to rotate 5° around Z. Use **Undo move** to reverse a change or **Select** to resume selection.
5. Click **Export all** to save individual objects, the remaining points, and the full edited scene.

## Outputs

A full `main.py` run saves `point_cloud.ply`, `prediction.npz`, and `geocalib_params.npz` in `runs/<run_id>/`. When reusing a reconstruction, its original files stay in the source directory.

| Files in `compare/<timestamp>/` | Contents |
| --- | --- |
| `A.ply` through `E.ply` | One cloud per successful method. Failed C or D runs omit that cloud |
| `A_matrix.npy` through `E_matrix.npy` | 4 × 4 transforms from the original cloud to each successful output |
| `comparison.png` and `results.csv` | Three views, proposed rotations, and selection or fallback reasons |

The editor saves the complete scene under `manual_split_results/<export_id>/scene_edited.ply` alongside the selected PLY file.

## Limitations

When both a floor and a tabletop are visible, check which surface the algorithm selected. If E falls back to B, the scene is oriented vertically without shifting a support plane to Z = 0. Coordinates are in model units. Moving objects may expose holes where the original cameras could not see behind them.

## Credits and licenses

- [VGGT repository](https://github.com/facebookresearch/vggt) · [VGGT license](LICENSE.txt)
- [GeoCalib repository and license information](https://github.com/cvg/GeoCalib)
- This project loads [facebook/VGGT-1B](https://huggingface.co/facebook/VGGT-1B). Check the checkpoint’s license before using or redistributing the weights.
