# 3d-skills

Two skills for 3D work. They add no hooks or panels.

| Skill | What it does |
|---|---|
| `blender-scene` | Makes a realistic Blender still of a place, building or landscape: research, a scene script, checks on framing, meshes and blown-out lights, a fresh critic, then the final render. Its script refuses the final render until that exact version has been checked. |
| `3d-builds-to-web` | Turns a Claude 3D Builds model into a Three.js page, such as a scroll page where the parts come apart, without Blender. |

Claude starts them on its own when your request fits. You can also call one by name: `/3d-skills:blender-scene <your request>`.

## Install

```
/plugin marketplace add richardmuucyi/rmahwj
/plugin install 3d-skills@rmahwj
/reload-plugins
```

## What they need

| Skill | Needs |
|---|---|
| `blender-scene` | Blender 5, Python 3, and the `blender-core` skill from [EL4CTEO/blender-skills](https://github.com/EL4CTEO/blender-skills). It looks beside itself, in `~/.claude/skills` and among installed plugins; set `BLENDER_CORE` to the skill's folder if it is elsewhere. |
| `3d-builds-to-web` | Claude's 3D Builds, Node.js, `meshoptimizer`, Python 3 and `playwright-cli`. It works best with [CloudAI-X/threejs-skills](https://github.com/CloudAI-X/threejs-skills). |

## Read this first

The skills run Python, Node.js and shell scripts with your permissions. Read each `SKILL.md` and `scripts/` before you install the plugin.

Developed on macOS. Not tried on Windows or Linux.

## Tests

```
python3 skills/blender-scene/scripts/scene.py --self-test          # needs Blender, one to three minutes
node skills/3d-builds-to-web/scripts/parts_to_json.mjs --self-test
bash skills/3d-builds-to-web/scripts/page_shots.sh --self-test
```
