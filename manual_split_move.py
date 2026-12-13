"""Select points, Add object, Move, then Export all. PLY in Z-up coordinates."""
import argparse
from pathlib import Path
from datetime import datetime
import uuid
import json
import sys
import re
import unicodedata


def region_selection(projected, vertices):
    """Polygon mask, applied to ALL points (not the display sample)."""
    import numpy as np
    from matplotlib.path import Path as PolygonPath
    vertices = np.asarray(vertices, dtype=float)
    if len(vertices) < 3:
        return np.zeros(len(projected), dtype=bool)
    return PolygonPath(vertices).contains_points(projected, radius=1e-12)


def combine_selection(old, region, mode):
    if mode == 'Replace':
        return region.copy()
    if mode == 'Add':
        return old | region
    if mode == 'Subtract':
        return old & ~region
    if mode == 'Intersect':
        return old & region
    raise ValueError(mode)


def unique_name(text, used, fallback):
    name = unicodedata.normalize('NFC', text.strip())
    if name.lower().endswith('.ply'):
        name = name[:-4]
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip(' .')
    name = name[:60].rstrip(' .') or fallback
    if name.upper() in {'CON','PRN','AUX','NUL', *('COM'+str(i) for i in range(1,10)), *('LPT'+str(i) for i in range(1,10))}:
        name = '_' + name
    taken = {unicodedata.normalize('NFC', n).casefold() for n in used} | {'remaining','scene_edited'}
    candidate, counter = name, 2
    while candidate.casefold() in taken:
        candidate = f'{name}_{counter}'
        counter += 1
    return candidate


class Editor:
    def __init__(self, cloud, source, output, max_display, invalid_count):
        import numpy as np
        import matplotlib.pyplot as plt
        from matplotlib.widgets import Button, RadioButtons, RectangleSelector, PolygonSelector, RangeSlider, TextBox
        self.np, self.plt = np, plt
        self.cloud, self.source, self.output = cloud, source, output
        self.invalid_count = invalid_count
        self.xyz = np.asarray(cloud.points)
        self.rgb = np.asarray(cloud.colors) if cloud.has_colors() else np.tile([0.25, 0.5, 0.7], (len(self.xyz), 1))
        self.selected = np.zeros(len(self.xyz), dtype=bool)
        self.history = []
        self.objects = []
        self.assigned = np.zeros(len(self.xyz), dtype=bool)
        self.axes_pair = (0, 1)
        self.depth_limits = np.column_stack((self.xyz.min(axis=0), self.xyz.max(axis=0)))
        self.depth_ranges = self.depth_limits.copy()
        self.depth_sliders = []
        self.view, self.mode, self.tool = 'XY', 'Replace', 'Rectangle'
        self.sample = np.sort(np.random.default_rng(42).choice(len(self.xyz), min(max_display, len(self.xyz)), replace=False))
        self.fig, self.ax = plt.subplots(figsize=(12, 8))
        self.fig.subplots_adjust(left=.08, right=.77, bottom=.34, top=.88)
        self.fig.canvas.manager.set_window_title('Manual Point Cloud Split')
        self.status = self.fig.text(.08, .07, '', fontsize=10)
        self.fig.text(.08, .95, 'Select region   /   Add object   /   Move   /   Export all', fontsize=13)
        self.fig.text(.08, .30, 'XY depth=Z | XZ depth=Y | YZ depth=X. Sliders hide points; Keep layer trims selection.', fontsize=9)
        self.scatter = self.ax.scatter([], [], s=2, linewidths=0)
        self.rect = RectangleSelector(self.ax, self.on_rectangle, useblit=False,
                                      button=[1], minspanx=3, minspany=3, spancoords='pixels', interactive=False)
        self.poly = PolygonSelector(self.ax, self.on_polygon, useblit=False)
        self.poly.set_active(False)
        self.poly.set_visible(False)
        self.widgets = []
        self.name_box = TextBox(self.fig.add_axes([.22,.89,.44,.035]), 'Object name ', initial='')
        self.widgets.append(self.name_box)
        for bounds, title, options, handler in [
            ([.80,.69,.17,.16], 'View', ['XY','XZ','YZ'], self.set_view),
            ([.80,.43,.17,.22], 'Selection mode', ['Replace','Add','Subtract','Intersect'], self.set_mode),
            ([.80,.26,.17,.13], 'Selection tool', ['Rectangle','Polygon'], self.set_tool)]:
            ax = self.fig.add_axes(bounds)
            ax.set_title(title, fontsize=10)
            widget = RadioButtons(ax, options)
            widget.on_clicked(handler)
            self.widgets.append(widget)
        for bounds, label, handler in [
            ([.08,.015,.12,.04], 'Undo', self.undo),
            ([.22,.015,.12,.04], 'Clear', self.clear),
            ([.36,.015,.12,.04], 'Invert', self.invert),
            ([.80,.19,.17,.045], 'Add object', self.add_object),
            ([.80,.135,.17,.045], 'Remove last', self.remove_last),
            ([.80,.08,.17,.045], 'Export all', self.save),
            ([.80,.015,.17,.045], 'Close', lambda event: plt.close(self.fig))]:
            button = Button(self.fig.add_axes(bounds), label)
            button.on_clicked(handler)
            self.widgets.append(button)
        for axis in range(3):
            lo, hi = self.depth_limits[axis]
            if hi == lo:
                hi = lo + 1e-6
            slider = RangeSlider(self.fig.add_axes([.14, .245-axis*.05, .56, .025]),
                                 'XYZ'[axis] + ' range', lo, hi, valinit=(lo,hi), valfmt='%.5g')
            slider.on_changed(lambda value, axis=axis: self.set_depth(axis, value))
            self.depth_sliders.append(slider)
        for bounds, label, handler in [
            ([.50,.015,.12,.04], 'Keep layer', self.keep_layer),
            ([.64,.015,.12,.04], 'Reset depth', self.reset_depth)]:
            button = Button(self.fig.add_axes(bounds), label)
            button.on_clicked(handler)
            self.widgets.append(button)
        self.moving = False
        self.moves = []
        self.current = 0
        self.step = max(np.ptp(self.xyz,axis=0).max()*.01,1e-8)
        self.switch = Button(self.fig.add_axes([.8,.91,.17,.05]),'Move')
        self.switch.on_clicked(self.toggle)
        self.controls = []
        for i,label in enumerate(['Next object','Undo move','Step / 2','Step x 2','X -','X +','Y -','Y +','Z -','Z +','Turn -5','Turn +5']):
            b = Button(self.fig.add_axes([.08+.172*(i%4),.24-.061*(i//4),.16,.047]),label)
            b.on_clicked(lambda e,cmd=label:self.move(cmd))
            b.ax.set_visible(False)
            self.controls.append(b)
        self.redraw(reset=True)

    def toggle(self,event):
        if not self.moving and not self.objects:
            self.redraw(message='Select points and click Add object first.')
            return
        if not self.moving and self.selected.any():
            self.redraw(message="Add object or Clear the pending selection first.")
            return
        self.moving = not self.moving
        self.current = len(self.objects)-1
        self.switch.label.set_text('Select' if self.moving else 'Move')
        for i,w in enumerate(self.widgets):
            if i not in (1,9,10):
                w.ax.set_visible(not self.moving)
                w.active = not self.moving
        for w in self.depth_sliders:
            w.ax.set_visible(not self.moving)
            w.active = not self.moving
        for w in self.controls:
            w.ax.set_visible(self.moving)
        self.fig.texts[2].set_visible(not self.moving)
        self.set_tool('Move' if self.moving else self.widgets[3].value_selected)
        self.redraw(reset=True)

    def move(self,cmd):
        if not self.moving: return
        np = self.np
        if cmd=='Next object':
            self.current=(self.current+1)%len(self.objects)
        elif cmd.startswith('Step'):
            self.step *= .5 if '/' in cmd else 2
        elif cmd=='Undo move':
            if self.moves:
                self.current,ids,old,normals=self.moves.pop()
                self.xyz[ids]=old
                if normals is not None: np.asarray(self.cloud.normals)[ids]=normals
        else:
            ids=self.objects[self.current][1]
            old=self.xyz[ids]
            normals=np.asarray(self.cloud.normals)[ids] if self.cloud.has_normals() else None
            self.moves.append((self.current,ids,old,normals))
            self.moves=self.moves[-15:]
            sign=1 if '+' in cmd else -1
            if cmd.startswith('Turn'):
                a=np.deg2rad(5*sign)
                c,s=np.cos(a),np.sin(a)
                R=np.array([[c,-s,0],[s,c,0],[0,0,1]])
                center=old.mean(0)
                self.xyz[ids]=(old-center)@R.T+center
                if normals is not None: np.asarray(self.cloud.normals)[ids]=normals@R.T
            else:
                self.xyz[ids,'XYZ'.index(cmd[0])] += sign*self.step
        self.redraw(reset=True)

    def depth_mask(self):
        return ((self.xyz >= self.depth_ranges[:,0]) &
                (self.xyz <= self.depth_ranges[:,1])).all(axis=1)

    def set_depth(self, axis, value):
        self.depth_ranges[axis] = value
        self.redraw()

    def reset_depth(self, event):
        for slider in self.depth_sliders:
            slider.reset()
        self.redraw()

    def keep_layer(self, event):
        self.remember()
        self.selected &= self.depth_mask()
        self.redraw(message='Selection trimmed to visible layer. Add object to queue it.')

    def remember(self):
        self.history.append(self.np.packbits(self.selected))
        self.history = self.history[-20:]

    def redraw(self, reset=False, message=''):
        np = self.np
        xy = self.xyz[:, self.axes_pair]
        visible = self.depth_mask() & ~self.assigned
        if self.moving: visible[:] = True
        shown = self.sample[visible[self.sample]]
        colors = self.rgb[shown].copy()
        colors[self.selected[shown]] = [1, .08, .08]
        if self.moving:
            name,ids=self.objects[self.current]
            colors=self.rgb[shown].copy()
            colors[np.isin(shown,ids)]=[1,.3,.04]
            message=message or f'Active: {name} | Step {self.step:.5g} model units | Turn around Z'
        self.scatter.set_offsets(xy[shown])
        self.scatter.set_facecolors(colors)
        self.ax.set_xlabel(self.view[0] + ' (model unit)')
        self.ax.set_ylabel(self.view[1] + ' (model unit)')
        self.ax.set_aspect('equal', adjustable='box')
        hidden_selected = int((self.selected & ~visible).sum())
        self.ax.set_title(f'{len(self.objects)} objects queued | {self.view} | Selected {self.selected.sum():,} (hidden: {hidden_selected:,}) | Visible {visible.sum():,}')
        if self.moving: self.ax.set_title(f'{self.view} | Orange = active object | {self.current+1}/{len(self.objects)}')
        if reset:
            lo, hi = xy.min(axis=0), xy.max(axis=0)
            pad = np.maximum((hi-lo)*.05, 1e-6)
            self.ax.set_xlim(lo[0]-pad[0], hi[0]+pad[0])
            self.ax.set_ylim(lo[1]-pad[1], hi[1]+pad[1])
        self.status.set_text(message or f'{self.tool} / {self.mode}. Polygon: click corners, click first corner to finish; Esc cancels outline.')
        self.fig.canvas.draw_idle()

    def set_view(self, value):
        self.view = value
        self.axes_pair = {'XY':(0,1), 'XZ':(0,2), 'YZ':(1,2)}[value]
        self.rect.clear()
        self.poly.clear()
        self.redraw(reset=True)

    def set_mode(self, value):
        self.mode = value
        self.redraw()

    def set_tool(self, value):
        self.tool = value
        for selector, active in [(self.rect, value=='Rectangle'), (self.poly, value=='Polygon')]:
            selector.clear()
            selector.set_active(active)
            selector.set_visible(active)
        self.redraw()

    def apply(self, region):
        self.remember()
        self.selected = combine_selection(self.selected, region & self.depth_mask() & ~self.assigned, self.mode)
        self.redraw()

    def on_rectangle(self, start, end):
        if None in (start.xdata, start.ydata, end.xdata, end.ydata):
            return
        x0, x1 = sorted([start.xdata, end.xdata])
        y0, y1 = sorted([start.ydata, end.ydata])
        xy = self.xyz[:, self.axes_pair]
        self.apply((xy[:,0]>=x0)&(xy[:,0]<=x1)&(xy[:,1]>=y0)&(xy[:,1]<=y1))

    def on_polygon(self, vertices):
        self.apply(region_selection(self.xyz[:, self.axes_pair], vertices))
        # End this polygon so the next click starts a fresh selection.
        self.poly.clear()

    def clear(self, event):
        self.remember()
        self.selected[:] = False
        self.rect.clear()
        self.poly.clear()
        self.redraw()

    def invert(self, event):
        self.remember()
        self.selected = (~self.selected) & self.depth_mask() & ~self.assigned
        self.redraw()

    def undo(self, event):
        if self.history:
            self.selected = self.np.unpackbits(self.history.pop())[:len(self.xyz)].astype(bool)
        self.rect.clear()
        self.poly.clear()
        self.redraw()

    def add_object(self, event):
        mask = self.selected & ~self.assigned
        if not mask.any():
            self.redraw(message='Nothing selected. Select a new object first.')
            return
        indices = self.np.flatnonzero(mask)
        name = unique_name(self.name_box.text, [n for n, _ in self.objects], f'object_{len(self.objects)+1:02d}')
        self.objects.append((name, indices))
        self.name_box.set_val('')
        self.assigned[indices] = True
        self.selected[:] = False
        self.history.clear()
        self.rect.clear()
        self.poly.clear()
        print(f'加入 {name}.ply: {len(indices):,} 點（尚未匯出）', flush=True)
        self.redraw(message=f'Queued {name}; hidden to help select the next object. Reset depth if needed.')

    def remove_last(self, event):
        if not self.objects:
            self.redraw(message='No queued objects to remove.')
            return
        self.moves.clear()
        name, indices = self.objects.pop()
        self.name_box.set_val(name)
        self.assigned[indices] = False
        self.selected[:] = False
        self.selected[indices] = True
        self.history.clear()
        self.redraw(message='Last object returned to selection for editing. Earlier objects remain queued.')

    def save(self, event):
        import open3d as o3d
        np = self.np
        # Include a pending selection as the last object without changing the queue.
        pending = np.flatnonzero(self.selected & ~self.assigned)
        groups = list(self.objects)
        if len(pending) and not self.moving:
            name = unique_name(self.name_box.text, [n for n, _ in groups], f'object_{len(groups)+1:02d}')
            groups.append((name, pending))
        if not groups:
            self.redraw(message='No objects yet. Select points, then Add object.')
            return
        folder = self.output / (datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:6])
        records = []
        try:
            folder.mkdir(parents=True, exist_ok=False)
            used = np.zeros(len(self.xyz), dtype=bool)
            exports = []
            for name, indices in groups:
                used[indices] = True
                exports.append((f'{name}.ply', indices))
            exports.append(('remaining.ply', np.flatnonzero(~used)))
            for name, indices in exports:
                if not len(indices):
                    continue
                part = self.cloud.select_by_index(indices.tolist())
                if not o3d.io.write_point_cloud(str(folder/name), part, write_ascii=True):
                    raise OSError(f'Cannot write {name}')
                records.append({'file': name, 'points': len(indices)})
            assert sum(r['points'] for r in records) == len(self.xyz)
            if not o3d.io.write_point_cloud(str(folder/'scene_edited.ply'), self.cloud, write_ascii=True):
                raise OSError('Cannot write scene')
            (folder/'summary.json').write_text(json.dumps({
                'source':str(self.source), 'valid_points':len(self.xyz),
                'invalid_points_excluded':self.invalid_count, 'object_count':len(groups),
                'scene':'scene_edited.ply', 'files':records}, ensure_ascii=False, indent=2), encoding='utf-8')
        except (OSError, RuntimeError) as exc:
            print(f'儲存失敗（可能已有部分檔案）：{exc}', flush=True)
            self.redraw(message='Save failed. Queue retained; see terminal.')
            return
        print(f'已匯出 {len(groups)} 個物件：{folder}', flush=True)
        self.redraw(message=f'Exported {len(groups)} objects + remaining to {folder.name}. Queue retained.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('input', nargs='?', type=Path, default=Path('output_vggt/point_cloud_plane_aligned.ply'))
    parser.add_argument('--output', type=Path)
    parser.add_argument('--max-display', type=int, default=100000)
    args = parser.parse_args()
    if args.max_display < 1:
        parser.error('--max-display must be positive')
    try:
        import numpy as np
        import open3d as o3d
        import matplotlib.pyplot as plt
    except ImportError as exc:
        print(f'套件載入失敗：{exc}\n安裝指令：python -m pip install open3d numpy matplotlib', file=sys.stderr)
        return 1
    source = args.input.expanduser().resolve()
    if not source.is_file():
        parser.error(f'找不到檔案：{source}')
    cloud = o3d.io.read_point_cloud(str(source))
    valid = np.isfinite(np.asarray(cloud.points)).all(axis=1)
    invalid = int((~valid).sum())
    cloud = cloud.select_by_index(np.flatnonzero(valid).tolist())
    if not len(cloud.points):
        parser.error('沒有有效點')
    output = args.output.expanduser().resolve() if args.output else source.parent/'manual_split_results'
    print('視窗操作：Rectangle 拖曳框選；Polygon 點角點後點回起點。\n'
          '切換 XY/XZ/YZ，再用 Intersect 取交集精修。每個物件按 Add object，最後 Export all 一次匯出。\n'
          '請在圖形視窗操作；按 Close 或關閉視窗即可回到終端機。\n'
          '顯示可能抽樣，但選取與保存使用全部有效點。', flush=True)
    editor = Editor(cloud, source, output, args.max_display, invalid)
    plt.show()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
