"""Resume an episode's locally verified Flow downloads and CapCut draft.

The recipe belongs to the local owner. Media are identified by their hashes, never
by a title alone. A completed draft can be checked repeatedly without an edit.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
from collections.abc import Callable
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, model_validator

from .core.errors import Refused, ValidationFailed
from .core.paths import checked_directory, is_reparse_point

RecipeFilename = Annotated[str, StringConstraints(
    pattern=r'^[A-Za-z0-9][A-Za-z0-9 ._()-]{0,119}\.(?:mp4|srt)$',
)]
SHA256 = Annotated[str, StringConstraints(pattern=r'^[0-9a-f]{64}$')]


class StudioClip(BaseModel):
    model_config = ConfigDict(extra='forbid')

    filename: RecipeFilename
    browser_filename: RecipeFilename
    sha256: SHA256
    duration_us: int = Field(gt=0, le=3_600_000_000)


class StudioCaption(BaseModel):
    model_config = ConfigDict(extra='forbid')

    start_us: int = Field(ge=0)
    duration_us: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=350)


class StudioRecipe(BaseModel):
    model_config = ConfigDict(extra='forbid')

    title: str = Field(min_length=1, max_length=140)
    media_directory: Path
    browser_download_directory: Path
    capcut_directory: Path
    capcut_draft_id: str = Field(min_length=1, max_length=80)
    subtitle_filename: RecipeFilename
    clips: list[StudioClip] = Field(min_length=1, max_length=100)
    captions: list[StudioCaption] = Field(min_length=1, max_length=400)

    @model_validator(mode='after')
    def validate_layout(self) -> StudioRecipe:
        directories = (self.media_directory, self.browser_download_directory, self.capcut_directory)
        if not all(path.is_absolute() for path in directories):
            raise ValueError('Studio directories must be absolute')
        if any(path.anchor.startswith('\\\\') for path in directories):
            raise ValueError('Studio directories must be on local drives')
        if not self.subtitle_filename.endswith('.srt'):
            raise ValueError('The subtitle file needs an SRT extension')
        if any(not entry.filename.endswith('.mp4') or not entry.browser_filename.endswith('.mp4')
               for entry in self.clips):
            raise ValueError('The clips must be MP4s')
        if len({clip.filename.casefold() for clip in self.clips}) != len(self.clips):
            raise ValueError('Each clip needs its own filename')
        total = sum(clip.duration_us for clip in self.clips)
        previous = 0
        for caption in self.captions:
            end = caption.start_us + caption.duration_us
            if (caption.start_us < previous or end > total
                    or caption.start_us % 1000 or caption.duration_us % 1000
                    or not any('\u0b80' <= char <= '\u0bff' for char in caption.text)):
                raise ValueError('Tamil captions must be ordered and fit the millisecond timeline')
            previous = end
        return self


def load_studio_recipe(path: Path) -> StudioRecipe:
    if not path.exists():
        raise Refused('A local episode workflow must be configured first.', code='studio_recipe_missing')
    try:
        _check_file(path)
        if path.stat().st_size > 256_000:
            raise ValueError('recipe is too large')
        return StudioRecipe.model_validate_json(path.read_bytes())
    except (OSError, ValueError, ValidationError) as exc:
        raise ValidationFailed('The local episode workflow recipe is invalid.') from exc


def _check_file(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or is_reparse_point(info) or info.st_nlink != 1:
        raise Refused(f'Studio input must be a regular local file: {path.name}', code='studio_unsafe_file')


def _digest(path: Path) -> str:
    _check_file(path)
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _restore_clip(source: Path, destination: Path, digest: str, check_active: Callable[[], None]) -> None:
    _check_file(source)
    with NamedTemporaryFile(dir=destination.parent, prefix='.jarvis-clip-', delete=False) as staged:
        staging = Path(staged.name)
        try:
            checksum = hashlib.sha256()
            with source.open('rb') as stream:
                while data := stream.read(1024 * 1024):
                    check_active()
                    checksum.update(data)
                    staged.write(data)
            staged.close()
            if checksum.hexdigest() != digest:
                raise Refused(f'The cached Flow clip changed: {source.name}', code='studio_media_mismatch')
            check_active()
            # Linking publishes the complete file with an exclusive destination.
            # The temporary link is always removed, including on an error.
            try:
                os.link(staging, destination)
            except FileExistsError:
                raise Refused(f'The media destination changed: {destination.name}', code='studio_media_conflict') from None
        finally:
            staged.close()
            staging.unlink(missing_ok=True)


def _srt_timestamp(microseconds: int) -> str:
    seconds, milliseconds = divmod(microseconds // 1000, 1000)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    return f'{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}'


def _caption_text(text: str) -> str:
    return '\n'.join(line.strip() for line in text.splitlines()).strip()


def _srt(recipe: StudioRecipe) -> str:
    chunks = []
    for index, caption in enumerate(recipe.captions, start=1):
        start = _srt_timestamp(caption.start_us)
        end = _srt_timestamp(caption.start_us + caption.duration_us)
        chunks.append(f'{index}\n{start} --> {end}\n{_caption_text(caption.text)}\n')
    return '\n'.join(chunks)


def _saved_draft_matches(recipe: StudioRecipe, media_directory: Path) -> bool:
    try:
        directory = checked_directory(recipe.capcut_directory)
        path = directory / 'draft_content.json'
        directory_meta = directory / 'draft_meta_info.json'
        _check_file(path)
        _check_file(directory_meta)
        if path.stat().st_size > 16_000_000 or directory_meta.stat().st_size > 4_000_000:
            return False
        meta = json.loads(directory_meta.read_text(encoding='utf-8-sig'))
        draft = json.loads(path.read_text(encoding='utf-8-sig'))
        if meta['draft_id'].casefold() != recipe.capcut_draft_id.casefold():
            return False
        tracks = draft['tracks']
        material = draft['materials']
        video = {item['id']: Path(item['path']) for item in material['videos']}
        captions = {
            item['id']: _caption_text(json.loads(item['content'])['text'])
            for item in material['texts']
        }
        video_tracks = [track['segments'] for track in tracks if track['type'] == 'video' and track['segments']]
        text_segments = [segment for track in tracks if track['type'] == 'text' for segment in track['segments']]
        if len(video_tracks) != 1 or len(video_tracks[0]) != len(recipe.clips):
            return False
        cursor = 0
        for segment, clip in zip(video_tracks[0], recipe.clips, strict=True):
            target = segment['target_timerange']
            if (video[segment['material_id']] != media_directory / clip.filename
                    or (target['start'], target['duration']) != (cursor, clip.duration_us)):
                return False
            cursor += clip.duration_us
        if draft['duration'] != cursor:
            return False
        actual = sorted(
            (segment['target_timerange']['start'], segment['target_timerange']['duration'],
             captions[segment['material_id']]) for segment in text_segments
        )
        expected = [(cue.start_us, cue.duration_us, _caption_text(cue.text)) for cue in recipe.captions]
        return actual == expected
    except (OSError, ValueError, TypeError, KeyError, AttributeError, Refused):
        return False


def check_studio_episode(recipe: StudioRecipe) -> dict[str, Any]:
    """Inspect only the configured local media, SRT and saved draft; never restore or write."""
    media_directory = checked_directory(recipe.media_directory)
    missing = []
    for clip in recipe.clips:
        destination = media_directory / clip.filename
        try:
            digest = _digest(destination)
        except FileNotFoundError:
            missing.append(clip.filename)
        else:
            if digest != clip.sha256:
                raise Refused(f'The saved clip differs: {clip.filename}', code='studio_media_mismatch')

    subtitle_path = media_directory / recipe.subtitle_filename
    try:
        _check_file(subtitle_path)
        subtitle = subtitle_path.read_text(encoding='utf-8-sig')
    except FileNotFoundError:
        subtitle_status = 'missing'
    except UnicodeError:
        subtitle_status = 'mismatch'
    else:
        subtitle_status = 'matching' if subtitle.strip() == _srt(recipe).strip() else 'mismatch'

    timeline_matches = _saved_draft_matches(recipe, media_directory)
    return {
        'title': recipe.title,
        'clip_count': len(recipe.clips) - len(missing),
        'missing_clips': missing,
        'subtitle_status': subtitle_status,
        'timeline_matches': timeline_matches,
        'verified': not missing and subtitle_status == 'matching' and timeline_matches,
    }


def prepare_studio_episode(recipe: StudioRecipe, check_active: Callable[[], None]) -> dict[str, Any]:
    """Recover verified cached assets, prepare the SRT and check the native draft."""
    media_directory = checked_directory(recipe.media_directory)
    restored = []
    missing = []
    for clip in recipe.clips:
        check_active()
        destination = media_directory / clip.filename
        if destination.exists() or destination.is_symlink():
            if _digest(destination) != clip.sha256:
                raise Refused(f'The saved clip differs: {clip.filename}', code='studio_media_mismatch')
            continue
        try:
            source = checked_directory(recipe.browser_download_directory) / clip.browser_filename
            _restore_clip(source, destination, clip.sha256, check_active)
        except FileNotFoundError:
            missing.append(clip.filename)
        else:
            restored.append(clip.filename)

    check_active()
    subtitle_path = media_directory / recipe.subtitle_filename
    if not subtitle_path.exists():
        try:
            with subtitle_path.open('x', encoding='utf-8', newline='\n') as stream:
                stream.write(_srt(recipe))
        except FileExistsError:
            pass
    _check_file(subtitle_path)

    # Read the saved subtitle text back as well as the native CapCut timeline.
    subtitle_matches = subtitle_path.read_text(encoding='utf-8-sig').strip() == _srt(recipe).strip()
    verified = not missing and subtitle_matches and _saved_draft_matches(recipe, media_directory)
    check_active()
    return {
        'title': recipe.title,
        'status': 'draft_verified' if verified else 'flow_download_required' if missing else 'capcut_edit_required',
        'clip_count': len(recipe.clips) - len(missing),
        'missing_clips': missing,
        'restored_clips': restored,
        'subtitle_path': str(subtitle_path),
        'capcut_directory': str(recipe.capcut_directory),
    }
