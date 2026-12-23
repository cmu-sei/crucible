# Storyboards

Storyboards for the Crucible demo videos. All videos share one fictional scenario: see
[../scenario.md](../scenario.md).

Each storyboard becomes narration (the `text` of each beat in `videos/<id>/video.yaml`) and
scene scripts (`videos/<id>/scenes/<scene>.py`). The app storyboards are the first plans for
each video. Where a video's `video.yaml` differs, the `video.yaml` is the source of truth, and
the Revision 3 rules in [../video-authoring.md](../video-authoring.md) win over both.

## Index

App videos (about 3-5 minutes each):

- [Alloy](alloy.md): on-demand events
- [Blueprint](blueprint.md): MSEL planning
- [Caster](caster.md): infrastructure as code for exercise environments
- [CITE](cite.md): collaborative incident assessment
- [Gallery](gallery.md): the exercise information feed
- [Gameboard](gameboard.md): competitions and training events
- [GHOSTS](ghosts.md): realistic user activity (NPCs)
- [Player](player.md): the exercise portal
- [Steamfitter](steamfitter.md): scenario automation
- [TopoMojo](topomojo.md): hands-on labs
- [Ranger](ranger.md): storyboard pending
- [GraySpace](grayspace.md): a simulated internet for the range

Platform video (10 minutes at most):

- [Platform](platform.md): plan, build, run, assess and train with Crucible

## Common Structure of an App Video

1. The Crucible entry slate, then a title card: the app name, its logo, and a one-line
   description.
2. One to three intro slides: what the app is for, and its two or three core concepts.
3. The demo scenes, in the live app. Get to the app quickly; the video must not become a slide
   presentation.
4. The Crucible outro, with one line of narration pointing to the
   [Crucible documentation](https://cmu-sei.github.io/crucible/).

Narration is a technical demonstration, not a sales pitch: see the tone note in
[../scenario.md](../scenario.md#tone).
