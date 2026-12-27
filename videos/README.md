# Lesson videos

Each lesson video is built from files in this folder. Design: [the learning site spec](../docs/superpowers/specs/2026-12-23-learning-site-design.md), "Video pipeline".

**Status:** the script format, the captions, the timeline and the checks work. Recording (`make video-takes`) and rendering (`make videos`) are not built yet.

| Command | What it does |
| --- | --- |
| `make videos-test` | Unit tests and type check of the scripts. Needs no cluster. |
| `make videos-check L=m1` | Measure a rendered video: length, size, format, sound, captions. Needs ffmpeg. |

## The script

`<lesson>/script.md` holds one `##` heading per scene. A list of fields follows, then the text that the voice reads.

| Field | Used by | Value |
| --- | --- | --- |
| `kind` | every scene | `concept`, `terminal`, `browser` or `code` |
| `take` | `terminal`, `browser` | The name of a screen recording. Scenes in a row with the same take continue it. |
| `drawing` | `concept` | The name of a drawing in `<lesson>/composition/` |
| `sample` | `code` | `<tag>:<path>#L<a>-L<b>` |
| `cut` | `terminal`, `browser`, may repeat | `14.0-96.0 About a minute later`: these seconds of the take become a card with this text |
| `mark` | may repeat | `x,y,width,height @ 2.0-6.0`: a box on screen, in pixels, during these seconds of the scene |

The voice sets the length of a scene. A take that is too short holds its last frame. A take that is too long stops the build: add a `cut` or more text.
