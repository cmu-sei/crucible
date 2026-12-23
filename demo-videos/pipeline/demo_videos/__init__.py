"""Code-defined Crucible demo videos.

Modules:
- manifest: video.yaml dataclasses, loader and validator (`demo-videos validate`)
- shared: videos/_shared/voices.yaml and pronunciations.yaml loaders
- scene_api: the `demo` object scene scripts drive
- recorder: record_scene() -> Take (display, browser, xdo/cursor, capture, login, stack)
- narrate: narrate_beat() -> Narration
- assemble: assemble_video()
- locate: map an output time back to its scene, take, beat and source time
- cli: the `demo-videos` command

File formats shared between the stages are in pipeline/FORMATS.md.
"""

__version__ = "0.1.0"
