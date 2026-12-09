"""Local project bookmarks, editor handoff and creative exports."""

from __future__ import annotations

import json
from pathlib import Path, PureWindowsPath
from tempfile import mkdtemp
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .core.errors import ValidationFailed
from .core.paths import checked_directory
from .creative.subtitles import SubtitleCue, render_srt

ProjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class SavedProject(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    name: ProjectName
    folder: str = Field(min_length=1, max_length=1024)
    editor: Literal['vscode', 'notepad', 'capcut', 'aftereffects']

    @model_validator(mode='after')
    def validate_folder(self) -> SavedProject:
        folder = PureWindowsPath(self.folder)
        if (
            not folder.is_absolute()
            or len(folder.drive) != 2
            or not folder.drive[0].isascii()
            or not folder.drive[0].isalpha()
            or folder.drive[1] != ':'
            or any(ord(char) < 32 or char in '<>"|?*:' for char in self.folder[2:])
        ):
            raise ValueError('Enter an absolute Windows drive path such as C:\\Projects\\Example.')
        self.folder = str(folder)
        return self


class MediaHandoff(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    title: ProjectName
    target: Literal['capcut', 'aftereffects']
    timeline: str = Field(min_length=1, max_length=16000)


def parse_timeline(timeline: str) -> tuple[SubtitleCue, ...]:
    """Parse one start/end/caption row per line with millisecond precision."""
    cues = []
    for line_number, row in enumerate(timeline.splitlines(), start=1):
        if not row.strip():
            continue
        try:
            start, end, caption = row.split('|', 2)
            start_seconds = float(start)
            end_seconds = float(end)
            if not (0 <= start_seconds < end_seconds <= 3600):
                raise ValueError
            cues.append(SubtitleCue(
                index=len(cues) + 1,
                start_seconds=round(start_seconds, 3),
                end_seconds=round(end_seconds, 3),
                text=caption.strip(),
            ))
        except ValueError:
            raise ValidationFailed(
                f'Line {line_number} needs start | end | caption, with times in seconds within one hour.'
            ) from None
    if not cues or len(cues) > 100:
        raise ValidationFailed('Enter between 1 and 100 caption rows.')
    return tuple(cues)


def export_media_handoff(workspace: Path, handoff: MediaHandoff) -> Path:
    cues = parse_timeline(handoff.timeline)
    srt = render_srt(cues)
    if handoff.target == 'capcut':
        name, content = 'captions.srt', srt
    else:
        name = 'editable-captions.jsx'
        data = {
            'title': handoff.title,
            'duration': max(1.0, cues[-1].end_seconds),
            'cues': [cue.model_dump(mode='json') for cue in cues],
        }
        content = _AFTER_EFFECTS_SCRIPT + '(' + json.dumps(data, ensure_ascii=True) + '));\n'
    root = checked_directory(workspace / 'editor-handoffs', create=True)
    directory = Path(mkdtemp(prefix=f'{handoff.target}-', dir=root))
    output = directory / name
    with output.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(content)
    return output


_AFTER_EFFECTS_SCRIPT = """// JARVIS M-CORE caption handoff. Run manually in After Effects.
(function (data) {
    var comp = null;
    app.beginUndoGroup("JARVIS editable captions");
    try {
        comp = app.project.items.addComp(data.title, 1920, 1080, 1, data.duration, 30);
        for (var index = 0; index < data.cues.length; index++) {
            var cue = data.cues[index];
            var layer = comp.layers.addText(cue.text);
            layer.name = "Caption " + cue.index;
            layer.outPoint = cue.end_seconds;
            layer.inPoint = cue.start_seconds;
            layer.property("ADBE Transform Group").property("ADBE Position").setValue([160, 940]);
        }
        comp.openInViewer();
    } catch (error) {
        if (comp) comp.remove();
        throw error;
    } finally {
        app.endUndoGroup();
    }
}"""
