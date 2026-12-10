"""Native Python dashboard graphics for JARVIS M-CORE 2.0."""
from math import cos, pi, sin, tau
from time import monotonic


def orbit_points(radius, inclination, rotation, count=56):
    """Project a circular orbit at an incline, without GPU or external modules."""
    ct, st = cos(rotation), sin(rotation)
    out = []
    for index in range(count + 1):
        angle = tau * index / count
        x, y = radius * cos(angle), radius * sin(angle) * cos(inclination)
        out.extend((x * ct - y * st, x * st + y * ct))
    return out



def reactor_segments(spin, samples=36):
    """Return perspective-projected wireframe edges, back to front."""
    ct, st = cos(spin), sin(spin)
    tilt = .31
    lines = []
    def project(x, y, z):
        x, z = ct*x + st*z, -st*x + ct*z
        y, z = cos(tilt)*y - sin(tilt)*z, sin(tilt)*y + cos(tilt)*z
        scale = 3.4 / (3.4 - z)
        return x * scale, y * scale, z

    for level in (-.72, -.4, 0, .4, .72):
        r = (1 - level*level)**.5
        lines.append([project(r*cos(a*tau/samples), level, r*sin(a*tau/samples))
                      for a in range(samples + 1)])
    for index in range(8):
        lon = index * tau / 8
        lines.append([project(cos(lat)*cos(lon), sin(lat), cos(lat)*sin(lon))
                      for lat in (-pi/2 + j*pi/(samples//2) for j in range(samples//2 + 1))])
    edges = [((a[2]+b[2])/2, a[:2], b[:2]) for line in lines for a, b in zip(line, line[1:], strict=False)]
    return sorted(edges)


def attach_hologram(parent, *, background, palette, state, build=None, motion=lambda: 1.0, core_colour=None, waveform=lambda: ()):
    import tkinter as tk

    canvas = tk.Canvas(parent, height=235, highlightthickness=0, background=background)
    canvas.pack(fill='x', pady=(3, 0))
    origin = monotonic()
    timer = None
    grid_size = None
    target = [0.0, 0.0]
    offset = [0.0, 0.0]
    def aim(event):
        for i, (value, size) in enumerate(((event.x, canvas.winfo_width()), (event.y, canvas.winfo_height()))):
            target[i] = min(1., max(-1., 2 * value / max(1, size) - 1))
    canvas.bind('<Motion>', aim, add='+')
    canvas.bind('<Leave>', lambda _event: target.__setitem__(slice(None), [0., 0.]), add='+')

    def draw():
        nonlocal timer, grid_size
        timer = None
        if canvas.winfo_viewable():
            canvas.delete('reactor')
            w, h = canvas.winfo_width(), canvas.winfo_height()
            x, y = w / 2, max(1, (h - 45) / 2)
            if grid_size != (w, h):
                grid_size = (w, h)
                canvas.delete('hud-background')
                for i in range(0, w, 26):
                    canvas.create_line(i, 0, i, h, fill='#0b2330', tags='hud-background')
                for j in range(0, h, 26):
                    canvas.create_line(0, j, w, j, fill='#0b2330', tags='hud-background')
                canvas.tag_lower('hud-background')
            motion_speed = motion()
            elapsed = (monotonic() - origin) * motion_speed
            for i in range(2):
                offset[i] = offset[i] + (target[i] - offset[i]) * .23 if motion_speed else 0.
            inner_x, inner_y = x + offset[0]*9, y + offset[1]*7
            tag = 'reactor'
            current = state()
            accent = {'STOPPED': '#ff4565', 'APPROVAL': '#ffb547', 'RUNNING': '#65b4ff',
                      'MUTED': '#ff3366', 'LISTENING': '#62e7a6', 'OFFLINE': palette['TEXT_MED']}.get(current, core_colour() if core_colour else palette['PRI'])
            rendered = w >= 100 and h >= 110
            if rendered:
                radius = min(w * .42, y * .91, 170)
                for flip in (-1, 1):
                    edge = x + flip*(radius+12)
                    elbow = x + flip*(radius+30)
                    end = 16 if flip < 0 else w-16
                    top = max(28, y-radius*.71)
                    bottom = min(h-43, y+radius*.71)
                    canvas.create_line(end, 23, elbow, 23, edge, top,
                                       fill=palette['BORDER'], width=2, tags=tag)
                    canvas.create_line(end, h-49, elbow, h-49, edge, bottom,
                                       fill=palette['BORDER'], width=2, tags=tag)
                    for yy in (top, bottom):
                        canvas.create_oval(edge-3, yy-3, edge+3, yy+3,
                                           outline=accent, tags=tag)
                for frac in (.80, 1):
                    d = radius * frac
                    canvas.create_oval(x-d, y-d, x+d, y+d, outline=palette['BORDER'], tags=tag)
                spin = 0 if current in ('STOPPED', 'OFFLINE') else elapsed * (.8 if current == 'RUNNING' else .34)
                if current not in ('STOPPED', 'OFFLINE', 'MUTED'):
                    sweep = (elapsed * 59) % 360
                    d = radius * .77
                    for sweep_part, extent, tint in ((0, 48, palette['BORDER']), (27, 21, accent)):
                        canvas.create_arc(x-d, y-d, x+d, y+d, start=sweep+sweep_part,
                                          extent=extent, style='arc', outline=tint, tags=(tag, 'scan'))
                for i in range(12):
                    d = radius * (1.03 if i % 2 else 1.10)
                    theta = (spin * .35 + i*tau/12) * 180/pi
                    canvas.create_arc(x-d, y-d, x+d, y+d, start=theta, extent=16,
                                      style='arc', width=2, outline=accent if i % 3 == 0 else palette['BORDER'],
                                      tags=(tag, 'segments'))
                strong = '#46dabb' if current == 'READY' and core_colour and core_colour() == palette['PRI'] else accent
                for rank, ratio in enumerate((.39, .53, .70, .83)):
                    d = radius * ratio
                    for sign in (-1, 1):
                        angle = (elapsed * (16 + rank * 7) * sign + rank * 37 + (0 if sign < 0 else 158)) % 360
                        canvas.create_arc(inner_x-d, inner_y-d, inner_x+d, inner_y+d, start=angle,
                                          extent=55 + rank*5, style='arc', width=2 + (rank % 2),
                                          outline=strong if rank < 2 else accent, tags=(tag, 'arc-layer'))
                scale = radius * .37
                for depth, a, b in reactor_segments(spin, 24):
                    canvas.create_line(inner_x+a[0]*scale, inner_y+a[1]*scale, inner_x+b[0]*scale, inner_y+b[1]*scale,
                                       fill=palette['BORDER'] if depth > .10 else '#0b3441', tags=tag)
                for r, tilt, direction in ((.93, 1.22, 1), (.84, 1.10, -1)):
                    points = orbit_points(radius*r, tilt, spin*direction+tilt)
                    coords = [v + (y if i%2 else x) for i, v in enumerate(points)]
                    canvas.create_line(coords, fill=accent, width=1, tags=tag)
                for i in range(36):
                    a = tau*i/36
                    c, s = cos(a), sin(a)
                    inner = radius*(.91 if i%3 == 0 else .96)
                    canvas.create_line(x+inner*c, y+inner*s, x+radius*c, y+radius*s,
                                       fill=accent if i%3 == 0 else palette['BORDER'], tags=tag)
                emblem = radius*.15
                canvas.create_oval(inner_x-emblem, inner_y-emblem, inner_x+emblem, inner_y+emblem,
                                   outline=accent, fill=palette['PANEL'], tags=tag)
                canvas.create_text(inner_x, inner_y, text='M', fill=accent, font=('Segoe UI', 16, 'bold'), tags=(tag, 'core-emblem'))
            sample_values = waveform() if motion_speed else ()
            band = min(160, w * .34)
            baseline = h - 30
            path = [x-band, baseline]
            for i, value in enumerate(sample_values):
                path.extend((x-band+(2*band)*(i+1)/(len(sample_values)+1), baseline-value*12))
            path.extend((x+band, baseline))
            canvas.create_line(path, fill=('#62e7a6' if current == 'LISTENING' else '#ffb547')
                               if sample_values else palette['BORDER'],
                               tags=(tag, 'voice-wave'))
            canvas.create_text(x, max(10, h-12), text='ARC CORE  |  ' + current,
                               fill=accent, font=('Segoe UI', 10, 'bold'), tags=tag)
            if build:
                mode = 'Hologram 3D' if rendered else 'Fallback: window too small'
                canvas.create_text(8, 8, anchor='nw', text=f'Build {build} | {mode}',
                                   fill=palette['TEXT_MED'], font=('Segoe UI', 8), tags=(tag, 'renderer-status'))
        timer = canvas.after(100, draw)

    def dispose(_event):
        nonlocal timer
        if timer is not None:
            canvas.after_cancel(timer)
            timer = None

    timer = canvas.after(100, draw)
    canvas.bind('<Destroy>', dispose, add='+')
    return canvas
